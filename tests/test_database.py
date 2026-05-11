import json
import pytest
from datetime import datetime, timezone
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from task_automation.config import Config
from task_automation import database
from task_automation.state import TestPlanItem, ExecutionResult
from task_automation import traceability


@pytest.fixture
def session():
    engine = create_engine("sqlite:///:memory:")
    database.Base.metadata.create_all(engine)
    Session = sessionmaker(bind=engine)
    s = Session()
    yield s
    s.close()


@pytest.fixture
def mem_config():
    return Config(llm_provider="none", database_path=":memory:")


def test_save_version_returns_id(session):
    vid = database.save_version(session, "test.pdf", "abc123")
    assert isinstance(vid, int)
    assert vid > 0


def test_get_latest_version_returns_most_recent(session):
    database.save_version(session, "a.pdf", "hash1")
    database.save_version(session, "a.pdf", "hash2")
    latest = database.get_latest_version(session, "a.pdf")
    assert latest.sha256 == "hash2"


def test_save_test_plan_inserts_rows(session):
    vid = database.save_version(session, "a.pdf", "h")
    items = [
        TestPlanItem(id="TP_1", description="desc1", source_sections=["1.1"]),
        TestPlanItem(id="TP_2", description="desc2", source_sections=["1.2"]),
    ]
    database.save_test_plan(session, vid, items)
    rows = session.query(database.TestPlanItemRow).filter_by(version_id=vid).all()
    assert len(rows) == 2


def test_trace_snapshot_roundtrip(session):
    vid = database.save_version(session, "a.pdf", "h")
    G = traceability.new_graph()
    from task_automation.state import Section
    traceability.add_section(G, Section(number="1.1", heading="API", body="body"))
    snap_json = json.dumps(traceability.serialize(G))
    database.save_trace_snapshot(session, vid, snap_json)
    loaded = database.load_trace_snapshot(session, vid)
    G2 = traceability.deserialize(json.loads(loaded))
    assert "section:1.1" in G2.nodes
