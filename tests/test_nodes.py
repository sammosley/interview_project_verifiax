import json
import os
import pytest
from unittest.mock import MagicMock, patch
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from task_automation.config import Config
from task_automation import database
from task_automation.state import GraphState, TestPlanItem, GeneratedTest

from tests.conftest import PDF_PATH

pytestmark = pytest.mark.skipif(PDF_PATH is None, reason="PDF not available")


@pytest.fixture
def mem_config(tmp_path):
    db_path = str(tmp_path / "test.db")
    return Config(llm_provider="none", database_path=db_path)


def _make_state(config, **extra) -> GraphState:
    state: GraphState = {"pdf_path": PDF_PATH, "config": config}
    state.update(extra)
    return state


# --- parse_pdf ---

def test_parse_pdf_node(mem_config):
    from task_automation.nodes.parse_pdf import parse_pdf
    result = parse_pdf(_make_state(mem_config))
    assert result["parsed_doc"] is not None
    assert result["doc_hash"]
    assert result["trace_graph"] is not None


# --- check_version ---

def test_check_version_first_call_is_new(mem_config):
    from task_automation.nodes.parse_pdf import parse_pdf
    from task_automation.nodes.check_version import check_version
    state = _make_state(mem_config)
    state.update(parse_pdf(state))
    result = check_version(state)
    assert result["is_new_version"] is True
    assert isinstance(result["version_id"], int)


def test_check_version_same_hash_not_new(mem_config):
    from task_automation.nodes.parse_pdf import parse_pdf
    from task_automation.nodes.check_version import check_version
    state = _make_state(mem_config)
    state.update(parse_pdf(state))
    r1 = check_version(state)
    state.update(r1)
    r2 = check_version(state)
    assert r2["is_new_version"] is False


# --- generate_plan ---

def test_generate_plan_node(mem_config, tmp_path):
    from task_automation.nodes.parse_pdf import parse_pdf
    from task_automation.nodes.check_version import check_version
    from task_automation.nodes.generate_plan import generate_plan

    config = Config(llm_provider="anthropic", database_path=str(tmp_path / "t.db"), api_key="k")
    state = _make_state(config)
    state.update(parse_pdf(state))
    state.update(check_version(state))

    mock_items = [
        {"id": "TP_1", "description": "test basic", "source_sections": ["1.1"]},
        {"id": "TP_2", "description": "test error", "source_sections": ["1.3"]},
    ]
    with patch("task_automation.nodes.generate_plan.LLMClient") as MockClient:
        instance = MockClient.return_value
        instance.complete.return_value = json.dumps(mock_items)
        result = generate_plan(state)

    assert len(result["test_plan"]) == 2
    assert all(isinstance(i, TestPlanItem) for i in result["test_plan"])


# --- generate_code ---

def test_generate_code_node(mem_config, tmp_path):
    from task_automation.nodes.parse_pdf import parse_pdf
    from task_automation.nodes.check_version import check_version
    from task_automation.nodes.generate_code import generate_code

    config = Config(llm_provider="anthropic", database_path=str(tmp_path / "t.db"), api_key="k")
    state = _make_state(config)
    state.update(parse_pdf(state))
    state.update(check_version(state))

    with patch("task_automation.nodes.generate_code.LLMClient") as MockClient:
        instance = MockClient.return_value
        instance.complete.return_value = "def schedule_tasks(tasks, deps): return sorted(tasks)"
        result = generate_code(state)

    assert result["module_code"]
    assert len(result["module_code"]) > 0


# --- generate_tests ---

def test_generate_tests_node(mem_config, tmp_path):
    from task_automation.nodes.parse_pdf import parse_pdf
    from task_automation.nodes.check_version import check_version
    from task_automation.nodes.generate_tests import generate_tests

    config = Config(llm_provider="anthropic", database_path=str(tmp_path / "t.db"), api_key="k")
    state = _make_state(config)
    state.update(parse_pdf(state))
    state.update(check_version(state))
    state["test_plan"] = [TestPlanItem(id="TP_1", description="desc", source_sections=["1.1"])]
    state["module_code"] = "def schedule_tasks(tasks, deps): return tasks"

    mock_tests = [{"tp_id": "TP_1", "function_name": "test_tp1", "code": "def test_tp1(): pass"}]
    with patch("task_automation.nodes.generate_tests.LLMClient") as MockClient:
        instance = MockClient.return_value
        instance.complete.return_value = json.dumps(mock_tests)
        result = generate_tests(state)

    assert len(result["generated_tests"]) == 1
    assert result["generated_tests"][0].tp_id == "TP_1"


# --- compute_delta ---

def test_compute_delta_only_sends_affected_items(mem_config, tmp_path):
    from task_automation.nodes.parse_pdf import parse_pdf
    from task_automation.nodes.check_version import check_version
    from task_automation.nodes.generate_plan import generate_plan
    from task_automation.nodes.compute_delta import compute_delta
    from task_automation import database, traceability
    import json

    config = Config(llm_provider="anthropic", database_path=str(tmp_path / "t.db"), api_key="k")

    # --- first run: save a version + test plan ---
    state = _make_state(config)
    state.update(parse_pdf(state))
    state.update(check_version(state))  # has_prior_version=False
    # manually insert an old test plan for the prior version
    _, SL = database.init_db(config)
    with SL() as s:
        old_items = [
            TestPlanItem(id="TP_1", description="old desc", source_sections=["1.1"]),
            TestPlanItem(id="TP_2", description="old error desc", source_sections=["1.3"]),
        ]
        database.save_test_plan(s, state["version_id"], old_items)
        G = state.get("trace_graph") or traceability.new_graph()
        for item in old_items:
            traceability.add_test_plan_item(G, item, [f"section:{s_}" for s_ in item.source_sections])
        database.save_trace_snapshot(s, state["version_id"], json.dumps(traceability.serialize(G)))

    # --- second run: different version_id to simulate update ---
    state2 = _make_state(config)
    state2.update(parse_pdf(state2))
    # force a new version row
    _, SL2 = database.init_db(config)
    with SL2() as s2:
        new_vid = database.save_version(s2, state2["pdf_path"], "newhash999")
    state2["version_id"] = new_vid
    state2["has_prior_version"] = True
    state2["test_plan"] = [
        TestPlanItem(id="TP_1", description="updated desc", source_sections=["1.1"]),
        TestPlanItem(id="TP_2", description="old error desc", source_sections=["1.3"]),
        TestPlanItem(id="TP_3", description="new item", source_sections=["1.1"]),
    ]

    sent_prompts = []

    def fake_complete(self_inner, sys_p, usr_p):
        sent_prompts.append(usr_p)
        return json.dumps([
            {"delta_id": "D_1", "type": "Modified", "tp_id": "TP_1", "description": "desc changed"},
            {"delta_id": "D_2", "type": "Added", "tp_id": "TP_3", "description": "new item"},
        ])

    from unittest.mock import patch
    with patch("task_automation.llm_client.LLMClient.complete", fake_complete):
        result = compute_delta(state2)

    # only affected TP_1 (section 1.1) and new TP_3 should be in the LLM prompt — not TP_2 (1.3)
    assert len(sent_prompts) == 1
    assert "TP_1" in sent_prompts[0]
    assert len(result["delta_items"]) == 2
    assert result["delta_items"][0].type == "Modified"


# --- run_tests ---

def test_run_tests_passing(mem_config, tmp_path):
    from task_automation.nodes.parse_pdf import parse_pdf
    from task_automation.nodes.check_version import check_version
    from task_automation.nodes.run_tests import run_tests

    state = _make_state(mem_config)
    state.update(parse_pdf(state))
    state.update(check_version(state))
    state["module_code"] = "def schedule_tasks(tasks, deps): return sorted(tasks)"
    state["generated_tests"] = [
        GeneratedTest(tp_id="TP_1", function_name="test_trivial", code="def test_trivial():\n    assert 1 == 1")
    ]

    result = run_tests(state)
    assert len(result["results"]) > 0
    assert all(r.passed for r in result["results"])
