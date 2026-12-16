"""Reproducible 10-persona x 50-message DAI evaluation. Default: prepare only."""
import argparse
from collections import Counter, defaultdict
import hashlib
import json
from pathlib import Path
import random
import time

from scamsentinel.storage import Store
from scamsentinel.dai.agent import DaiAgent
from scamsentinel.dai.llm import DaiModel
from scamsentinel.model_router import ModelRouter
from scamsentinel.dai.retrieval import CaseSearch


def dump(path, value):
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2)+'\n', encoding='utf-8')


def personas(seed, count=10):
    rng, result, seen = random.Random(seed), [], set()
    occupations = {'18-24':['student','office','freelance'],
                   '25-39':['office','freelance','other'],
                   '40-59':['office','freelance','other'],
                   '60+':['retired','office','freelance','other']}
    while len(result) < count:
        age = rng.choice(list(occupations))
        facts = {'age_band':age, 'occupation':rng.choice(occupations[age]),
                 'primary_apps':','.join(sorted(rng.sample(['LINE','SMS','Email','Telegram','Facebook'],rng.randint(1,4)))),
                 'invest_exp':rng.choice(['none','some','active'])}
        key = tuple(facts.items())
        if key not in seen:
            seen.add(key)
            result.append({'id':f'persona_{len(result)+1:03}', 'facts':facts})
    return result


def validate_cases(blob):
    rows = blob['cases']
    if len(rows) != 50 or Counter(r['label'] for r in rows) != {'normal':25,'scam':25}:
        raise ValueError('必須有50則：normal與scam各25則')
    if len({r['id'] for r in rows}) != 50 or len({r['text'].strip() for r in rows}) != 50:
        raise ValueError('ID與正文不可重複')
    for r in rows:
        if not 1 <= len(r['text'].strip()) <= 12000 or not isinstance(r['source_package'],str):
            raise ValueError('正文或來源不合法')
        if not r.get('label_reason'):
            raise ValueError('每則需要標籤理由')
    return rows


def metrics(rows, expected, threshold):
    counts = Counter()
    scores = defaultdict(list)
    statuses = Counter(r['status'] for r in rows)
    for r in rows:
        score = r.get('threat_score')
        if score is None:
            continue
        actual, predicted = r['label']=='scam', score>=threshold
        counts['tp' if actual and predicted else 'fn' if actual else 'fp' if predicted else 'tn'] += 1
        scores[r['case_id']].append(score)
    valid = sum(counts.values())
    ratio = lambda n,d: n/d if d else None
    positives = sum(r['label']=='scam' for r in rows)
    negatives = sum(r['label']=='normal' for r in rows)
    return {'expected':expected, 'attempted':len(rows), 'not_attempted':expected-len(rows),
            'statuses':dict(statuses), 'valid_threat_results':valid,
            'missing_threat_results':len(rows)-valid,
            'confusion_matrix':{k:counts[k] for k in ('tp','tn','fp','fn')},
            'accuracy_on_valid':ratio(counts['tp']+counts['tn'],valid),
            'recall_on_valid':ratio(counts['tp'],counts['tp']+counts['fn']),
            'fpr_on_valid':ratio(counts['fp'],counts['fp']+counts['tn']),
            'correct_fraction_of_attempted':ratio(counts['tp']+counts['tn'],len(rows)),
            'detected_fraction_of_attempted_scams':ratio(counts['tp'],positives),
            'unscored_scams':positives-counts['tp']-counts['fn'],
            'unscored_normals':negatives-counts['tn']-counts['fp'],
            'completion_rate_on_attempted':ratio(statuses['completed'],len(rows)),
            'threat_coverage_on_attempted':ratio(valid,len(rows)),
            'threat_stability':{k:{'n':len(v),'min':min(v),'max':max(v),'range':max(v)-min(v),
                'crosses_alert_threshold':min(v)<threshold<=max(v)} for k,v in scores.items()}}


def run_trial(agent, store, persona, case, threshold):
    started = time.monotonic()
    row = {'persona_id':persona['id'],'case_id':case['id'],'label':case['label'],
           'status':'unavailable','threat_score':None,'context_score':None,'risk':None}
    try:
        store.save_profile(persona['facts'])
        sid = store.create().id
        # Only message and source enter the agent; expected labels never do.
        a = agent.assess(sid,case['text'],case['source_package'])
        row.update(status=a.status, assessment=a.model_dump(), risk=a.risk,
                   threat_score=a.threat.score if a.threat and a.threat.status=='completed' else None,
                   context_score=a.context.score if a.context and a.context.status=='completed' else None)
    except Exception as error:
        row['error'] = str(error)[:1000]
    row['alert'] = None if row['threat_score'] is None else row['threat_score']>=threshold
    row['elapsed_seconds'] = round(time.monotonic()-started,3)
    return row


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--cases',type=Path,default=Path('datasets/acceptance/messages_v1.json'))
    p.add_argument('--output',type=Path,required=True,help='New directory; existing runs are never overwritten')
    p.add_argument('--seed',type=int,default=42)
    p.add_argument('--threshold',type=int,choices=range(1,11),default=4)
    p.add_argument('--run',action='store_true',help='Actually call Ollama; without this flag only prepare the plan')
    p.add_argument('--limit',type=int,help='Smoke run only: first N trials, not full acceptance')
    p.add_argument('--allow-draft',action='store_true',help='Allow explicitly unreviewed synthetic labels for development runs')
    p.add_argument('--url',default='http://localhost:11434')
    p.add_argument('--model',default='qwen2.5:7b')
    args = p.parse_args()
    raw = args.cases.read_bytes()
    blob = json.loads(raw)
    cases = validate_cases(blob)
    if args.limit is not None and not 1 <= args.limit <= 500:
        p.error('--limit 必須介於1與500')
    if args.run and blob.get('review_status') != 'human_reviewed' and not args.allow_draft:
        p.error('題庫尚未人工審閱。開發試跑可用 --allow-draft；正式驗收請先審閱標籤。')
    people = personas(args.seed)
    # Shuffle trial execution to avoid confounding model warm-up with persona.
    trials = [(person,case) for person in people for case in cases]
    random.Random(args.seed).shuffle(trials)
    args.output.mkdir(parents=True,exist_ok=False)
    plan = {'seed':args.seed,'threshold':args.threshold,'personas':people,
            'dataset_sha256':hashlib.sha256(raw).hexdigest(),'dataset_review_status':blob.get('review_status'),
            'expected_trials':500,'unique_messages':50,'model':args.model,'url':args.url,
            'followup_policy':'no_automatic_answers','limit':args.limit,
            'trials':[{'persona_id':x['id'],'case_id':y['id']} for x,y in trials],
            'notes':['50則不同訊息，500個配對，非500則獨立訊息。',
                     '威脅分數>=threshold代表警示，不等於已證實詐騙。',
                     '無情境分數真值，不計算情境或最終矩陣Acc。']}
    dump(args.output/'plan.json',plan)
    dump(args.output/'messages.json',blob)
    if not args.run:
        print(f'PREPARED: {args.output} (10 personas / 50 messages / 500 trials; no model calls)')
        return
    store = Store(args.output/'state.sqlite')
    search = CaseSearch(store,args.url)
    # Freeze actual retrieval corpus alongside the run; knowledge_draft is not wired in.
    dump(args.output/'retrieval_corpus.json',{'model':search.model,'digest':search.digest,'cases':search.cases})
    agent = DaiAgent(store,DaiModel(router=ModelRouter(args.url,args.model,keys=[])),search)
    rows = []
    try:
        with (args.output/'results.jsonl').open('w',encoding='utf-8') as out:
            for i,(person,case) in enumerate(trials[:args.limit],1):
                row = run_trial(agent,store,person,case,args.threshold)
                rows.append(row)
                out.write(json.dumps(row,ensure_ascii=False)+'\n')
                out.flush()
                print(f'{i}/500 {person["id"]} {case["id"]}: {row["status"]}',flush=True)
                summary = metrics(rows,500,args.threshold)
                summary['by_persona'] = {x['id']:metrics([r for r in rows if r['persona_id']==x['id']],50,args.threshold) for x in people}
                dump(args.output/'summary.json',summary)
    finally:
        dump(args.output/'summary.json',dict(metrics(rows,500,args.threshold),
             by_persona={x['id']:metrics([r for r in rows if r['persona_id']==x['id']],50,args.threshold) for x in people}))


if __name__ == '__main__':
    main()
