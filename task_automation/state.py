from __future__ import annotations

from datetime import datetime
from typing import Any, Literal, Optional

from pydantic import BaseModel
from typing_extensions import TypedDict

from task_automation.config import Config


class Section(BaseModel):
    number: str
    heading: str
    body: str


class ParsedDocument(BaseModel):
    module_name: str
    sections: list[Section]
    sha256: str


class TestPlanItem(BaseModel):
    id: str
    description: str
    source_sections: list[str]


class GeneratedTest(BaseModel):
    tp_id: str
    function_name: str
    code: str


class DeltaItem(BaseModel):
    delta_id: str
    type: Literal["Added", "Removed", "Modified"]
    tp_id: str
    description: str


class ExecutionResult(BaseModel):
    test_name: str
    tp_id: str
    passed: bool
    failure_message: Optional[str] = None
    timestamp: datetime


class GraphState(TypedDict, total=False):
    pdf_path: str
    config: Config
    parsed_doc: Optional[ParsedDocument]
    doc_hash: str
    version_id: Optional[int]
    is_new_version: bool
    has_prior_version: bool  # True when a prior version row exists → routes to compute_delta
    test_plan: list[TestPlanItem]
    module_code: str
    generated_tests: list[GeneratedTest]
    delta_items: list[DeltaItem]
    results: list[ExecutionResult]
    trace_graph: Any  # networkx.DiGraph
