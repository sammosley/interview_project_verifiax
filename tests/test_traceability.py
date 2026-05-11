import pytest
from task_automation.state import ExecutionResult, GeneratedTest, Section, TestPlanItem
from task_automation import traceability
from datetime import datetime, timezone


def make_section(num="1.3", heading="Error Handling"):
    return Section(number=num, heading=heading, body="some body")


def make_tp(tp_id="TP_13", desc="test desc", sections=None):
    return TestPlanItem(id=tp_id, description=desc, source_sections=sections or ["1.3"])


def make_test(tp_id="TP_13", fn="test_tp_13_foo"):
    return GeneratedTest(tp_id=tp_id, function_name=fn, code="def test_tp_13_foo(): pass")


def make_result(fn="test_tp_13_foo"):
    return ExecutionResult(
        test_name=fn, tp_id="TP_13", passed=True,
        timestamp=datetime.now(timezone.utc)
    )


def test_add_section_creates_node():
    G = traceability.new_graph()
    node_id = traceability.add_section(G, make_section("1.3"))
    assert node_id == "section:1.3"
    assert G.nodes["section:1.3"]["type"] == "section"


def test_add_test_plan_item_creates_edge():
    G = traceability.new_graph()
    traceability.add_section(G, make_section("1.3"))
    tp = make_tp("TP_13", sections=["1.3"])
    node_id = traceability.add_test_plan_item(G, tp, ["section:1.3"])
    assert node_id == "tp:TP_13"
    assert G.has_edge("section:1.3", "tp:TP_13")


def test_impact_returns_descendants():
    G = traceability.new_graph()
    traceability.add_section(G, make_section("1.3"))
    tp = make_tp("TP_13", sections=["1.3"])
    traceability.add_test_plan_item(G, tp, ["section:1.3"])
    t = make_test("TP_13", "test_tp_13_foo")
    traceability.add_generated_test(G, t, "TP_13")
    r = make_result("test_tp_13_foo")
    test_node = "test:test_tp_13_foo"
    traceability.add_result(G, r, test_node)

    descendants = traceability.impact(G, "section:1.3")
    assert "tp:TP_13" in descendants
    assert "test:test_tp_13_foo" in descendants


def test_impact_no_descendants():
    G = traceability.new_graph()
    traceability.add_section(G, make_section("1.3"))
    result = traceability.impact(G, "section:1.3")
    assert result == []


def test_serialize_deserialize_roundtrip():
    G = traceability.new_graph()
    traceability.add_section(G, make_section("1.3"))
    tp = make_tp("TP_13", sections=["1.3"])
    traceability.add_test_plan_item(G, tp, ["section:1.3"])

    data = traceability.serialize(G)
    G2 = traceability.deserialize(data)

    assert set(G2.nodes) == set(G.nodes)
    assert set(G2.edges) == set(G.edges)
