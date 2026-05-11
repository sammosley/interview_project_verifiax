from __future__ import annotations

import json
import re

from task_automation import database, traceability
from task_automation.llm_client import LLMClient
from task_automation.state import DeltaItem, GraphState

_SYSTEM = (
    "You are a software QA engineer performing change impact analysis. "
    "Given an old test plan, a new test plan, and the sections that changed, "
    "classify each change as Added, Removed, or Modified. "
    "Return a JSON array where each element has keys: "
    '"delta_id" (string, format D_N), "type" (Added|Removed|Modified), '
    '"tp_id" (string), "description" (string explaining the change). '
    "Output ONLY the raw JSON array, no markdown fences."
)


def compute_delta(state: GraphState) -> dict:
    config = state["config"]
    G = state.get("trace_graph") or traceability.new_graph()
    version_id = state["version_id"]
    parsed_doc = state["parsed_doc"]

    engine, SessionLocal = database.init_db(config)
    with SessionLocal() as session:
        # find previous version (different row from current)
        prior = (
            session.query(database.DescriptionVersion)
            .filter(database.DescriptionVersion.pdf_path == state["pdf_path"])
            .filter(database.DescriptionVersion.id != version_id)
            .order_by(database.DescriptionVersion.created_at.desc())
            .first()
        )
        if prior is None:
            return {"delta_items": [], "test_plan": state.get("test_plan", []), "trace_graph": G}

        old_plan = database.get_test_plan(session, prior.id)
        snap = database.load_trace_snapshot(session, prior.id)

        # load the prior generated code so generate_tests (delta path) has it
        prior_code_row = (
            session.query(database.GeneratedCodeRow)
            .filter_by(version_id=prior.id)
            .first()
        )
        prior_module_code = prior_code_row.code if prior_code_row else ""

    # determine which sections changed via traceability impact
    affected_tp_ids: set[str] = set()
    if snap:
        old_G = traceability.deserialize(json.loads(snap))
        for section in parsed_doc.sections:
            node_id = f"section:{section.number}"
            # find descendants in old graph that are test plan items
            for desc in traceability.impact(old_G, node_id):
                if desc.startswith("tp:"):
                    affected_tp_ids.add(desc[3:])  # strip "tp:" prefix

    old_ids = {item.id: item for item in old_plan}
    new_plan = state.get("test_plan", [])
    new_ids = {item.id: item for item in new_plan}

    # build context for LLM
    context_old = [item.model_dump() for item in old_plan if item.id in affected_tp_ids or not affected_tp_ids]
    context_new = [item.model_dump() for item in new_plan]
    added_ids = set(new_ids) - set(old_ids)
    removed_ids = set(old_ids) - set(new_ids)
    context_new_focused = context_new if not affected_tp_ids else [
        item.model_dump() for item in new_plan
        if item.id in affected_tp_ids or item.id in added_ids
    ]

    user_prompt = (
        f"Old test plan (affected items):\n{json.dumps(context_old, indent=2)}\n\n"
        f"New test plan:\n{json.dumps(context_new_focused, indent=2)}\n\n"
        f"Newly added IDs: {sorted(added_ids)}\n"
        f"Removed IDs: {sorted(removed_ids)}"
    )

    engine2, SessionLocal2 = database.init_db(config)
    with SessionLocal2() as session2:
        client = LLMClient(config, db_session=session2)
        raw = client.complete(_SYSTEM, user_prompt)

    delta_items = _parse_delta(raw)

    # add new TP nodes to trace graph
    for item in new_plan:
        if item.id in added_ids:
            section_ids = [f"section:{s}" for s in item.source_sections]
            traceability.add_test_plan_item(G, item, section_ids)

    engine3, SessionLocal3 = database.init_db(config)
    with SessionLocal3() as session3:
        database.save_delta(session3, version_id, delta_items)

    return {
        "delta_items": delta_items,
        "test_plan": new_plan,
        "module_code": prior_module_code,
        "trace_graph": G,
    }


def _parse_delta(raw: str) -> list[DeltaItem]:
    text = re.sub(r"```[a-z]*\n?", "", raw).strip().rstrip("`").strip()
    data = json.loads(text)
    return [DeltaItem.model_validate(d) for d in data]
