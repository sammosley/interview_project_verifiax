from __future__ import annotations

import json
from datetime import datetime, timezone
from typing import Optional

from sqlalchemy import (
    Boolean,
    Column,
    DateTime,
    Float,
    ForeignKey,
    Integer,
    String,
    Text,
    create_engine,
)
from sqlalchemy.orm import DeclarativeBase, Session, sessionmaker

from task_automation.config import Config


class Base(DeclarativeBase):
    pass


class DescriptionVersion(Base):
    __tablename__ = "description_versions"
    id = Column(Integer, primary_key=True, autoincrement=True)
    pdf_path = Column(String, nullable=False)
    sha256 = Column(String(64), nullable=False)
    created_at = Column(DateTime, default=lambda: datetime.now(timezone.utc))


class TestPlanItemRow(Base):
    __tablename__ = "test_plan_items"
    id = Column(Integer, primary_key=True, autoincrement=True)
    version_id = Column(Integer, ForeignKey("description_versions.id"), nullable=False)
    tp_id = Column(String, nullable=False)
    description = Column(Text, nullable=False)
    source_sections = Column(Text, nullable=False)  # JSON list


class GeneratedCodeRow(Base):
    __tablename__ = "generated_code"
    id = Column(Integer, primary_key=True, autoincrement=True)
    version_id = Column(Integer, ForeignKey("description_versions.id"), nullable=False)
    code = Column(Text, nullable=False)
    file_path = Column(String, nullable=True)
    created_at = Column(DateTime, default=lambda: datetime.now(timezone.utc))


class GeneratedTestRow(Base):
    __tablename__ = "generated_tests"
    id = Column(Integer, primary_key=True, autoincrement=True)
    version_id = Column(Integer, ForeignKey("description_versions.id"), nullable=False)
    tp_id = Column(String, nullable=False)
    function_name = Column(String, nullable=False)
    code = Column(Text, nullable=False)


class ExecutionResultRow(Base):
    __tablename__ = "execution_results"
    id = Column(Integer, primary_key=True, autoincrement=True)
    version_id = Column(Integer, ForeignKey("description_versions.id"), nullable=False)
    test_name = Column(String, nullable=False)
    tp_id = Column(String, nullable=False)
    passed = Column(Boolean, nullable=False)
    failure_message = Column(Text, nullable=True)
    timestamp = Column(DateTime, nullable=False)


class DeltaItemRow(Base):
    __tablename__ = "delta_items"
    id = Column(Integer, primary_key=True, autoincrement=True)
    version_id = Column(Integer, ForeignKey("description_versions.id"), nullable=False)
    delta_id = Column(String, nullable=False)
    type = Column(String, nullable=False)
    tp_id = Column(String, nullable=False)
    description = Column(Text, nullable=False)


class PromptLog(Base):
    __tablename__ = "prompts"
    id = Column(Integer, primary_key=True, autoincrement=True)
    model = Column(String, nullable=False)
    system_prompt = Column(Text, nullable=False)
    user_prompt = Column(Text, nullable=False)
    response = Column(Text, nullable=False)
    latency_seconds = Column(Float, nullable=False)
    created_at = Column(DateTime, default=lambda: datetime.now(timezone.utc))


class TraceSnapshot(Base):
    __tablename__ = "trace_snapshots"
    id = Column(Integer, primary_key=True, autoincrement=True)
    version_id = Column(Integer, ForeignKey("description_versions.id"), nullable=False, unique=True)
    graph_json = Column(Text, nullable=False)
    created_at = Column(DateTime, default=lambda: datetime.now(timezone.utc))


def init_db(config: Config):
    path = config.database_path
    url = f"sqlite:///{path}" if path != ":memory:" else "sqlite:///:memory:"
    engine = create_engine(url, connect_args={"check_same_thread": False})
    Base.metadata.create_all(engine)
    SessionLocal = sessionmaker(bind=engine)
    return engine, SessionLocal


# --- repository functions ---

def save_version(session: Session, pdf_path: str, sha256: str) -> int:
    row = DescriptionVersion(pdf_path=pdf_path, sha256=sha256)
    session.add(row)
    session.commit()
    session.refresh(row)
    return row.id


def get_latest_version(session: Session, pdf_path: str) -> Optional[DescriptionVersion]:
    return (
        session.query(DescriptionVersion)
        .filter_by(pdf_path=pdf_path)
        .order_by(DescriptionVersion.created_at.desc())
        .first()
    )


def save_test_plan(session: Session, version_id: int, items) -> None:
    for item in items:
        row = TestPlanItemRow(
            version_id=version_id,
            tp_id=item.id,
            description=item.description,
            source_sections=json.dumps(item.source_sections),
        )
        session.add(row)
    session.commit()


def get_test_plan(session: Session, version_id: int):
    from task_automation.state import TestPlanItem
    rows = session.query(TestPlanItemRow).filter_by(version_id=version_id).all()
    return [
        TestPlanItem(
            id=r.tp_id,
            description=r.description,
            source_sections=json.loads(r.source_sections),
        )
        for r in rows
    ]


def save_code(session: Session, version_id: int, code: str, file_path: str = "") -> None:
    row = GeneratedCodeRow(version_id=version_id, code=code, file_path=file_path)
    session.add(row)
    session.commit()


def save_tests(session: Session, version_id: int, tests) -> None:
    for t in tests:
        row = GeneratedTestRow(
            version_id=version_id,
            tp_id=t.tp_id,
            function_name=t.function_name,
            code=t.code,
        )
        session.add(row)
    session.commit()


def save_results(session: Session, version_id: int, results) -> None:
    for r in results:
        row = ExecutionResultRow(
            version_id=version_id,
            test_name=r.test_name,
            tp_id=r.tp_id,
            passed=r.passed,
            failure_message=r.failure_message,
            timestamp=r.timestamp,
        )
        session.add(row)
    session.commit()


def save_delta(session: Session, version_id: int, delta_items) -> None:
    for d in delta_items:
        row = DeltaItemRow(
            version_id=version_id,
            delta_id=d.delta_id,
            type=d.type,
            tp_id=d.tp_id,
            description=d.description,
        )
        session.add(row)
    session.commit()


def save_trace_snapshot(session: Session, version_id: int, graph_json: str) -> None:
    existing = session.query(TraceSnapshot).filter_by(version_id=version_id).first()
    if existing:
        existing.graph_json = graph_json
    else:
        session.add(TraceSnapshot(version_id=version_id, graph_json=graph_json))
    session.commit()


def load_trace_snapshot(session: Session, version_id: int) -> Optional[str]:
    row = session.query(TraceSnapshot).filter_by(version_id=version_id).first()
    return row.graph_json if row else None
