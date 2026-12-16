from typing import TypedDict
from uuid import uuid4
from langgraph.graph import StateGraph, START, END
from .models import Session, Task, Entry, Plan, Decision
from .memory import context


class State(TypedDict):
    session: Session
    request: str
    turn_id: str
    route: str
    answer: str
    calls: int
    replans: int
    history: list


def build_graph(model, store, emit=lambda _: None, dai=None):
    def record(state, label):
        state["session"].trace.append(label)
        emit(label)

    def pack(state):
        data = context(state["session"], store.profile(), state["request"])
        data["requested_history"] = state.get("history", [])
        observations = state["session"].task.observations
        data["latest_observation"] = observations[-1] if observations else None
        data['recent_assessments'] = [a.model_dump() for a in store.assessments(state['session'].id)[:2]]
        if len(str(data)) > 30000:
            raise ValueError("歷史內容超過上下文上限，請縮小查詢範圍")
        return data

    def entry(state):
        record(state, "CAI：理解本輪需求")
        d = model.generate("entry", Entry, pack(state))
        route = d.action
        if route == "work":
            route = "replan" if state["session"].task.status in ("running", "waiting") else "plan"
        if route == "answer" and not d.answer.strip():
            raise ValueError("模型未提供回答")
        return {"route": route, "answer": d.answer}

    def history(state):
        if state["calls"] >= 6:
            raise ValueError("已達資料讀取上限")
        record(state, "Memory：讀取歷史紀錄（不修改 task）")
        s = state["session"]
        return {"history": [{"messages": [m.model_dump() for m in s.messages[:-1]],
                              "assessments": [a.model_dump() for a in store.assessments(s.id)]}], "calls": state["calls"] + 1}

    def plan(state):
        record(state, "Planner：建立工作目標與計畫")
        d = model.generate("plan", Plan, pack(state))
        s = state["session"]
        if not d.goal.strip():
            raise ValueError("工作目標不能空白")
        if s.task.observations or s.task.result:
            s.assessment_history.append(s.task.model_dump())
        s.task = Task(status="waiting" if d.question else "running", goal=d.goal,
                      completion_criteria=d.completion_criteria, inputs=d.inputs,
                      plan=d.steps, waiting_for=d.question)
        store.save(s)
        return {"route": "answer" if d.question else ("execute" if d.steps else "replan"), "answer": d.question}

    def execute(state):
        s = state["session"]
        if state["calls"] >= 6:
            raise ValueError("已達工具執行上限")
        if not s.task.plan:
            return {}
        step = s.task.plan[0]
        record(state, f"Executor：{step.tool}")
        if step.tool == "read_profile":
            output = {"status": "completed", "profile": store.profile()}
        elif step.tool == "read_history":
            output = {"status": "completed", "history": [a.model_dump() for a in store.assessments(s.id)[:5]]}
        elif not s.task.inputs.strip():
            output = {"status": "needs_input", "reason": "缺少待審正文"}
        else:
            from .dai.agent import format_report
            previous = next((o for o in reversed(s.task.observations) if o['tool'] == 'call_dai'), None)
            pending = previous['output'] if previous else {}
            if pending.get('status') == 'needs_input' and pending.get('assessment_id'):
                saved = store.load_assessment(s.id, pending['assessment_id'])
                report = dai.resume(s.id, saved.id, state['request'], emit) if saved.status == 'needs_input' else saved
            elif pending.get('status') == 'completed' and previous['input'] == s.task.inputs:
                report = store.load_assessment(s.id, pending['assessment_id'])
            else:
                report = dai.assess(s.id, s.task.inputs, emit=emit)
            output = {'status':report.status if report.status in ('completed', 'needs_input') else 'unavailable',
                      'assessment_id':report.id, 'retryable':False, 'reason':format_report(report),
                      'report':report.model_dump()}
        s.task.observations.append({"id": uuid4().hex, "turn_id": state["turn_id"],
                                    "tool": step.tool, "input": s.task.inputs, "output": output})
        s.task.plan = s.task.plan[1:]
        store.save(s)
        record(state, f"Observation：{output['status']}")
        return {"calls": state["calls"] + 1}

    def replan(state):
        if state["replans"] >= 6:
            raise ValueError("已達重規劃上限")
        record(state, "Replanner：依本輪需求與 Observation 決定下一步")
        d = model.generate("replan", Decision, pack(state))
        s = state["session"]
        latest = s.task.observations[-1]["output"] if s.task.observations else {}
        if latest.get("status") == "unavailable" and latest.get("retryable") is False:
            # The Replanner still sees every observation. Policy prohibits retrying
            # a non-retryable failure or treating it as successful completion.
            d = Decision(action="stop", answer=latest["reason"], close_reason="failed")
            record(state, "Policy：不可重試的工具結果，結束工作")
        if s.task.status == "idle":
            raise ValueError("沒有目前工作，不能修改工作狀態")
        if latest.get('status') == 'needs_input' and latest.get('assessment_id') and s.task.observations[-1]['turn_id'] == state['turn_id']:
            d = Decision(action='ask_user', answer=latest['reason'])
        if d.inputs is not None and not (latest.get('status') == 'needs_input' and latest.get('assessment_id')):
            s.task.inputs = d.inputs
        route = "answer"
        if d.action in ("continue", "revise"):
            if d.action == "revise":
                s.task.plan = d.steps
            if not s.task.plan:
                raise ValueError("沒有可執行的剩餘步驟")
            s.task.status, s.task.waiting_for = "running", ""
            route = "execute"
        elif d.action == "ask_user":
            if not d.answer.strip():
                raise ValueError("等待狀態缺少問題")
            s.task.status, s.task.waiting_for = "waiting", d.answer
        else:
            if d.action == "finish":
                if not s.task.observations or s.task.observations[-1]["output"]["status"] != "completed":
                    raise ValueError("沒有有效執行結果，拒絕宣告完成")
                last_dai = next((o for o in reversed(s.task.observations) if o['tool'] == 'call_dai'), None)
                if last_dai and last_dai['output']['status'] != 'completed':
                    raise ValueError("DAI 未完成，不能用其他工具成功宣告審查完成")
                if last_dai:
                    d.answer = last_dai['output']['reason']
            s.task.status = "closed"
            s.task.close_reason = "completed" if d.action == "finish" else ("cancelled" if d.close_reason == "cancelled" else "failed")
            s.task.result, s.task.waiting_for = d.answer, ""
        record(state, f"決策：{d.action}")
        store.save(s)
        return {"route": route, "answer": d.answer, "replans": state["replans"] + 1}

    g = StateGraph(State)
    for name, node in [("entry", entry), ("history", history), ("plan", plan), ("execute", execute), ("replan", replan)]:
        g.add_node(name, node)
    g.add_edge(START, "entry")
    g.add_conditional_edges("entry", lambda s: s["route"], {"answer": END, "plan": "plan", "replan": "replan", "history": "history"})
    g.add_edge("history", "entry")
    g.add_conditional_edges("plan", lambda s: s["route"], {"answer": END, "execute": "execute", "replan": "replan"})
    g.add_edge("execute", "replan")
    g.add_conditional_edges("replan", lambda s: s["route"], {"answer": END, "execute": "execute"})
    return g.compile()
