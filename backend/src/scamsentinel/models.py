from typing import Literal
from pydantic import BaseModel, Field, ConfigDict


class Model(BaseModel):
    model_config = ConfigDict(extra="forbid")


class Step(Model):
    tool: Literal["read_profile", "read_history", "call_dai"]
    purpose: str


class Task(Model):
    status: Literal["idle", "running", "waiting", "closed"] = "idle"
    goal: str = ""
    completion_criteria: list[str] = Field(default_factory=list)
    inputs: str = ""
    plan: list[Step] = Field(default_factory=list)
    observations: list[dict] = Field(default_factory=list)
    waiting_for: str = ""
    result: str = ""
    close_reason: str = ""


class Message(Model):
    role: Literal["user", "assistant"]
    content: str
    turn_id: str


class Session(Model):
    id: str
    revision: int = 0
    messages: list[Message] = Field(default_factory=list)
    summary: str = ""
    summarized_through: int = 0
    task: Task = Field(default_factory=Task)
    assessment_history: list[dict] = Field(default_factory=list)
    trace: list[str] = Field(default_factory=list)


class Entry(Model):
    action: Literal["answer", "work", "history"]
    answer: str = Field(default="", description="When action is answer, write the complete user-facing reply here. Never leave it empty for answer.")
    request: str = Field(default="", description="Brief description of what the user wants this turn.")


class Plan(Model):
    goal: str
    completion_criteria: list[str]
    inputs: str = ""
    steps: list[Step] = Field(default_factory=list, max_length=6)
    question: str = ""


class Decision(Model):
    action: Literal["continue", "revise", "ask_user", "finish", "stop"]
    answer: str = Field(min_length=1, description="必填完整的使用者回覆；ask_user 時是具體問題，stop 時說明未完成原因。不可為空。")
    inputs: str | None = Field(default=None, description="使用者補充正文時填入完整正文；沒有變更才為 null。")
    steps: list[Step] = Field(default_factory=list, max_length=6)
    close_reason: Literal["completed", "cancelled", "failed"] = "completed"


class Summary(Model):
    text: str
