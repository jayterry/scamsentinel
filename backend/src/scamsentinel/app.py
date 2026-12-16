from threading import Lock
from uuid import uuid4
from .graph import build_graph
from .models import Message
from .memory import summarize


class App:
    def __init__(self, store, model, dai=None):
        self.store, self.model = store, model
        if dai is None:
            from .dai.agent import DaiAgent
            from .dai.llm import DaiModel
            from .dai.retrieval import CaseSearch
            router = getattr(model, 'router', None)
            url = router.ollama_url if router else 'http://localhost:11434'
            dai = DaiAgent(store, DaiModel(router=router), CaseSearch(store, url))
        self.dai = dai
        self.lock = Lock()

    def chat(self, sid, text, emit=lambda _: None):
        if not text.strip() or len(text) > 12000:
            raise ValueError("請輸入 1–12000 字的訊息")
        if not self.lock.acquire(blocking=False):
            raise ValueError("目前有請求正在處理")
        try:
            s = self.store.load(sid)
            turn_id = uuid4().hex
            s.trace = []
            s.messages.append(Message(role="user", content=text, turn_id=turn_id))
            self.store.save(s)
            try:
                result = build_graph(self.model, self.store, emit, self.dai).invoke({
                    "session": s, "request": text, "turn_id": turn_id,
                    "route": "", "answer": "", "calls": 0, "replans": 0, "history": [],
                }, {"recursion_limit": 40})
                answer = result["answer"]
            except Exception as error:
                # Reload committed observations; do not persist a partially validated proposal.
                s = self.store.load(sid)
                answer = f"本輪未完成：{type(error).__name__}：{str(error)[:350]}"
                s.trace.append(answer)
                if s.task.status == "running":
                    s.task.status, s.task.waiting_for = "waiting", "執行中斷，請確認後要求繼續；已保存的工具結果不代表整個工作完成。"
            s.messages.append(Message(role="assistant", content=answer, turn_id=turn_id))
            self.store.save(s)
            try:
                if summarize(s, self.model):
                    self.store.save(s)
                    emit("Memory：更新摘要，原文保留")
            except Exception as error:
                emit(f"摘要未更新，原文保留：{str(error)[:160]}")
            return s
        finally:
            self.lock.release()
