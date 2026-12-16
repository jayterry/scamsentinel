from pathlib import Path
import re
from typing import Literal
from pydantic import create_model, Field
from .models import Axis, Question, ThreatDraft

PACKAGES = {'jp.naver.line.android':'LINE', 'org.telegram.messenger':'Telegram',
            'com.google.android.gm':'Email', 'com.facebook.katana':'Facebook',
            'com.google.android.apps.messaging':'SMS', 'com.samsung.android.messaging':'SMS'}


def source_match(package, profile):
    channel = PACKAGES.get(package)
    apps = {x.strip().casefold() for x in profile['facts'].get('primary_apps', '').replace('，', ',').split(',') if x.strip()}
    match = 'unknown' if not channel or not apps else ('matched' if channel.casefold() in apps else 'not_listed')
    return {'source_package':package, 'channel':channel, 'match':match, 'provenance':'system_notification' if package else 'unknown'}


def context_skill(model, assessment):
    # Demographics are background, not evidence of a transaction contradiction.
    facts = {k:v for k,v in assessment.profile['facts'].items() if k == 'primary_apps'}
    match = source_match(assessment.source_package, assessment.profile)
    if match['match'] != 'unknown':
        facts['source_match'] = match
    if assessment.supplement and assessment.supplement.strip() not in ('不確定', '略過'):
        facts['supplement'] = {'question':assessment.answered_question, 'answer':assessment.supplement}
    # Only source-channel facts cannot support severe personal-context conflict.
    # This bounds unsupported scores; the model still chooses the score/reason.
    source_only = 'supplement' not in facts
    ceiling = (3 if match['match'] == 'matched' else 6) if source_only else 10
    if source_only and match['match'] != 'matched':
        facts = {}
    instructions = Path(__file__).parent.joinpath('skills/context/SKILL.md').read_text(encoding='utf-8')
    schema = create_model('ContextAxis', __base__=Axis,
        score=(int | None, Field(ge=1, le=ceiling, strict=True, description=f'Completed: integer 1-{ceiling}; insufficient: null. Message danger is excluded.')),
        evidence=(list[Literal[tuple(facts)]] if facts else list[str], Field(default_factory=list, description='Only supplied fact keys, not their values.')))
    if not facts:
        schema = create_model('MissingContextAxis', __base__=schema,
                              status=(Literal['insufficient_context'], ...), score=(Literal[None], ...))
        if assessment.answers == 0:
            schema = create_model('QuestionRequiredAxis', __base__=schema, question=(Question, ...))
    # With only channel habits there is nothing in the body to compare against
    # a confirmed personal event. Do not expose threat language as false context evidence.
    source_scope = source_only and match['match'] == 'matched'
    result = model.generate('context', schema, {'text': '本次僅比對通知來源與常用管道；沒有其他已確認個人事件。' if source_scope else assessment.text,
                                           'facts':facts, 'source':match,
                                           'already_answered':assessment.answers > 0,
                                           'evidence_rule':f'本次情境分數上限 {ceiling}。僅依來源相符不能聲稱背景嚴重衝突；敏感資料索取是另一個威脅分數。'}, instructions=instructions)
    if set(result.evidence) - set(facts):
        raise ValueError('情境引用不存在的事實：' + str(set(result.evidence) - set(facts)))
    if result.case_ids:
        raise ValueError('情境 Skill 不可引用威脅案例')
    if result.score is not None and result.score >= 4:
        if 'supplement' not in result.evidence or not result.inconsistencies:
            raise ValueError('情境不一致評分必須引用本次確認事實並列出矛盾')
    # The model cannot invent the facts shown in the report.
    result.known_facts = {key:facts[key] for key in result.evidence}
    if source_scope:
        result.unknowns.append('本次情境僅涵蓋來源使用習慣，不能確認交易或發送者身分。')
    return result


def segments(text):
    # Preserve exact slices, including punctuation and whitespace. Never split URLs at dots.
    parts = re.findall(r'[^。！？\n]+[。！？\n]*|[。！？\n]+', text)
    return {f's{i+1}':part for i,part in enumerate(parts) if part.strip()}


def threat_skill(model, search, assessment):
    if not assessment.matches:
        assessment.matches = search.search(assessment.text)
    instructions = Path(__file__).parent.joinpath('skills/threat/SKILL.md').read_text(encoding='utf-8')
    spans = segments(assessment.text)
    schema = create_model('ThreatSelection', __base__=ThreatDraft,
                          evidence_ids=(list[Literal[tuple(spans)]], ...))
    data = {'segments':spans, 'cases':assessment.matches}
    for attempt in range(2):
        draft = None
        try:
            draft = model.generate('threat', schema, data, instructions=instructions)
            if set(draft.evidence_ids) - set(spans):
                raise ValueError('引用不存在的原文片段ID')
            if set(draft.case_ids) - {c['id'] for c in assessment.matches}:
                raise ValueError('引用未檢索到的案例')
            return Axis(status=draft.status, score=draft.score, reason=draft.reason,
                        evidence=[spans[k] for k in dict.fromkeys(draft.evidence_ids)],
                        case_ids=draft.case_ids, unknowns=draft.unknowns, requested_actions=draft.requested_actions)
        except ValueError as error:
            raw = getattr(error, 'raw_output', None)
            if raw is None and draft is not None:
                raw = draft.model_dump()
            if raw is None and hasattr(error, 'errors'):
                raw = error.errors(include_url=False, include_context=False)
            assessment.diagnostics.append({'skill':'threat','attempt':attempt+1,
                                           'error':str(error),'invalid_output':raw})
            if attempt:
                raise
            data = {**data, 'validation_feedback':str(error),
                    'repair_instruction':'修正結構或引用。只選提供的片段ID及案例ID，不重寫原文；不得為了通過驗證降低風險。'}
