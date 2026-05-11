from __future__ import annotations

import json
import os
import re

from task_automation import database, traceability
from task_automation.llm_client import LLMClient
from task_automation.state import GeneratedTest, GraphState

_SYSTEM = (
    "You are a senior Python QA engineer. Given a test plan and the module code, write one "
    "pytest test function per test plan item. Each function must reference the TP ID in its "
    "docstring. Import only from the module provided. "
    "Return a JSON array where each element has keys: "
    '"tp_id" (string), "function_name" (string), "code" (string, the full function def). '
    "Output ONLY the raw JSON array, no markdown fences."
)


def generate_tests(state: GraphState) -> dict:
    config = state["config"]
    G = state.get("trace_graph") or traceability.new_graph()
    test_plan = state.get("test_plan", [])
    module_code = state.get("module_code", "")

    plan_text = json.dumps([t.model_dump() for t in test_plan], indent=2)
    user_prompt = f"Module code:\n```python\n{module_code}\n```\n\nTest plan:\n{plan_text}"

    engine, SessionLocal = database.init_db(config)
    with SessionLocal() as session:
        client = LLMClient(config, db_session=session)
        raw = client.complete(_SYSTEM, user_prompt)

    tests = _parse_tests(raw)

    for t in tests:
        traceability.add_generated_test(G, t, t.tp_id)

    # write test file
    pdf_dir = os.path.dirname(os.path.abspath(state["pdf_path"]))
    out_dir = os.path.join(pdf_dir, "generated_tests")
    os.makedirs(out_dir, exist_ok=True)
    test_file = os.path.join(out_dir, "test_generated.py")
    _write_test_file(test_file, tests, state["parsed_doc"].module_name)

    engine2, SessionLocal2 = database.init_db(config)
    with SessionLocal2() as session2:
        database.save_tests(session2, state["version_id"], tests)

    return {"generated_tests": tests, "trace_graph": G}


def _parse_tests(raw: str) -> list[GeneratedTest]:
    text = re.sub(r"```[a-z]*\n?", "", raw).strip().rstrip("`").strip()
    data = json.loads(text)
    return [GeneratedTest.model_validate(d) for d in data]


def _write_test_file(path: str, tests: list[GeneratedTest], module_name: str) -> None:
    lines = [f"import {module_name}\n\n"]
    for t in tests:
        lines.append(t.code)
        lines.append("\n\n")
    with open(path, "w") as f:
        f.write("".join(lines))
