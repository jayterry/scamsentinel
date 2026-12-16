"""Real local-model smoke test. Uses a temporary DB, never personal data."""
import json
import tempfile
import sys
from pathlib import Path
from scamsentinel.app import App
from scamsentinel.llm import CaiModel
from scamsentinel.model_router import ModelRouter
from scamsentinel.storage import Store


def main():
    sys.stdout.reconfigure(encoding="utf-8")
    with tempfile.TemporaryDirectory() as folder:
        store = Store(Path(folder) / "smoke.sqlite")
        store.save_profile({"primary_apps": "LINE,SMS"})
        app = App(store, CaiModel(router=ModelRouter(keys=[])))
        sid = store.create().id
        for text in ["你好，你可以做什麼？", "請幫我檢查一則簡訊", "先問一下，你會保存我的資料嗎？", "簡訊正文是：您的包裹異常，請點擊 https://example.invalid 補繳費用。請送審。"]:
            s = app.chat(sid, text, lambda event: print(event, flush=True))
            print(json.dumps({"input": text, "answer": s.messages[-1].content, "status": s.task.status}, ensure_ascii=False), flush=True)
            if s.messages[-1].content.startswith("本輪未完成"):
                raise RuntimeError(s.messages[-1].content)
        assert any(o["tool"] == "call_dai" for o in s.task.observations)
        assert s.task.status in ('waiting', 'closed')
        assert store.assessments(sid)
        print("LIVE_SMOKE_PASSED", flush=True)


if __name__ == "__main__":
    main()
