import json
import sqlite3
from contextlib import contextmanager
from pathlib import Path
from uuid import uuid4
from .models import Session


class Store:
    """Single-local-user business state; no second checkpoint authority."""

    def __init__(self, path: Path):
        self.path = path
        path.parent.mkdir(parents=True, exist_ok=True)
        with self.connect() as db:
            db.executescript("""
                CREATE TABLE IF NOT EXISTS sessions(id TEXT PRIMARY KEY, revision INTEGER NOT NULL, body TEXT NOT NULL, updated TEXT NOT NULL);
                CREATE TABLE IF NOT EXISTS profile(id INTEGER PRIMARY KEY CHECK(id=1), version INTEGER NOT NULL, body TEXT NOT NULL);
                CREATE TABLE IF NOT EXISTS assessments(id TEXT PRIMARY KEY, session_id TEXT NOT NULL, revision INTEGER NOT NULL, body TEXT NOT NULL);
                CREATE TABLE IF NOT EXISTS embedding_cache(id TEXT PRIMARY KEY, body TEXT NOT NULL);
            """)
            db.execute("INSERT OR IGNORE INTO profile VALUES(1,0,'{}')")

    @contextmanager
    def connect(self):
        db = sqlite3.connect(self.path, timeout=10)
        try:
            with db:
                yield db
        finally:
            db.close()

    def create(self):
        s = Session(id=uuid4().hex)
        with self.connect() as db:
            db.execute("INSERT INTO sessions VALUES(?,?,?,datetime('now'))", (s.id, 0, s.model_dump_json()))
        return s

    def load(self, sid):
        with self.connect() as db:
            row = db.execute("SELECT body FROM sessions WHERE id=?", (sid,)).fetchone()
        if not row:
            raise ValueError("找不到 Session")
        return Session.model_validate_json(row[0])

    def save(self, s):
        revision = s.revision
        updated = s.model_copy(update={"revision": revision + 1})
        with self.connect() as db:
            cursor = db.execute("UPDATE sessions SET revision=?,body=?,updated=datetime('now') WHERE id=? AND revision=?",
                                (updated.revision, updated.model_dump_json(), s.id, revision))
            if cursor.rowcount != 1:
                raise ValueError("Session 已更新，拒絕過期寫入；請重新載入")
        s.revision = updated.revision

    def list_sessions(self):
        with self.connect() as db:
            rows = db.execute("SELECT body FROM sessions ORDER BY updated DESC, rowid DESC").fetchall()
        return [Session.model_validate_json(r[0]) for r in rows]

    def profile(self):
        with self.connect() as db:
            version, body = db.execute("SELECT version,body FROM profile WHERE id=1").fetchone()
        return {"version": version, "facts": json.loads(body)}

    def save_profile(self, facts):
        allowed = {"display_name", "primary_apps", "occupation", "invest_exp", "age_band"}
        if set(facts) - allowed or any(not isinstance(v, str) for v in facts.values()):
            raise ValueError("Profile 欄位不合法")
        facts = {k: v.strip() for k, v in facts.items() if v.strip()}
        with self.connect() as db:
            db.execute("UPDATE profile SET version=version+1,body=? WHERE id=1", (json.dumps(facts, ensure_ascii=False),))

    def create_assessment(self, assessment):
        self.load(assessment.session_id)
        with self.connect() as db:
            db.execute('INSERT INTO assessments VALUES(?,?,?,?)', (assessment.id, assessment.session_id, 0, assessment.model_dump_json()))

    def save_assessment(self, assessment):
        updated = assessment.model_copy(update={'revision':assessment.revision + 1})
        with self.connect() as db:
            cursor = db.execute('UPDATE assessments SET body=?,revision=? WHERE id=? AND session_id=? AND revision=?',
                                (updated.model_dump_json(), updated.revision, assessment.id, assessment.session_id, assessment.revision))
            if cursor.rowcount != 1:
                raise ValueError('評估已更新，拒絕過期寫入')
        assessment.revision = updated.revision

    def load_assessment(self, sid, aid):
        from .dai.models import Assessment
        with self.connect() as db:
            row = db.execute('SELECT body FROM assessments WHERE id=? AND session_id=?', (aid, sid)).fetchone()
        if not row:
            raise ValueError('找不到此 Session 的評估')
        return Assessment.model_validate_json(row[0])

    def assessments(self, sid):
        from .dai.models import Assessment
        with self.connect() as db:
            rows = db.execute('SELECT body FROM assessments WHERE session_id=? ORDER BY rowid DESC', (sid,)).fetchall()
        return [Assessment.model_validate_json(row[0]) for row in rows]
