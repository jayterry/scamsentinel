import json
from fastapi.testclient import TestClient
from scamsentinel.app import App
from scamsentinel.mobile_api import create_api
from scamsentinel.demo_scenarios import SCENARIOS
from test_dai import Model, setup


def test_controlled_pairs_and_history_restore(tmp_path):
    store, sid, agent = setup(tmp_path, Model())
    original = store.profile()['facts']
    with TestClient(create_api(App(store, Model(), agent))) as client:
        rows = client.get('/v1/demo/scenarios').json()
        assert len(rows) == 4
        assert SCENARIOS['bank_expected']['message'] == SCENARIOS['bank_unexpected']['message']
        assert SCENARIOS['bank_expected']['supplement'] != SCENARIOS['bank_unexpected']['supplement']
        runs = [client.post(f"/v1/demo/scenarios/{s['id']}/start").json() for s in rows]
        assert len({r['session_id'] for r in runs}) == 4
        assert all(r['profile'] == runs[0]['profile'] for r in runs)
        assert '680' not in json.dumps(client.get('/v1/profile').json())
        assert len(client.get('/v1/demo/runs').json()) == 4
        titles = {r['id']: r['title'] for r in client.get('/v1/sessions').json()}
        assert titles[runs[-1]['session_id']] == runs[-1]['title']
        assert client.post('/v1/demo/restore-profile').status_code == 200
        assert client.get('/v1/profile').json() == original
        assert len(client.get('/v1/demo/runs').json()) == 4
    with TestClient(create_api(App(store, Model(), agent))) as client:
        assert len(client.get('/v1/demo/runs').json()) == 4


def test_busy_cannot_replace_profile_or_create_run(tmp_path):
    store, sid, agent = setup(tmp_path, Model())
    with TestClient(create_api(App(store, Model(), agent))) as client:
        before = store.profile()
        with store.connect() as db:
            db.execute('INSERT INTO mobile_jobs VALUES(?,?,?,?)', ('running', sid, '{}', json.dumps({'status': 'running'})))
        assert client.post('/v1/demo/scenarios/bank_expected/start').status_code == 409
        assert client.post('/v1/demo/restore-profile').status_code == 409
        assert store.profile() == before
        assert client.get('/v1/demo/runs').json() == []
        assert client.post('/v1/demo/scenarios/not-a-case/start').status_code == 404
