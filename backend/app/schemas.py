from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, StringConstraints


class ProjectCreate(BaseModel):
    name: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=200)]


class ReadModel(BaseModel):
    model_config = ConfigDict(from_attributes=True)


class ProjectView(ReadModel):
    id: int
    name: str


class ReceiptView(ReadModel):
    id: int
    project_id: int
    filename: str
    sha256: str
    imported_at: str


class ImportOutcome(BaseModel):
    filename: str
    status: Literal["imported", "duplicate", "invalid"]
    report_id: int | None = None
    message: str | None = None


class ResultView(ReadModel):
    identity: str | None
    name: str
    classname: str | None
    file: str | None
    status: Literal["PASSED", "FAILED", "ERROR", "SKIPPED"]
    duration: float | None
    failure_message: str | None
    error_message: str | None
    failure_detail: str | None
    error_detail: str | None


class RunView(ReadModel):
    id: int
    project_id: int
    report_id: int | None
    legacy_id: str | None
    timestamp: str
    exit_code: int | None
    results: list[ResultView]
