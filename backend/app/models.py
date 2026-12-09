from sqlalchemy import ForeignKey, Index, JSON, UniqueConstraint, text
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, relationship

from run_repeated_tests import utc_timestamp


class Base(DeclarativeBase):
    pass


class Project(Base):
    __tablename__ = "projects"
    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(unique=True)


class Receipt(Base):
    __tablename__ = "reports"
    __table_args__ = (UniqueConstraint("project_id", "sha256"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    project_id: Mapped[int] = mapped_column(ForeignKey("projects.id"), index=True)
    filename: Mapped[str]
    sha256: Mapped[str]
    imported_at: Mapped[str] = mapped_column(default=utc_timestamp)


class Run(Base):
    __tablename__ = "runs"
    __table_args__ = (UniqueConstraint("project_id", "legacy_id"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    project_id: Mapped[int] = mapped_column(ForeignKey("projects.id"), index=True)
    report_id: Mapped[int | None] = mapped_column(ForeignKey("reports.id"), unique=True)
    legacy_id: Mapped[str | None]
    fingerprint: Mapped[str | None]
    snapshot: Mapped[str | None]
    legacy_metadata: Mapped[dict | None] = mapped_column(JSON)
    timestamp: Mapped[str] = mapped_column(default=utc_timestamp)
    exit_code: Mapped[int | None]
    results: Mapped[list["Result"]] = relationship(order_by="Result.id")


class Result(Base):
    __tablename__ = "results"
    id: Mapped[int] = mapped_column(primary_key=True)
    run_id: Mapped[int] = mapped_column(ForeignKey("runs.id"), index=True)
    identity: Mapped[str | None]
    name: Mapped[str]
    classname: Mapped[str | None]
    file: Mapped[str | None]
    status: Mapped[str]
    duration: Mapped[float | None]
    failure_message: Mapped[str | None]
    error_message: Mapped[str | None]
    failure_detail: Mapped[str | None]
    error_detail: Mapped[str | None]


class LegacyQuarantine(Base):
    __tablename__ = "legacy_quarantine"
    __table_args__ = (UniqueConstraint("project_id", "identity", "timestamp"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    project_id: Mapped[int] = mapped_column(ForeignKey("projects.id"))
    identity: Mapped[str]
    timestamp: Mapped[str]
    snapshot: Mapped[str]
    entry: Mapped[dict] = mapped_column(JSON)


class GitHubAccount(Base):
    __tablename__ = "github_account"
    id: Mapped[int] = mapped_column(primary_key=True)
    login: Mapped[str | None]
    ciphertext: Mapped[bytes | None]


class GitHubRepository(Base):
    __tablename__ = "github_repositories"
    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=False)
    project_id: Mapped[int] = mapped_column(ForeignKey("projects.id"))
    metadata_snapshot: Mapped[dict] = mapped_column(JSON)


class GitHubSource(Base):
    __tablename__ = "github_report_sources"
    __table_args__ = (UniqueConstraint("report_id", "repository_id", "run_id", "artifact_id", "member"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    report_id: Mapped[int] = mapped_column(ForeignKey("reports.id"), index=True)
    repository_id: Mapped[int]
    run_id: Mapped[int]
    artifact_id: Mapped[int]
    member: Mapped[str]
    details: Mapped[dict] = mapped_column(JSON)


class SyncedArtifact(Base):
    __tablename__ = "github_synced_artifacts"
    project_id: Mapped[int] = mapped_column(ForeignKey("projects.id"), primary_key=True)
    repository_id: Mapped[int] = mapped_column(primary_key=True)
    run_id: Mapped[int] = mapped_column(primary_key=True)
    artifact_id: Mapped[int] = mapped_column(primary_key=True)


class QuarantineEntry(Base):
    __tablename__ = "quarantine_entries"
    __table_args__ = (Index("uq_active_quarantine", "project_id", "identity", unique=True,
                            sqlite_where=text("restored_at IS NULL")),)
    id: Mapped[int] = mapped_column(primary_key=True)
    project_id: Mapped[int] = mapped_column(ForeignKey("projects.id"), index=True)
    identity: Mapped[str]
    legacy_id: Mapped[int | None] = mapped_column(ForeignKey("legacy_quarantine.id"), unique=True)
    baseline_run_id: Mapped[int]
    restored_at: Mapped[str | None]


class RepositorySyncTime(Base):
    """Time when a manual sync last returned its artifact summary."""
    __tablename__ = "github_repository_sync_times"
    repository_id: Mapped[int] = mapped_column(ForeignKey("github_repositories.id", ondelete="CASCADE"), primary_key=True)
    finished_at: Mapped[str]


class QuarantineEvent(Base):
    __tablename__ = "quarantine_events"
    id: Mapped[int] = mapped_column(primary_key=True)
    entry_id: Mapped[int] = mapped_column(ForeignKey("quarantine_entries.id"), index=True)
    action: Mapped[str]
    actor: Mapped[str]
    timestamp: Mapped[str] = mapped_column(default=utc_timestamp)
    reason: Mapped[str]
    evidence: Mapped[dict] = mapped_column(JSON)


class Investigation(Base):
    __tablename__ = "investigations"
    __table_args__ = (Index("ix_investigations_test", "project_id", "identity", "id"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    project_id: Mapped[int] = mapped_column(ForeignKey("projects.id"))
    identity: Mapped[str]
    created_at: Mapped[str] = mapped_column(default=utc_timestamp)
    report: Mapped[dict] = mapped_column(JSON)
