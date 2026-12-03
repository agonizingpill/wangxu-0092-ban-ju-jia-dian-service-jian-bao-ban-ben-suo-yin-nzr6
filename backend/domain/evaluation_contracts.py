from datetime import datetime
from enum import StrEnum

from pydantic import BaseModel, ConfigDict, Field

from .contracts import ModelCodeField, QueryField, SerialField


class CaseStatus(StrEnum):
    OPEN = "open"
    ESCALATED = "escalated"
    FINALIZED = "finalized"


class RunStatus(StrEnum):
    QUEUED = "queued"
    RUNNING = "running"
    COMPLETED = "completed"
    FAILED = "failed"


class EvaluationCaseInput(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True, extra="forbid")
    model_code: ModelCodeField
    serial: SerialField
    query: QueryField


class AnnotationInput(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True, extra="forbid")
    bulletin_code: str = Field(pattern=r"^[A-Z]{2}-[A-Z0-9]{2,30}$")
    note: str | None = Field(default=None, max_length=500)


class AdjudicationInput(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True, extra="forbid")
    bulletin_code: str = Field(pattern=r"^[A-Z]{2}-[A-Z0-9]{2,30}$")
    note: str | None = Field(default=None, max_length=500)


class Annotation(BaseModel):
    id: int
    actor: str
    bulletin_code: str
    note: str | None
    created_at: datetime
    updated_at: datetime


class EvaluationCase(BaseModel):
    id: int
    model_code: str
    serial: int
    query: str
    status: CaseStatus
    correct_bulletin: str | None
    finalized_at: datetime | None
    decision_source: str | None
    decided_by: str | None
    decision_note: str | None
    created_by: str
    created_at: datetime
    annotations: list[Annotation]


class RunInput(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True, extra="forbid")
    label: str = Field(min_length=1, max_length=60)
    baseline_snapshot_id: int = Field(gt=0)
    candidate_snapshot_id: int = Field(gt=0)


class RunCaseEffect(BaseModel):
    case_id: int
    bulletin_code: str
    model_code: str
    serial: int
    query: str
    baseline_rank: int | None
    candidate_rank: int | None
    baseline_position: str
    candidate_position: str


class RunCaseDetail(RunCaseEffect):
    baseline_snapshot_id: int
    candidate_snapshot_id: int
    status: str
    regressed: bool


class EvaluationRun(BaseModel):
    id: int
    label: str
    baseline_snapshot_id: int
    candidate_snapshot_id: int
    status: RunStatus
    job_id: int | None
    claimed_at: datetime | None
    error: str | None
    created_at: datetime
    completed_at: datetime | None
    cases_selected: bool
    total_cases: int
    evaluated_cases: int
    regressions: list[RunCaseEffect]


class RunCaseRecord(BaseModel):
    case_id: int
    bulletin_code: str
    model_code: str
    serial: int
    query: str
    status: str
    baseline_rank: int | None
    candidate_rank: int | None
    baseline_position: str
    candidate_position: str
    regressed: bool
    evaluated_at: datetime | None


class EvaluationRunDetail(EvaluationRun):
    cases: list[RunCaseRecord]
