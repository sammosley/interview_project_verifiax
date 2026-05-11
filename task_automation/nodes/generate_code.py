from __future__ import annotations

import os
import re

from task_automation import database
from task_automation.llm_client import LLMClient
from task_automation.state import GraphState

_SYSTEM = (
    "You are a senior Python engineer. Implement the module described below as a complete, "
    "importable Python file with no placeholders, no TODO comments, and no stub functions. "
    "The code must be production-quality and fully functional. "
    "Output ONLY the raw Python source code — no markdown fences, no explanation."
)


def generate_code(state: GraphState) -> dict:
    config = state["config"]
    doc = state["parsed_doc"]

    doc_text = "\n\n".join(
        f"Section {s.number} — {s.heading}\n{s.body}" for s in doc.sections
    )

    engine, SessionLocal = database.init_db(config)
    with SessionLocal() as session:
        client = LLMClient(config, db_session=session)
        raw = client.complete(_SYSTEM, doc_text)

    code = _strip_fences(raw)

    # write to disk alongside the pdf
    pdf_dir = os.path.dirname(os.path.abspath(state["pdf_path"]))
    file_path = os.path.join(pdf_dir, f"{doc.module_name}.py")
    with open(file_path, "w") as f:
        f.write(code)

    engine2, SessionLocal2 = database.init_db(config)
    with SessionLocal2() as session2:
        database.save_code(session2, state["version_id"], code, file_path)

    return {"module_code": code}


def _strip_fences(raw: str) -> str:
    return re.sub(r"```[a-z]*\n?", "", raw).strip().rstrip("`").strip()
