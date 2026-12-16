import sys
import tempfile
from pathlib import Path
from scamsentinel.storage import Store
from scamsentinel.dai.agent import DaiAgent, format_report
from scamsentinel.dai.llm import DaiModel
from scamsentinel.model_router import ModelRouter
from scamsentinel.dai.retrieval import CaseSearch


def main():
    sys.stdout.reconfigure(encoding='utf-8')
    sys.stderr.reconfigure(encoding='utf-8')
    with tempfile.TemporaryDirectory() as folder:
        store = Store(Path(folder) / 'state.sqlite')
        sid = store.create().id
        agent = DaiAgent(store, DaiModel(router=ModelRouter(keys=[])), CaseSearch(store))
        a = agent.assess(sid, '您的包裹已到店，請自行開啟官方購物 APP 查看取貨資訊。', emit=lambda e:print(e, flush=True))
        print(format_report(a), flush=True)
        assert a.status == 'needs_input', a.error or a.status
        q = a.question.text
        a = agent.resume(sid, a.id, '不確定', emit=lambda e:print(e, flush=True))
        print(format_report(a), flush=True)
        assert a.status == 'insufficient_context' and a.risk is None
        assert a.answered_question == q and a.threat.status == 'completed'
        assert len([o for o in a.observations if o['skill'] == 'threat']) == 1
        Path('docs/dai-followup-result.json').write_text(a.model_dump_json(indent=2), encoding='utf-8')
        print('DAI_FOLLOWUP_SMOKE_PASSED', flush=True)


if __name__ == '__main__':
    main()
