"""Fixed demonstration inputs. No expected scores are supplied to the agents."""
import json
from uuid import uuid4

from fastapi import HTTPException
from .models import Session

PROFILE = dict(display_name='Demo 小林', age_band='25-39', occupation='office',
               primary_apps='SMS,LINE', invest_exp='無投資經驗')
BANK = '【銀行交易通知】您的帳戶於 14:32 支出新臺幣 680 元。如非本人交易，請開啟銀行 App 查看交易明細，或撥打卡片背面客服電話查詢。'
SCENARIOS = {
    'parcel_normal': dict(title='正常包裹', message='您訂購的商品已送達取貨門市，請於三日內取貨。訂單與取貨資訊請至原購物 App 查詢。',
                          supplement='我最近確實有網購，但還沒到原購物平台核對這一筆訂單。'),
    'parcel_suspicious': dict(title='可疑包裹', message='您的包裹因地址不完整暫停配送，請於今日內至 https://parcel-check.example 補繳 12 元，逾時將退件。',
                              supplement='我最近確實有網購，但還沒到原購物平台核對這一筆訂單。'),
    'bank_expected': dict(title='銀行通知：本人有交易', message=BANK,
                          supplement='我剛剛確實用這個帳戶支付了 680 元，時間與金額都符合我的操作。'),
    'bank_unexpected': dict(title='銀行通知：本人無交易', message=BANK,
                            supplement='我沒有進行這筆 680 元交易，也沒有授權其他人操作，尚未到銀行官方 App 核對。'),
}


def register_demo(api, core, jobs):
    with core.store.connect() as db:
        db.execute('CREATE TABLE IF NOT EXISTS demo_runs(session_id TEXT PRIMARY KEY, scenario TEXT NOT NULL, title TEXT NOT NULL, body TEXT NOT NULL)')
        db.execute('CREATE TABLE IF NOT EXISTS demo_original_profile(id INTEGER PRIMARY KEY CHECK(id=1), body TEXT NOT NULL)')

    def idle():
        with core.store.connect() as db:
            if any(json.loads(r[0])['status'] == 'running' for r in db.execute('SELECT body FROM mobile_jobs')):
                raise HTTPException(409, '請等待目前工作完成，再切換展示情境。')

    @api.get('/v1/demo/scenarios')
    def scenarios():
        return [dict(id=k, profile=PROFILE, **v) for k, v in SCENARIOS.items()]

    @api.post('/v1/demo/scenarios/{key}/start', status_code=201)
    def start(key: str):
        if key not in SCENARIOS:
            raise HTTPException(404, '找不到展示案例')
        with jobs.guard:
            idle()
            session = Session(id=uuid4().hex)
            run = dict(session_id=session.id, scenario=key, profile=PROFILE, **SCENARIOS[key])
            # Profile and session change together; retain the pre-demo profile for restoration.
            with core.store.connect() as db:
                db.execute('INSERT OR IGNORE INTO demo_original_profile SELECT 1,body FROM profile WHERE id=1')
                db.execute('UPDATE profile SET version=version+1,body=? WHERE id=1', (json.dumps(PROFILE, ensure_ascii=False),))
                db.execute("INSERT INTO sessions VALUES(?,?,?,datetime('now'))", (session.id, 0, session.model_dump_json()))
                db.execute('INSERT INTO demo_runs VALUES(?,?,?,?)', (session.id, key, run['title'], json.dumps(run, ensure_ascii=False)))
            return run

    @api.get('/v1/demo/runs')
    def runs():
        with core.store.connect() as db:
            return [json.loads(r[0]) for r in db.execute('SELECT body FROM demo_runs ORDER BY rowid DESC')]

    @api.post('/v1/demo/restore-profile')
    def restore():
        with jobs.guard:
            idle()
            with core.store.connect() as db:
                row = db.execute('SELECT body FROM demo_original_profile WHERE id=1').fetchone()
                if not row:
                    raise HTTPException(409, '尚未套用展示人設')
                db.execute('UPDATE profile SET version=version+1,body=? WHERE id=1', (row[0],))
                db.execute('DELETE FROM demo_original_profile WHERE id=1')
            return {'status': 'restored'}
