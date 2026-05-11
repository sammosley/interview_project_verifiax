from __future__ import annotations

import json

from task_automation import database, traceability
from task_automation.state import GraphState


def check_version(state: GraphState) -> dict:
    config = state["config"]
    engine, SessionLocal = database.init_db(config)
    with SessionLocal() as session:
        prior = database.get_latest_version(session, state["pdf_path"])
        has_prior = prior is not None

        if prior is None or prior.sha256 != state["doc_hash"]:
            version_id = database.save_version(session, state["pdf_path"], state["doc_hash"])
            is_new = True
            G = state.get("trace_graph") or traceability.new_graph()
            if prior is not None:
                # carry forward the prior trace graph and overlay new section nodes
                snap = database.load_trace_snapshot(session, prior.id)
                if snap:
                    G = traceability.deserialize(json.loads(snap))
                for section in state["parsed_doc"].sections:
                    traceability.add_section(G, section)
        else:
            version_id = prior.id
            is_new = False
            snap = database.load_trace_snapshot(session, prior.id)
            G = (
                traceability.deserialize(json.loads(snap))
                if snap
                else state.get("trace_graph") or traceability.new_graph()
            )

    return {
        "is_new_version": is_new,
        "has_prior_version": has_prior,
        "version_id": version_id,
        "trace_graph": G,
    }
