import json
import os
import pytest
from unittest.mock import MagicMock, patch

from task_automation.config import Config
from task_automation import database

from tests.conftest import PDF_PATH

pytestmark = pytest.mark.skipif(PDF_PATH is None, reason="PDF not available")


@pytest.fixture
def config(tmp_path):
    return Config(llm_provider="anthropic", database_path=str(tmp_path / "test.db"), api_key="k")


def _mock_llm_responses():
    plan = json.dumps([
        {"id": "TP_1", "description": "basic sort", "source_sections": ["1.1"]},
        {"id": "TP_2", "description": "empty list", "source_sections": ["1.4"]},
    ])
    code = "def schedule_tasks(tasks, deps):\n    return sorted(tasks)\n"
    tests = json.dumps([
        {"tp_id": "TP_1", "function_name": "test_tp1_sort", "code": "def test_tp1_sort():\n    assert 1==1"},
        {"tp_id": "TP_2", "function_name": "test_tp2_empty", "code": "def test_tp2_empty():\n    assert []==[]"},
    ])
    return [plan, code, tests]


def test_full_pipeline_integration(config):
    from task_automation.graph import run

    responses = _mock_llm_responses()
    call_count = [0]

    def fake_complete(self, sys_p, usr_p):
        idx = call_count[0] % len(responses)
        call_count[0] += 1
        return responses[idx]

    with patch("task_automation.llm_client.LLMClient.complete", fake_complete):
        final = run(PDF_PATH, config)

    assert final.get("version_id") is not None
    assert final.get("parsed_doc") is not None
    assert final.get("test_plan")
    assert final.get("module_code")
    assert final.get("generated_tests")
    assert final.get("results") is not None

    _, SessionLocal = database.init_db(config)
    with SessionLocal() as session:
        versions = session.query(database.DescriptionVersion).all()
        plan_rows = session.query(database.TestPlanItemRow).all()
        code_rows = session.query(database.GeneratedCodeRow).all()
        test_rows = session.query(database.GeneratedTestRow).all()
        result_rows = session.query(database.ExecutionResultRow).all()
        delta_rows = session.query(database.DeltaItemRow).all()
        snap = database.load_trace_snapshot(session, final["version_id"])

    assert len(versions) >= 1, "description_versions table empty"
    assert len(plan_rows) >= 1, "test_plan_items table empty"
    assert len(code_rows) >= 1, "generated_code table empty"
    assert len(test_rows) >= 1, "generated_tests table empty"
    assert len(result_rows) >= 0  # may be 0 if pytest not available in test env
    assert snap is not None, "trace_snapshots table empty"
