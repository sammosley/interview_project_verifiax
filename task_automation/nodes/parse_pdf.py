from __future__ import annotations

from task_automation import pdf_extractor, traceability
from task_automation.state import GraphState


def parse_pdf(state: GraphState) -> dict:
    doc = pdf_extractor.extract(state["pdf_path"])
    G = traceability.new_graph()
    for section in doc.sections:
        traceability.add_section(G, section)
    return {"parsed_doc": doc, "doc_hash": doc.sha256, "trace_graph": G}
