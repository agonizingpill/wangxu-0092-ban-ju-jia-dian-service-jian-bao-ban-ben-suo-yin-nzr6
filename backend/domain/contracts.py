from enum import StrEnum
from typing import Annotated

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

SerialField = Annotated[int, Field(ge=1, le=2_147_483_647)]
ModelCodeField = Annotated[str, Field(pattern=r"^[A-Z]{2}-[0-9]{2}$")]
QueryField = Annotated[str, Field(min_length=1, max_length=100)]


class SnapshotState(StrEnum):
    QUEUED = "queued"
    BUILT = "built"
    ACTIVE = "active"
    RETIRED = "retired"


class RevisionInput(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True, extra="forbid")
    title: str = Field(min_length=1, max_length=100)
    body: str = Field(min_length=1, max_length=4000)
    source_file: str = Field(pattern=r"^[A-Za-z0-9][A-Za-z0-9_.-]{0,100}\.(pdf|txt)$")
    serial_from: int = Field(ge=1, le=2_147_483_647)
    serial_through: int = Field(ge=1, le=2_147_483_647)

    @model_validator(mode="after")
    def ordered_serials(self):
        if self.serial_from > self.serial_through:
            raise ValueError("序列号区间起点必须小于或等于终点")
        return self


class Revision(RevisionInput):
    id: int
    bulletin_code: str
    revision: int
    supersedes_id: int | None


class Model(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True, extra="forbid")
    code: str = Field(pattern=r"^[A-Z]{2}-[0-9]{2}$")
    display_name: str = Field(min_length=1, max_length=100)
    serial_floor: int = Field(ge=1, le=2_147_483_647)
    serial_ceiling: int = Field(ge=1, le=2_147_483_647)

    @model_validator(mode="after")
    def ordered_serials(self):
        if self.serial_floor > self.serial_ceiling:
            raise ValueError("型号区间起点必须小于或等于终点")
        return self


class Bulletin(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True, extra="forbid")
    code: str = Field(pattern=r"^[A-Z]{2}-[A-Z0-9]{2,30}$")
    required: bool = True
    model_code: str = Field(pattern=r"^[A-Z]{2}-[0-9]{2}$")


class BuildInput(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True, extra="forbid")
    label: str = Field(min_length=1, max_length=60)
    revision_ids: list[int] = Field(min_length=1, max_length=80)

    @field_validator("revision_ids")
    @classmethod
    def unique_positive_ids(cls, values):
        if any(value <= 0 for value in values) or len(set(values)) != len(values):
            raise ValueError("修订版本编号必须为不重复的正数")
        return values


class Snapshot(BaseModel):
    id: int
    label: str
    base_snapshot_id: int | None
    status: SnapshotState
    fingerprint: str | None
    build_job_id: int | None
    document_count: int


class CoverageGap(BaseModel):
    model_code: str
    bulletin_code: str
    serial_from: int
    serial_through: int


class SnapshotReview(Snapshot):
    coverage_gaps: list[CoverageGap]
    documents: list[Revision]


class SearchMatch(Revision):
    score: float
    matched_terms: list[str]


class SearchResult(BaseModel):
    snapshot_id: int
    model_code: str
    serial: int
    query_terms: list[str]
    matches: list[SearchMatch]
