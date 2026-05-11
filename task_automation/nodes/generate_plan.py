from __future__ import annotations

import json
import re

from task_automation import database, traceability
from task_automation.llm_client import LLMClient
from task_automation.state import GraphState, TestPlanItem

_SYSTEM = (
    "You are a software QA engineer. Given a software module description, produce a comprehensive "
    "test plan as a JSON array. Each element must have exactly these keys: "
    '"id" (string, format TP_N), "description" (string), "source_sections" (array of strings). '
    "Cover all normal cases, edge cases, boundary conditions, and error conditions. "
    "Output ONLY the raw JSON array, no markdown fences."
)


def generate_plan(state: GraphState) -> dict:
    config = state["config"]
    doc = state["parsed_doc"]
    G = state.get("trace_graph") or traceability.new_graph()

    doc_text = "\n\n".join(
        f"Section {s.number} — {s.heading}\n{s.body}" for s in doc.sections
    )

    engine, SessionLocal = database.init_db(config)
    with SessionLocal() as session:
        client = LLMClient(config, db_session=session)
        raw = client.complete(_SYSTEM, doc_text)

    items = _parse_items(raw)

    # rebuild trace graph with TP nodes
    for item in items:
        section_ids = [f"section:{s}" for s in item.source_sections]
        traceability.add_test_plan_item(G, item, section_ids)

    engine2, SessionLocal2 = database.init_db(config)
    with SessionLocal2() as session2:
        database.save_test_plan(session2, state["version_id"], items)

    return {"test_plan": items, "trace_graph": G}


def _parse_items(raw: str) -> list[TestPlanItem]:
    # strip possible markdown fences
    text = re.sub(r"```[a-z]*\n?", "", raw).strip().rstrip("`").strip()
    data = json.loads(text)
    return [TestPlanItem.model_validate(d) for d in data]
