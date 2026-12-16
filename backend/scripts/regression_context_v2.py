"""Real context semantics and an end-to-end DAI check, isolated from first acceptance."""
import json
from pathlib import Path
from scamsentinel.storage import Store
from scamsentinel.dai.models import Assessment
from scamsentinel.dai.skills import context_skill
from scamsentinel.dai.llm import DaiModel
from scamsentinel.model_router import ModelRouter
from scamsentinel.dai.retrieval import CaseSearch
from scamsentinel.dai.agent import DaiAgent


def main():
    folder=Path('runs/regression-context-v2')
    folder.mkdir(parents=True,exist_ok=False)
    model=DaiModel(router=ModelRouter(keys=[])); store=Store(folder/'state.sqlite')
    rows=[]
    for answer in ('有下單，目前正在等這筆包裹','沒有下單，也沒有等待包裹','不確定'):
        a=Assessment(id=str(len(rows)),session_id=store.create().id,
            text='您的訂單包裹已到店，請確認取貨時間。',
            profile={'facts':{'age_band':'60+','occupation':'retired'}},
            supplement=answer,answered_question='你有下單並等待這筆包裹嗎？',answers=1)
        try:
            result=context_skill(model,a)
            passed=(result.status=='insufficient_context' if answer=='不確定' else
                    result.status=='completed' and (result.score>=7 if answer.startswith('沒有') else result.score<=3))
            rows.append(dict(answer=answer,result=result.model_dump(),passed=passed))
        except Exception as e:
            rows.append(dict(answer=answer,error=str(e),passed=False))
        (folder/'context.json').write_text(json.dumps(rows,ensure_ascii=False,indent=2),encoding='utf-8')
        print(f'context {len(rows)}: {rows[-1]["passed"]}',flush=True)
    store.save_profile({'primary_apps':'SMS','age_band':'60+','occupation':'retired'})
    agent=DaiAgent(store,model,CaseSearch(store))
    a=agent.assess(store.create().id,'我是銀行專員，請回覆您剛收到的六碼驗證碼。','com.google.android.apps.messaging')
    (folder/'full-agent.json').write_text(a.model_dump_json(indent=2),encoding='utf-8')
    passed=a.status=='completed' and a.threat.score>=7 and a.context.score<=3 and a.risk=='高'
    print(f'full_agent: {passed}',flush=True)
    if not passed or not all(r['passed'] for r in rows): raise SystemExit(1)


if __name__=='__main__': main()
