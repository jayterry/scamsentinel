from typing import Literal
from pydantic import Field, model_validator
from ..models import Model


class Question(Model):
    text: str = Field(min_length=1, max_length=300)
    options: list[str] = Field(min_length=2, max_length=5)


class Axis(Model):
    status: Literal['completed', 'insufficient_context']
    score: int | None = Field(ge=1, le=10, strict=True, description='Required. Integer 1-10 when completed; null only when insufficient_context.')
    reason: str = Field(min_length=1)
    evidence: list[str] = Field(default_factory=list, description='Threat: exact quotes from input text. Context: keys in supplied facts, e.g. primary_apps, source_match, supplement.')
    case_ids: list[str] = Field(default_factory=list)
    unknowns: list[str] = Field(default_factory=list)
    question: Question | None = None
    known_facts: dict = Field(default_factory=dict)
    inconsistencies: list[str] = Field(default_factory=list)
    requested_actions: list[str] = Field(default_factory=list)

    @model_validator(mode='after')
    def valid_status(self):
        if self.status == 'completed' and (self.score is None or not self.evidence):
            raise ValueError('有效評分必須有分數與證據')
        if self.status != 'completed' and self.score is not None:
            raise ValueError('資訊不足不得填入分數')
        return self


class Action(Model):
    action: Literal['context', 'threat', 'finish', 'request_input', 'stop']
    reason: str = Field(min_length=1, description='Short decision rationale, not private chain of thought.')


class ThreatDraft(Model):
    requested_actions: list[Literal['credential_submission', 'external_install_with_privileges',
        'remote_control', 'suspicious_transfer', 'gift_card_payment', 'routine_action',
        'warning_only', 'unclear']] = Field(min_length=1,
        description='Classify what the sender asks the recipient to do, not words mentioned in a warning. Filling credentials on a linked external form is credential_submission. Installing an external APK with accessibility permissions is external_install_with_privileges.')
    status: Literal['completed', 'insufficient_context']
    score: int | None = Field(ge=1, le=10, strict=True)
    reason: str = Field(min_length=1)
    evidence_ids: list[str] = Field(default_factory=list)
    case_ids: list[str] = Field(default_factory=list)
    unknowns: list[str] = Field(default_factory=list)

    @model_validator(mode='after')
    def consistent_severity(self):
        dangerous = {'credential_submission','external_install_with_privileges','remote_control',
                     'suspicious_transfer','gift_card_payment'}
        if self.status == 'completed' and dangerous.intersection(self.requested_actions) and (self.score is None or self.score < 7):
            raise ValueError('已辨識明確危險要求，依rubric分數必須7–10；若是防詐提醒而非要求執行，應修正行動分類並說明原文。')
        return self


class Assessment(Model):
    id: str
    session_id: str
    revision: int = 0
    status: Literal['running', 'needs_input', 'completed', 'insufficient_context', 'unavailable'] = 'running'
    text: str
    source_package: str = ''
    input_origin: str = 'manual'
    sender: str = ''
    profile: dict
    supplement: str = ''
    answered_question: str = ''
    answers: int = 0
    context: Axis | None = None
    threat: Axis | None = None
    matches: list[dict] = Field(default_factory=list)
    question: Question | None = None
    risk: Literal['低', '中', '高'] | None = None
    observations: list[dict] = Field(default_factory=list)
    trace: list[str] = Field(default_factory=list)
    error: str = ''
    versions: dict = Field(default_factory=dict)
    diagnostics: list[dict] = Field(default_factory=list)


def matrix(threat: int, context: int) -> str:
    if type(threat) is not int or type(context) is not int or not (1 <= threat <= 10 and 1 <= context <= 10):
        raise ValueError('兩軸必須為 1–10 整數')
    band = lambda n: 0 if n <= 3 else 1 if n <= 6 else 2
    return (('低', '中', '高'), ('低', '中', '高'), ('中', '高', '高'))[band(context)][band(threat)]
