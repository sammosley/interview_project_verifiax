from __future__ import annotations

import hashlib
import re

import pdfplumber

from task_automation.state import ParsedDocument, Section


_HEADING_RE = re.compile(r"^(\d+(?:\.\d+)*)\s+(.+)$")


def extract(pdf_path: str) -> ParsedDocument:
    with pdfplumber.open(pdf_path) as pdf:
        full_text = "\n".join(
            page.extract_text() or "" for page in pdf.pages
        )

    sha = hashlib.sha256(full_text.encode()).hexdigest()
    sections = _split_sections(full_text)
    module_name = _infer_module_name(full_text, sections)
    return ParsedDocument(module_name=module_name, sections=sections, sha256=sha)


def _split_sections(text: str) -> list[Section]:
    lines = text.splitlines()
    sections: list[Section] = []
    current_number: str | None = None
    current_heading: str | None = None
    current_body_lines: list[str] = []

    for line in lines:
        m = _HEADING_RE.match(line.strip())
        if m:
            if current_number is not None:
                sections.append(
                    Section(
                        number=current_number,
                        heading=current_heading or "",
                        body="\n".join(current_body_lines).strip(),
                    )
                )
            current_number = m.group(1)
            current_heading = m.group(2).strip()
            current_body_lines = []
        else:
            if current_number is not None:
                current_body_lines.append(line)

    if current_number is not None:
        sections.append(
            Section(
                number=current_number,
                heading=current_heading or "",
                body="\n".join(current_body_lines).strip(),
            )
        )

    return sections


def _infer_module_name(text: str, sections: list[Section]) -> str:
    first_line = text.strip().splitlines()[0] if text.strip() else ""
    name = re.sub(r"[^a-zA-Z0-9 _]", "", first_line).strip()
    if name:
        return name.lower().replace(" ", "_")
    if sections:
        return sections[0].heading.lower().replace(" ", "_")
    return "module"
