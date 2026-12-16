import time
from threading import Event
from fastapi.testclient import TestClient
from scamsentinel.app import App
from scamsentinel.mobile_api import create_api
from scamsentinel.models import Entry
from scamsentinel.dai.models import Axis, Question
from test_dai import Model, setup, action, threat, context


def wait(client, sid):
    for _ in range(200):
        body = client.get('/v1/sessions/' + sid).json()
        if not any(j['status'] == 'running' for j in body['jobs']):
            return body
        time.sleep(.01)
    raise AssertionError('job did not finish')


def post(client, sid, rid='request1', **kwargs):
    return client.post(f'/v1/sessions/{sid}/jobs', json=dict(request_id=rid, kind='review', text='請提供驗證碼', **kwargs))


def test_review_resume_reconnect_and_idempotency(tmp_path):
    missing = Axis(status='insufficient_context', score=None, reason='缺背景', question=Question(text='有訂購嗎？', options=['有', '沒有']))
    model = Model(action('context'), missing, action('threat'), threat(), action('request_input'), action('context'),
                  Axis(status='completed', score=7, reason='未訂購', evidence=['supplement'], inconsistencies=['本人未訂購']), action('finish'))
    store, sid, agent = setup(tmp_path, model)
    with TestClient(create_api(App(store, Model(), agent))) as client:
        assert post(client, sid).status_code == 202
        first = wait(client, sid)
        a = first['assessments'][0]
        assert a['status'] == 'needs_input' and a['risk'] is None
        assert a['question']['options']
        assert first['jobs'][0]['events']
        assert first['jobs'][0]['assessment_id'] == a['id']
        assert first['jobs'][0]['turn_id'] == first['session']['messages'][0]['turn_id']
        assert post(client, sid).status_code == 202
        assert len(wait(client, sid)['assessments']) == 1
        response = client.post(f'/v1/sessions/{sid}/jobs', json=dict(request_id='answer1', kind='answer', text='沒有訂購', assessment_id=a['id']))
        assert response.status_code == 202
        final = wait(client, sid)
        assert final['assessments'][0]['risk'] == '高'
        assert final['assessments'][0]['id'] == a['id']
        assert model.roles.count('threat') == 1
        assert len(final['session']['messages']) == 4
        assert len(final['jobs']) == 2
        assert final['jobs'][1]['assessment_id'] == a['id']
        assert final['jobs'][1]['turn_id'] == final['session']['messages'][-1]['turn_id']
        other = client.post('/v1/sessions', json={}).json()['id']
        assert post(client, other).status_code == 409
        assert client.post(f'/v1/sessions/{other}/jobs', json=dict(request_id='wrong-session', kind='answer', text='有', assessment_id=a['id'])).status_code == 400
    # Reload the API and verify stored history, scores, and events survive.
    with TestClient(create_api(App(store, Model(), agent))) as client:
        restored = client.get(f'/v1/sessions/{sid}').json()
        assert restored['assessments'][0]['risk'] == '高'
        assert restored['jobs'][0]['events'] == first['jobs'][0]['events']


def test_input_source_and_profile_validation(tmp_path):
    store, sid, agent = setup(tmp_path, Model(action('context'), context(), action('threat'), threat(), action('finish')))
    with TestClient(create_api(App(store, Model(), agent))) as client:
        assert post(client, sid, source_package='0912345678', input_origin='sms').status_code == 422
        assert client.post(f'/v1/sessions/{sid}/jobs', json=dict(request_id='blank', kind='review', text='   ')).status_code == 422
        assert client.put('/v1/profile', json={'age_band': '60+', 'primary_apps': 'LINE'}).status_code == 200
        assert client.get('/v1/profile').json()['age_band'] == '60+'
        assert client.put('/v1/profile', json={'user_id': 'pretend-multiuser'}).status_code == 422
        assert post(client, sid, input_origin='notification', source_package='jp.naver.line.android').status_code == 202
        a = wait(client, sid)['assessments'][0]
        assert a['source_package'] == 'jp.naver.line.android' and a['input_origin'] == 'notification'
        assert a['risk'] == '高'


def test_chat_and_failed_assessment_are_visible(tmp_path):
    store, sid, agent = setup(tmp_path, Model(RuntimeError('模型暫時離線')))
    with TestClient(create_api(App(store, Model(Entry(action='answer', answer='你好')), agent))) as client:
        assert client.post(f'/v1/sessions/{sid}/jobs', json=dict(request_id='chat1', kind='chat', text='你好')).status_code == 202
        chat = wait(client, sid)
        assert chat['session']['messages'][-1]['content'] == '你好'
        assert chat['jobs'][0]['turn_id'] == chat['session']['messages'][-1]['turn_id']
        post(client, sid)
        result = wait(client, sid)
        assert result['assessments'][0]['status'] == 'unavailable'
        assert result['assessments'][0]['risk'] is None
        assert '模型暫時離線' in result['assessments'][0]['error']


def test_busy_rejects_parallel_model_and_profile_writes(tmp_path):
    entered, release = Event(), Event()
    class SlowModel:
        def generate(self, *args, **kwargs):
            entered.set()
            assert release.wait(5)
            return Entry(action='answer', answer='完成')
    store, sid, agent = setup(tmp_path, Model())
    with TestClient(create_api(App(store, SlowModel(), agent))) as client:
        try:
            assert client.post(f'/v1/sessions/{sid}/jobs', json=dict(request_id='slow', kind='chat', text='你好')).status_code == 202
            assert entered.wait(2)
            assert post(client, sid).status_code == 409
            assert client.put('/v1/profile', json={'primary_apps':'SMS'}).status_code == 409
        finally:
            release.set()
        assert wait(client, sid)['jobs'][0]['status'] == 'finished'


def test_restart_marks_stale_job_interrupted(tmp_path):
    import json
    store, sid, agent = setup(tmp_path, Model())
    api = create_api(App(store, Model(), agent))
    api.state.jobs.pool.shutdown()
    with store.connect() as db:
        db.execute('INSERT INTO mobile_jobs VALUES(?,?,?,?)', ('old', sid, '{}', json.dumps(dict(id='old', status='running', events=['開始'], error=''))))
    with TestClient(create_api(App(store, Model(), agent))) as client:
        job = client.get(f'/v1/sessions/{sid}').json()['jobs'][0]
        assert job['status'] == 'interrupted' and job['events'] == ['開始']
