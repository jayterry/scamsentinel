from typing import TypedDict, Literal
from pydantic import create_model
from uuid import uuid4
from langgraph.graph import StateGraph, START, END
from .models import Assessment, Action, Question, matrix
from .skills import context_skill, threat_skill

REACT = '''你是單一 ReAct 決策角色，沒有 Planner/Replanner。
只能選 allowed_actions 中的動作。context 執行情境 Skill；threat 執行威脅 Skill。
已完成的 Skill 不重跑。沒有分數的不足資訊不是成功。
兩軸 completed 才選 finish；其中有不足，且兩軸都已嘗試後選 request_input（若允許），否則 stop。
不自行評分，不向使用者發話，不呼叫任何其他工具。reason 只寫簡短決策依據。
'''


class State(TypedDict):
    assessment: Assessment
    route: str
    turns: int


class DaiAgent:
    def __init__(self, store, model, search):
        self.store, self.model, self.search = store, model, search

    def assess(self, sid, text, source_package='', emit=lambda _: None):
        if not text.strip() or len(text) > 12000:
            raise ValueError('待審正文需為 1–12000 字')
        a = Assessment(id=uuid4().hex, session_id=sid, text=text, source_package=source_package,
                       profile=self.store.profile(), versions={'rubric':'mvp-v2.1', 'matrix':'mvp-v1',
                       'model':getattr(self.model, 'name', 'test'), 'embedding':self.search.model,
                       'cases':self.search.digest, 'skills':'v2.1', 'simulated':True})
        self.store.create_assessment(a)
        return self._run(a, emit)

    def resume(self, sid, aid, answer, emit=lambda _: None):
        a = self.store.load_assessment(sid, aid)
        if a.status != 'needs_input' or a.answers >= 1:
            raise ValueError('此評估目前不能補充，或已達追問上限')
        if not answer.strip() or len(answer) > 2000:
            raise ValueError('補充內容需為 1–2000 字')
        a.answered_question = a.question.text
        a.supplement, a.answers, a.status, a.question = answer, a.answers + 1, 'running', None
        if a.context and a.context.status != 'completed':
            a.context = None
        self.store.save_assessment(a)
        return self._run(a, emit)

    def _run(self, a, emit):
        def record(label):
            a.trace.append(label)
            emit(label)

        def react(state):
            if state['turns'] >= 6:
                raise ValueError('DAI ReAct 已達決策上限')
            allowed = [name for name in ('context', 'threat') if getattr(a, name) is None]
            if not allowed:
                if a.context.status == a.threat.status == 'completed':
                    allowed = ['finish']
                elif a.context.status != 'completed' and a.context.question and a.answers == 0:
                    allowed = ['request_input', 'stop']
                else:
                    allowed = ['stop']
            record('DAI ReAct：判斷下一步')
            action_schema = create_model('AllowedDaiAction', __base__=Action, action=(Literal[tuple(allowed)], ...))
            d = self.model.generate('react', action_schema, {'allowed_actions':allowed, 'context':a.context.model_dump() if a.context else None,
                'threat':a.threat.model_dump() if a.threat else None, 'observations':a.observations[-4:]}, instructions=REACT)
            if d.action not in allowed:
                raise ValueError('DAI 選擇不允許或重複的動作：' + d.action)
            record('DAI 決策：' + d.action)
            return {'route':d.action, 'turns':state['turns']+1}

        def skill(name):
            def execute(state):
                record('DAI Skill：' + name)
                try:
                    result = context_skill(self.model, a) if name == 'context' else threat_skill(self.model, self.search, a)
                except Exception as error:
                    a.observations.append({'skill':name, 'status':'unavailable', 'error':str(error)[:300]})
                    self.store.save_assessment(a)
                    raise
                setattr(a, name, result)
                a.observations.append({'skill':name, 'status':result.status, 'result':result.model_dump()})
                self.store.save_assessment(a)
                record('DAI Observation：' + result.status)
                return {}
            return execute

        def finish(state):
            if not a.context or not a.threat or a.context.status != 'completed' or a.threat.status != 'completed':
                raise ValueError('缺少有效兩軸，拒絕計算矩陣')
            a.risk = matrix(a.threat.score, a.context.score)
            a.status = 'completed'
            record('程式矩陣：' + a.risk)
            return {}

        def request_input(state):
            q = a.context.question
            options = list(dict.fromkeys(q.options + ['不確定', '略過']))
            a.question = Question(text=q.text, options=options[:3] + [o for o in ('不確定', '略過') if o not in options[:3]])
            a.status = 'needs_input'
            return {}

        def stop(state):
            a.status = 'insufficient_context'
            return {}

        graph = StateGraph(State)
        graph.add_node('react', react)
        for name in ('context', 'threat'):
            graph.add_node(name, skill(name))
            graph.add_edge(name, 'react')
        for name, node in [('finish', finish), ('request_input', request_input), ('stop', stop)]:
            graph.add_node(name, node)
            graph.add_edge(name, END)
        graph.add_edge(START, 'react')
        graph.add_conditional_edges('react', lambda s:s['route'], {n:n for n in ('context', 'threat', 'finish', 'request_input', 'stop')})
        try:
            graph.compile().invoke({'assessment':a, 'route':'', 'turns':0}, {'recursion_limit':20})
        except Exception as error:
            a.status, a.error, a.risk = 'unavailable', str(error)[:400], None
            record('DAI 停止：' + a.error)
        self.store.save_assessment(a)
        return a


def format_report(a):
    lines = ['【DAI 評估｜案例為模擬資料】', '狀態：' + a.status]
    for title, axis in [('訊息威脅', a.threat), ('情境風險', a.context)]:
        lines.append(f'{title}：{axis.score if axis and axis.score is not None else "無法評分"}' + (' / 10' if axis and axis.score else ''))
        if axis:
            lines.append(axis.reason)
    lines.append('最終風險：' + (a.risk or '尚無完整結果'))
    if a.question:
        lines.append(a.question.text)
        lines.append('／'.join(a.question.options))
    if a.error:
        lines.append(a.error)
    lines.append('模擬案例僅驗證流程；分數不是詐騙機率。')
    return '\n'.join(lines)
