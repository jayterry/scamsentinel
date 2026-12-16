import importlib.util
import json
from pathlib import Path

import pytest
from scamsentinel.storage import Store
from scamsentinel.dai.models import Assessment, Axis

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location('acceptance_dai', ROOT/'scripts/acceptance_dai.py')
acceptance = importlib.util.module_from_spec(spec)
spec.loader.exec_module(acceptance)


def test_personas_reproducible_unique_and_persist_age(tmp_path):
    a = acceptance.personas(42)
    assert a == acceptance.personas(42)
    assert a != acceptance.personas(43)
    assert len({json.dumps(x['facts'],sort_keys=True) for x in a}) == 10
    store = Store(tmp_path/'state.sqlite')
    for p in a:
        store.save_profile(p['facts'])
        assert store.profile()['facts'] == p['facts']
        if p['facts']['occupation']=='retired':
            assert p['facts']['age_band']=='60+'


def test_case_balance_and_duplicates():
    blob = json.loads((ROOT/'datasets/acceptance/messages_v1.json').read_bytes())
    assert len(acceptance.validate_cases(blob)) == 50
    blob['cases'][1]['text'] = blob['cases'][0]['text']
    with pytest.raises(ValueError,match='重複'):
        acceptance.validate_cases(blob)


def test_metrics_keep_failures_and_threshold():
    rows = [dict(case_id='a',label='scam',threat_score=4,status='completed'),
            dict(case_id='a',label='scam',threat_score=3,status='completed'),
            dict(case_id='b',label='normal',threat_score=4,status='completed'),
            dict(case_id='c',label='normal',threat_score=1,status='needs_input'),
            dict(case_id='d',label='scam',threat_score=None,status='unavailable')]
    m = acceptance.metrics(rows,500,4)
    assert m['confusion_matrix'] == dict(tp=1,tn=1,fp=1,fn=1)
    assert m['accuracy_on_valid']==0.5 and m['correct_fraction_of_attempted']==0.4
    assert m['recall_on_valid']==0.5 and m['fpr_on_valid']==0.5
    assert m['completion_rate_on_attempted']==0.6
    assert m['unscored_scams']==1 and m['not_attempted']==495
    assert m['threat_stability']['a']['crosses_alert_threshold']
    assert acceptance.metrics([],500,4)['accuracy_on_valid'] is None


def test_trial_sends_no_label_and_does_not_answer_questions(tmp_path):
    store = Store(tmp_path/'state.sqlite')
    class Agent:
        def assess(self,sid,text,source):
            assert text=='測試正文' and source=='package'
            return Assessment(id='a',session_id=sid,text=text,profile=store.profile(),status='needs_input',
                              threat=Axis(status='completed',score=4,reason='測試',evidence=['測試正文']))
    row = acceptance.run_trial(Agent(),store,acceptance.personas(42)[0],
           dict(id='case',text='測試正文',source_package='package',label='scam'),4)
    assert row['status']=='needs_input' and row['alert'] is True
    assert row['context_score'] is None and row['risk'] is None
    assert row['assessment']['profile']['facts']['age_band']
    class Broken:
        def assess(self,*args):
            raise RuntimeError('service down')
    failed=acceptance.run_trial(Broken(),store,acceptance.personas(42)[0],
           dict(id='case',text='測試正文',source_package='',label='normal'),4)
    assert failed['status']=='unavailable' and failed['threat_score'] is None
