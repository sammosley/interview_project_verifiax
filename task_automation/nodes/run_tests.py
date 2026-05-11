from __future__ import annotations

import json
import os
import subprocess
import sys
import tempfile
from datetime import datetime, timezone

from task_automation import database, traceability
from task_automation.state import ExecutionResult, GraphState


def run_tests(state: GraphState) -> dict:
    config = state["config"]
    G = state.get("trace_graph") or traceability.new_graph()
    tests = state.get("generated_tests", [])
    module_code = state.get("module_code", "")
    doc = state["parsed_doc"]

    with tempfile.TemporaryDirectory() as tmpdir:
        # write module
        module_file = os.path.join(tmpdir, f"{doc.module_name}.py")
        with open(module_file, "w") as f:
            f.write(module_code)

        # write test file
        test_file = os.path.join(tmpdir, "test_generated.py")
        lines = [f"import sys, os\nsys.path.insert(0, '{tmpdir}')\nimport {doc.module_name}\n\n"]
        for t in tests:
            lines.append(t.code)
            lines.append("\n\n")
        with open(test_file, "w") as f:
            f.write("".join(lines))

        report_file = os.path.join(tmpdir, "report.json")
        result = subprocess.run(
            [
                sys.executable, "-m", "pytest",
                test_file,
                "--json-report",
                f"--json-report-file={report_file}",
                "--tb=short",
                "-q",
            ],
            capture_output=True,
            text=True,
            cwd=tmpdir,
        )

        results = _parse_report(report_file, tests)

    # link results to trace graph
    for res in results:
        test_node = f"test:{res.test_name}"
        traceability.add_result(G, res, test_node)

    engine, SessionLocal = database.init_db(config)
    with SessionLocal() as session:
        database.save_results(session, state["version_id"], results)
        database.save_trace_snapshot(
            session, state["version_id"],
            json.dumps(traceability.serialize(G))
        )

    return {"results": results, "trace_graph": G}


def _parse_report(report_file: str, tests) -> list[ExecutionResult]:
    tp_map = {t.function_name: t.tp_id for t in tests}

    if not os.path.exists(report_file):
        return []

    with open(report_file) as f:
        report = json.load(f)

    results = []
    for test in report.get("tests", []):
        name = test.get("nodeid", "").split("::")[-1]
        passed = test.get("outcome") == "passed"
        failure_message = None
        if not passed:
            failure_message = test.get("call", {}).get("longrepr", "")
        results.append(
            ExecutionResult(
                test_name=name,
                tp_id=tp_map.get(name, "unknown"),
                passed=passed,
                failure_message=failure_message,
                timestamp=datetime.now(timezone.utc),
            )
        )
    return results
