"""Local Ollama + real embeddings; no personal database or private messages."""
import json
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
        store.save_profile({'primary_apps':'LINE,SMS'})
        sid = store.create().id
        agent = DaiAgent(store, DaiModel(router=ModelRouter(keys=[])), CaseSearch(store))
        a = agent.assess(sid, '您的銀行帳戶即將凍結，請立即提供密碼和簡訊驗證碼完成核實。', 'jp.naver.line.android', lambda e:print(e, flush=True))
        print(format_report(a), flush=True)
        if a.status == 'needs_input':
            a = agent.resume(sid, a.id, '我沒有申請任何帳戶核實，也沒有要求客服處理。', lambda e:print(e, flush=True))
            print(format_report(a), flush=True)
        Path('docs').mkdir(exist_ok=True)
        Path('docs/dai-live-result.json').write_text(a.model_dump_json(indent=2), encoding='utf-8')
        assert a.status == 'completed', a.error or a.status
        assert a.context.score is not None and a.threat.score is not None and a.risk
        assert all(m['simulated'] for m in a.matches)
        assert store.load(sid).task.status == 'idle'
        print('DAI_LIVE_SMOKE_PASSED', flush=True)


if __name__ == '__main__':
    main()
