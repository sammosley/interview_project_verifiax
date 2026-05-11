from __future__ import annotations

from langgraph.graph import END, StateGraph

from task_automation.config import Config
from task_automation.nodes.check_version import check_version
from task_automation.nodes.compute_delta import compute_delta
from task_automation.nodes.generate_code import generate_code
from task_automation.nodes.generate_plan import generate_plan
from task_automation.nodes.generate_tests import generate_tests
from task_automation.nodes.parse_pdf import parse_pdf
from task_automation.nodes.run_tests import run_tests
from task_automation.state import GraphState


def _route(state: GraphState) -> str:
    # First run (no prior version) → full generation path.
    # Updated or re-run PDF (prior exists) → delta path.
    return "delta" if state.get("has_prior_version", False) else "full"


def build_graph(config: Config):
    workflow = StateGraph(GraphState)

    workflow.add_node("parse_pdf", parse_pdf)
    workflow.add_node("check_version", check_version)
    workflow.add_node("generate_plan", generate_plan)
    workflow.add_node("generate_code", generate_code)
    workflow.add_node("generate_tests", generate_tests)
    workflow.add_node("compute_delta", compute_delta)
    workflow.add_node("run_tests", run_tests)

    workflow.set_entry_point("parse_pdf")
    workflow.add_edge("parse_pdf", "check_version")
    workflow.add_conditional_edges(
        "check_version",
        _route,
        {"full": "generate_plan", "delta": "compute_delta"},
    )
    workflow.add_edge("generate_plan", "generate_code")
    workflow.add_edge("generate_code", "generate_tests")
    workflow.add_edge("compute_delta", "generate_tests")
    workflow.add_edge("generate_tests", "run_tests")
    workflow.add_edge("run_tests", END)

    try:
        from langgraph.checkpoint.sqlite import SqliteSaver
        checkpointer = SqliteSaver.from_conn_string(config.database_path)
        app = workflow.compile(checkpointer=checkpointer)
    except Exception:
        app = workflow.compile()

    return app


def run(pdf_path: str, config: Config) -> GraphState:
    app = build_graph(config)
    initial: GraphState = {"pdf_path": pdf_path, "config": config}
    final = app.invoke(initial)
    return final
