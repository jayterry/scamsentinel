import pytest
from scamsentinel.storage import Store
from scamsentinel.dai.agent import DaiAgent
from scamsentinel.dai.models import Axis, Action, Question, ThreatDraft, matrix
from scamsentinel.dai.retrieval import CaseSearch, cosine
from scamsentinel.dai.skills import source_match
from scamsentinel.app import App
from scamsentinel.models import Entry, Plan, Step, Decision


class Model:
    name = 'test-model'
    def __init__(self, *results):
        self.results, self.roles = list(results), []
    def generate(self, role, schema, context, **kwargs):
        self.roles.append(role)
        value = self.results.pop(0)
        if isinstance(value, Exception):
            raise value
        return schema.model_validate(value.model_dump())


class Embeddings:
    def embed_documents(self, texts):
        return [[1.0, float(i)] for i, _ in enumerate(texts)]
    def embed_query(self, text):
        return [1., 0.]


def setup(tmp_path, model):
    store = Store(tmp_path / 'db.sqlite')
    store.save_profile({'primary_apps':'LINE'})
    sid = store.create().id
    search = CaseSearch(store, embedding=Embeddings())
    return store, sid, DaiAgent(store, model, search)


def action(name):
    return Action(action=name, reason='依評估結果決定')


def context(score=2):
    return Axis(status='completed', score=score, reason='符合常用管道', evidence=['primary_apps'])


def threat(score=8):
    return ThreatDraft(requested_actions=['credential_submission'], status='completed', score=score, reason='要求驗證碼', evidence_ids=['s1'], case_ids=['sim-001'])


def test_complete_react_matrix_and_shared_memory(tmp_path):
    model = Model(action('threat'), threat(), action('context'), context(), action('finish'))
    store, sid, agent = setup(tmp_path, model)
    before = store.load(sid)
    a = agent.assess(sid, '請提供驗證碼', 'jp.naver.line.android')
    assert a.status == 'completed' and a.risk == '高'
    assert model.roles == ['react', 'threat', 'react', 'context', 'react']
    assert store.load(sid) == before
    assert store.assessments(sid)[0].id == a.id
    assert all(c['simulated'] for c in a.matches)


def test_followup_keeps_threat_and_profile_snapshot(tmp_path):
    missing = Axis(status='insufficient_context', score=None, reason='缺少訂購背景', question=Question(text='最近有訂購嗎？', options=['有','沒有','不確定']))
    model = Model(action('context'), missing, action('threat'), threat(), action('request_input'), action('context'),
                  Axis(status='completed', score=7, reason='明確未訂購', evidence=['supplement'], inconsistencies=['本人未訂購，但通知要求處理訂單']), action('finish'))
    store, sid, agent = setup(tmp_path, model)
    a = agent.assess(sid, '請提供驗證碼')
    assert a.status == 'needs_input' and a.risk is None
    assert '略過' in a.question.options
    store.save_profile({'primary_apps':'Telegram'})
    resumed = agent.resume(sid, a.id, '沒有訂購')
    assert resumed.status == 'completed'
    assert resumed.profile['facts']['primary_apps'] == 'LINE'
    assert model.roles.count('threat') == 1
    assert store.profile()['facts']['primary_apps'] == 'Telegram'
    with pytest.raises(ValueError):
        agent.resume(sid, a.id, '再補充')


def test_unknown_after_one_answer_has_no_matrix(tmp_path):
    missing = Axis(status='insufficient_context', score=None, reason='未知', question=Question(text='有訂購嗎？', options=['有','不確定']))
    model = Model(action('context'), missing, action('threat'), threat(), action('request_input'), action('context'), missing, action('stop'))
    _, sid, agent = setup(tmp_path, model)
    a = agent.assess(sid, '請提供驗證碼')
    a = agent.resume(sid, a.id, '不確定')
    assert a.status == 'insufficient_context' and a.risk is None
    assert a.threat.score == 8


def test_forged_evidence_rejected(tmp_path):
    invalid = ThreatDraft(requested_actions=['credential_submission'], status='completed', score=9, reason='危險', evidence_ids=['s999'])
    model = Model(action('threat'), invalid, invalid)
    _, sid, agent = setup(tmp_path, model)
    a = agent.assess(sid, '請提供驗證碼')
    assert a.status == 'unavailable' and a.risk is None
    assert len(a.diagnostics) == 2
    assert model.roles.count('threat') == 2


def test_wrong_session_cannot_resume(tmp_path):
    model = Model(action('context'), RuntimeError('offline'))
    store, sid, agent = setup(tmp_path, model)
    a = agent.assess(sid, '請提供驗證碼')
    with pytest.raises(ValueError, match='Session'):
        agent.resume(store.create().id, a.id, '有')


def test_disallow_duplicate_skill_and_premature_finish(tmp_path):
    model = Model(action('context'), context(), action('context'))
    _, sid, agent = setup(tmp_path, model)
    a = agent.assess(sid, '請提供驗證碼', 'jp.naver.line.android')
    assert a.status == 'unavailable' and len(a.observations) == 1
    agent.model = Model(action('finish'))
    b = agent.assess(sid, '請提供驗證碼')
    assert b.status == 'unavailable' and b.risk is None


def test_all_100_matrix_cells():
    for t in range(1, 11):
        for c in range(1, 11):
            expected = '高' if t >= 7 or (t >= 4 and c >= 7) else '中' if t >= 4 or c >= 7 else '低'
            assert matrix(t, c) == expected
    for bad in [0, 11, True, 2.5]:
        with pytest.raises(ValueError):
            matrix(bad, 5)


def test_cosine_and_source():
    assert cosine([1., 0.], [1., 0.]) == 1
    assert cosine([1., 0.], [0., 1.]) == 0
    with pytest.raises(ValueError):
        cosine([1.], [0.])
    assert source_match('org.telegram.messenger', {'facts':{'primary_apps':'LINE'}})['match'] == 'not_listed'
    assert source_match('', {'facts':{'primary_apps':'LINE'}})['match'] == 'unknown'
    assert source_match('jp.naver.line.android', {'facts':{}})['match'] == 'unknown'


def test_cai_calls_separate_dai_then_replanner(tmp_path):
    missing = Axis(status='insufficient_context', score=None, reason='缺少來源', question=Question(text='從什麼管道收到？', options=['LINE','SMS','不確定']))
    model = Model(action('context'), missing, action('threat'), threat(), action('request_input'),
                  action('context'), Axis(status='completed', score=2, reason='已補充常用來源', evidence=['supplement']), action('finish'))
    store, sid, dai = setup(tmp_path, model)
    step = Step(tool='call_dai', purpose='評估')
    cai = Model(Entry(action='work'), Plan(goal='評估', completion_criteria=['有效報告'], inputs='請提供驗證碼', steps=[step]), Decision(action='ask_user', answer='請補充'),
                Entry(action='work'), Decision(action='revise', answer='接續', steps=[step]), Decision(action='finish', answer='評分完成'))
    app = App(store, cai, dai)
    assert app.chat(sid, '請評估').task.status == 'waiting'
    session = app.chat(sid, 'LINE')
    assert session.task.status == 'closed' and session.task.close_reason == 'completed'
    assert cai.roles == ['entry','plan','replan','entry','replan','replan']
    assert '最終風險：高' in session.messages[-1].content
    assert model.roles.count('threat') == 1
    assert store.assessments(sid)[0].answered_question == '從什麼管道收到？'
