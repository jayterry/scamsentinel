"""Single-user, loopback-only mobile demo API. Run one server process."""
import json
import os
from concurrent.futures import ThreadPoolExecutor
from contextlib import asynccontextmanager
from pathlib import Path
from threading import Lock
from typing import Literal

from fastapi import FastAPI, HTTPException
from pydantic import Field, model_validator

from .app import App
from .llm import CaiModel
from .models import Message, Model
from .storage import Store
from .dai.agent import format_report


class Submission(Model):
    request_id: str = Field(min_length=1, max_length=80)
    kind: Literal['review', 'answer', 'chat']
    text: str = Field(min_length=1, max_length=12000)
    assessment_id: str = ''
    input_origin: Literal['manual', 'sms', 'notification'] = 'manual'
    source_package: str = Field(default='', max_length=255)
    sender: str = Field(default='', max_length=255)

    @model_validator(mode='after')
    def validate_input(self):
        if not self.text.strip():
            raise ValueError('內容不可空白')
        if self.kind == 'answer' and (not self.assessment_id or len(self.text) > 2000):
            raise ValueError('補充需指定評估，並限制 2000 字')
        if self.input_origin != 'notification' and self.source_package:
            raise ValueError('只有通知可提供來源 App 套件；寄件者不可當成套件名稱')
        return self


class Profile(Model):
    display_name: str = Field(default='', max_length=100)
    age_band: str = Field(default='', max_length=30)
    occupation: str = Field(default='', max_length=100)
    primary_apps: str = Field(default='', max_length=500)
    invest_exp: str = Field(default='', max_length=500)


class Jobs:
    def __init__(self, core):
        self.core, self.store = core, core.store
        self.guard = Lock()
        self.pool = ThreadPoolExecutor(max_workers=1, thread_name_prefix='mobile-agent')
        with self.store.connect() as db:
            db.execute('CREATE TABLE IF NOT EXISTS mobile_jobs(id TEXT PRIMARY KEY, session_id TEXT NOT NULL, request TEXT NOT NULL, body TEXT NOT NULL)')
            rows = db.execute('SELECT id,body FROM mobile_jobs').fetchall()
            for jid, body in rows:
                job = json.loads(body)
                if job['status'] == 'running':
                    job.update(status='interrupted', error='服務曾中斷；請查看已保存的評估後重新操作。')
                    db.execute('UPDATE mobile_jobs SET body=? WHERE id=?', (json.dumps(job, ensure_ascii=False), jid))
            # An interrupted model call cannot remain visually running forever.
            rows = db.execute('SELECT session_id,body FROM assessments').fetchall()
        for sid, body in rows:
            a = json.loads(body)
            if a['status'] == 'running':
                saved = self.store.load_assessment(sid, a['id'])
                saved.status, saved.error = 'unavailable', '服務中斷，本次評估未完成。'
                self.store.save_assessment(saved)

    def save(self, job):
        with self.store.connect() as db:
            db.execute('UPDATE mobile_jobs SET body=? WHERE id=?', (json.dumps(job, ensure_ascii=False), job['id']))

    def submit(self, sid, request):
        with self.guard:
            self.core.store.load(sid)
            with self.store.connect() as db:
                row = db.execute('SELECT session_id,request,body FROM mobile_jobs WHERE id=?', (request.request_id,)).fetchone()
                if row:
                    if row[0] != sid or json.loads(row[1]) != request.model_dump():
                        raise HTTPException(409, '同一請求 ID 不可用於不同內容')
                    return json.loads(row[2])
                if any(json.loads(r[0])['status'] == 'running' for r in db.execute('SELECT body FROM mobile_jobs')):
                    raise HTTPException(409, '目前有工作執行中，請等待完成')
            if request.kind == 'answer':
                a = self.store.load_assessment(sid, request.assessment_id)
                if a.status != 'needs_input':
                    raise HTTPException(409, '此評估目前不接受補充')
            job = dict(id=request.request_id, session_id=sid, kind=request.kind,
                       status='running', events=[], assessment_id='',
                       turn_id='' if request.kind == 'chat' else request.request_id, error='')
            with self.store.connect() as db:
                db.execute('INSERT INTO mobile_jobs VALUES(?,?,?,?)', (job['id'], sid, request.model_dump_json(), json.dumps(job)))
            self.pool.submit(self.run, job.copy(), request)
            return job

    def run(self, job, request):
        sid = job['session_id']
        def emit(text):
            job['events'].append(text)
            self.save(job)
        try:
            if request.kind == 'chat':
                previous = {a.id: a.revision for a in self.store.assessments(sid)}
                session = self.core.chat(sid, request.text, emit)
                job['turn_id'] = session.messages[-1].turn_id if session.messages else ''
                changed = next((a for a in self.store.assessments(sid)
                                if a.revision != previous.get(a.id)), None)
                if changed:
                    job['assessment_id'] = changed.id
            else:
                a = (self.core.dai.resume(sid, request.assessment_id, request.text, emit)
                     if request.kind == 'answer' else
                     self.core.dai.assess(sid, request.text, request.source_package, emit))
                job['assessment_id'] = a.id
                if request.kind == 'review':
                    a.input_origin, a.sender = request.input_origin, request.sender
                    self.store.save_assessment(a)
                s = self.store.load(sid)
                s.messages.extend([
                    Message(role='user', content=('送審：' if request.kind == 'review' else '補充：') + request.text, turn_id=job['id']),
                    Message(role='assistant', content=format_report(a), turn_id=job['id'])])
                self.store.save(s)
            job['status'] = 'finished'
        except Exception as error:
            job.update(status='failed', error=str(error)[:400])
        finally:
            self.save(job)


def create_api(core=None):
    if core is None:
        store = Store(Path(os.getenv('SCAMSENTINEL_DATA', str(Path(__file__).resolve().parents[2] / 'data'))) / 'scamsentinel.sqlite')
        core = App(store, CaiModel(os.getenv('OLLAMA_HOST', 'http://localhost:11434'), os.getenv('OLLAMA_MODEL', 'qwen2.5:7b')))
    jobs = Jobs(core)

    @asynccontextmanager
    async def lifespan(api):
        yield
        jobs.pool.shutdown(wait=True)

    api = FastAPI(title='ScamSentinel mobile demo', lifespan=lifespan)
    api.state.jobs = jobs
    from .demo_scenarios import register_demo
    register_demo(api, core, jobs)

    @api.exception_handler(ValueError)
    async def invalid(_, error):
        from fastapi.responses import JSONResponse
        return JSONResponse(status_code=400, content={'detail': str(error)})

    @api.get('/health')
    def health():
        router = getattr(core.model, 'router', None)
        return {'status': 'ok', 'mode': 'single-user-demo',
                'model_mode': 'gemini-first' if router and router.keys else 'ollama',
                'last_provider': router.last_provider if router else 'unknown'}

    @api.get('/v1/profile')
    def profile():
        return core.store.profile()['facts']

    @api.put('/v1/profile')
    def save_profile(value: Profile):
        with jobs.guard:
            with core.store.connect() as db:
                if any(json.loads(r[0])['status'] == 'running' for r in db.execute('SELECT body FROM mobile_jobs')):
                    raise HTTPException(409, '工作進行中，請稍後更新個人資料')
            core.store.save_profile(value.model_dump())
        return core.store.profile()['facts']

    @api.get('/v1/sessions')
    def sessions():
        with core.store.connect() as db:
            titles = dict(db.execute('SELECT session_id,title FROM demo_runs'))
        return [{'id': s.id, 'title': titles.get(s.id) or (s.messages[0].content[:60] if s.messages else '新對話')} for s in core.store.list_sessions()]

    @api.post('/v1/sessions', status_code=201)
    def new_session():
        return core.store.create()

    @api.get('/v1/sessions/{sid}')
    def session(sid: str):
        # One read snapshot: never advertise a finished job with pre-finish messages.
        with core.store.connect() as db:
            db.execute('BEGIN')
            row = db.execute('SELECT body FROM sessions WHERE id=?', (sid,)).fetchone()
            if not row:
                raise HTTPException(404, '找不到對話')
            assessments = db.execute('SELECT body FROM assessments WHERE session_id=? ORDER BY rowid DESC', (sid,)).fetchall()
            records = db.execute('SELECT body FROM mobile_jobs WHERE session_id=? ORDER BY rowid', (sid,)).fetchall()
            return {'session': json.loads(row[0]), 'assessments': [json.loads(r[0]) for r in assessments],
                    'jobs': [json.loads(r[0]) for r in records]}

    @api.post('/v1/sessions/{sid}/jobs', status_code=202)
    def submit(sid: str, value: Submission):
        return jobs.submit(sid, value)

    return api


def main():
    import uvicorn
    uvicorn.run(create_api(), host='127.0.0.1', port=8787)


if __name__ == '__main__':
    main()
