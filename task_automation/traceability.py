from __future__ import annotations

import networkx as nx

from task_automation.state import ExecutionResult, GeneratedTest, Section, TestPlanItem


def new_graph() -> nx.DiGraph:
    return nx.DiGraph()


def add_section(G: nx.DiGraph, section: Section) -> str:
    node_id = f"section:{section.number}"
    G.add_node(node_id, type="section", label=section.heading)
    return node_id


def add_test_plan_item(G: nx.DiGraph, item: TestPlanItem, section_ids: list[str]) -> str:
    node_id = f"tp:{item.id}"
    G.add_node(node_id, type="test_plan_item", label=item.description)
    for sid in section_ids:
        G.add_edge(sid, node_id, relationship="informs")
    return node_id


def add_generated_test(G: nx.DiGraph, test: GeneratedTest, tp_id: str) -> str:
    node_id = f"test:{test.function_name}"
    G.add_node(node_id, type="generated_test", label=test.function_name)
    tp_node = f"tp:{tp_id}"
    if tp_node in G:
        G.add_edge(tp_node, node_id, relationship="implemented_by")
    return node_id


def add_result(G: nx.DiGraph, result: ExecutionResult, test_node_id: str) -> str:
    import uuid
    node_id = f"result:{uuid.uuid4()}"
    G.add_node(
        node_id,
        type="result",
        label=result.test_name,
        passed=result.passed,
    )
    if test_node_id in G:
        G.add_edge(test_node_id, node_id, relationship="produces")
    return node_id


def impact(G: nx.DiGraph, node_id: str) -> list[str]:
    if node_id not in G:
        return []
    return list(nx.descendants(G, node_id))


def serialize(G: nx.DiGraph) -> dict:
    return nx.node_link_data(G)


def deserialize(data: dict) -> nx.DiGraph:
    return nx.node_link_graph(data, directed=True, multigraph=False)
