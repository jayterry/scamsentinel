import pytest
from scamsentinel.app import App
from scamsentinel.storage import Store
from scamsentinel.models import Entry, Plan, Step, Decision, Summary
from scamsentinel.dai.models import Assessment


class OfflineDai:
    def assess(self, sid, text, emit=lambda _:None):
        return Assessment(id='test-offline', session_id=sid, text=text, profile={'facts':{}},
                          status='unavailable', error='測試服務離線，沒有風險評分')


def make_app(store, model):
    return App(store, model, dai=OfflineDai())


class ScriptedModel:
    """Deterministic model substitute only in tests, never a runtime demo mode."""
    def __init__(self, *results):
        self.results = list(results)
        self.roles = []

    def generate(self, role, schema, context):
        self.roles.append(role)
        result = self.results.pop(0)
        if isinstance(result, Exception):
            raise result
        assert isinstance(result, schema)
        return result


def test_wait_aside_resume_and_unavailable_dai(tmp_path):
    store = Store(tmp_path / "state.sqlite")
    sid = store.create().id
    model = ScriptedModel(
        Entry(action="work"), Plan(goal="審查簡訊", completion_criteria=["有效評分"], question="請提供正文"),
        Entry(action="answer", answer="我能協助防詐與送審。"),
        Entry(action="work"),
        Decision(action="revise", answer="送審", inputs="您的包裹需繳費", steps=[Step(tool="call_dai", purpose="評估")]),
        Decision(action="stop", answer="DAI 尚未實作，無法評分。", close_reason="failed"),
    )
    app = make_app(store, model)
    assert app.chat(sid, "幫我看簡訊").task.status == "waiting"
    assert app.chat(sid, "你可以做什麼").task.waiting_for == "請提供正文"
    result = app.chat(sid, "您的包裹需繳費")
    assert result.task.status == "closed"
    assert result.task.close_reason == "failed"
    assert result.task.observations[0]["output"]["status"] == "unavailable"
    assert model.roles[-1] == "replan"
    assert Store(tmp_path / "state.sqlite").load(sid).task == result.task


def test_real_tool_plan_execute_replan(tmp_path):
    store = Store(tmp_path / "state.sqlite")
    store.save_profile({"primary_apps": "LINE"})
    model = ScriptedModel(Entry(action="work"), Plan(goal="讀取常用管道", completion_criteria=["讀取成功"], steps=[Step(tool="read_profile", purpose="讀取")]), Decision(action="finish", answer="你常用 LINE。"))
    result = make_app(store, model).chat(store.create().id, "查詢常用管道")
    assert result.task.status == "closed"
    assert result.task.observations[0]["output"]["profile"]["facts"]["primary_apps"] == "LINE"
    assert model.roles == ["entry", "plan", "replan"]


def test_summary_cursor_and_failure(tmp_path):
    store = Store(tmp_path / "state.sqlite")
    sid = store.create().id
    model = ScriptedModel(*([Entry(action="answer", answer="回答")] * 5), RuntimeError("summary offline"))
    app = make_app(store, model)
    for _ in range(5):
        result = app.chat(sid, "你好")
    assert len(result.messages) == 10
    assert result.summarized_through == 0
    app.model = ScriptedModel(Entry(action="answer", answer="回答"), Summary(text="六輪問候。"))
    result = app.chat(sid, "你好")
    assert result.summarized_through == 12
    assert len(result.messages) == 12
    assert result.task.status == "idle"


def test_stale_save_and_session_isolation(tmp_path):
    store = Store(tmp_path / "state.sqlite")
    a, b = store.create(), store.create()
    stale = store.load(a.id)
    store.save(a)
    with pytest.raises(ValueError, match="過期"):
        store.save(stale)
    assert store.load(b.id).revision == 0


def test_database_handles_close_after_operations(tmp_path):
    path = tmp_path / "state.sqlite"
    store = Store(path)
    s = store.create()
    store.save(s)
    store.load(s.id)
    store.profile()
    # On Windows an open sqlite handle prevents rename/unlink.
    path.rename(tmp_path / "closed.sqlite")


def test_non_retryable_failure_cannot_be_declared_success(tmp_path):
    store = Store(tmp_path / "state.sqlite")
    model = ScriptedModel(Entry(action="work"), Plan(goal="評分", completion_criteria=["評分"], inputs="正文", steps=[Step(tool="call_dai", purpose="評分")]), Decision(action="finish", answer="已完成評分"))
    result = make_app(store, model).chat(store.create().id, "評估正文")
    assert result.task.status == "closed"
    assert result.task.close_reason == "failed"
    assert "沒有風險評分" in result.messages[-1].content
    assert result.task.observations[-1]["output"]["status"] == "unavailable"


def test_history_read_leaves_waiting_task_unchanged(tmp_path):
    store = Store(tmp_path / "state.sqlite")
    s = store.create()
    s.task.status, s.task.goal, s.task.waiting_for = "waiting", "審查", "請提供正文"
    store.save(s)
    model = ScriptedModel(Entry(action="history"), Entry(action="answer", answer="目前還在等待正文。"))
    result = make_app(store, model).chat(s.id, "剛剛做到哪裡")
    assert result.task == s.task


def test_tool_budget_stops_loop(tmp_path):
    store = Store(tmp_path / "state.sqlite")
    step = Step(tool="read_profile", purpose="讀取")
    model = ScriptedModel(Entry(action="work"), Plan(goal="讀取", completion_criteria=["讀取"], steps=[step]), *[Decision(action="revise", answer="繼續", steps=[step]) for _ in range(6)])
    result = make_app(store, model).chat(store.create().id, "讀取資料")
    assert len(result.task.observations) == 6
    assert "上限" in result.messages[-1].content


def test_waiting_survives_restart_then_cancel(tmp_path):
    path = tmp_path / "state.sqlite"
    store = Store(path)
    sid = store.create().id
    model = ScriptedModel(Entry(action="work"), Plan(goal="審查", completion_criteria=["報告"], question="請補正文"))
    make_app(store, model).chat(sid, "請審查")
    reopened = Store(path)
    assert reopened.load(sid).task.waiting_for == "請補正文"
    model = ScriptedModel(Entry(action="work"), Decision(action="stop", answer="已取消。", close_reason="cancelled"))
    result = make_app(reopened, model).chat(sid, "取消")
    assert result.task.status == "closed"
    assert result.task.close_reason == "cancelled"
    assert result.task.observations == []


def test_non_retryable_dai_replan_cannot_loop(tmp_path):
    store = Store(tmp_path / "state.sqlite")
    step = Step(tool="call_dai", purpose="送審")
    model = ScriptedModel(Entry(action="work"), Plan(goal="評分", completion_criteria=["評分"], inputs="正文", steps=[step]), Decision(action="revise", answer="再試一次", steps=[step]))
    result = make_app(store, model).chat(store.create().id, "請評估")
    assert model.roles == ["entry", "plan", "replan"]
    assert len(result.task.observations) == 1
    assert result.task.status == "closed"
    assert result.task.close_reason == "failed"


