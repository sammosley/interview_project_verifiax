# interview_project_verifaix

**Designed and built by Samantha Mosley**

An automated software generation and testing pipeline that takes a PDF problem description, uses an LLM to generate a test plan, working module implementation, and a full pytest test suite — then executes the tests and stores all artifacts with end-to-end traceability.

---

## What It Does

Given a PDF describing a software module, the pipeline:

1. **Parses** the PDF into structured sections
2. **Generates a test plan** — one item per testable behavior, linked back to source sections
3. **Generates the module code** — a complete, importable Python implementation
4. **Generates pytest tests** — one function per test plan item
5. **Runs the tests** and records pass/fail results
6. **Detects changes** on re-runs — when an updated PDF is provided, only affected test plan items are regenerated (not the full suite)
7. **Maintains a traceability graph** linking every spec section → test plan item → generated test → execution result

All artifacts are persisted in SQLite. Every LLM prompt and response is logged.

---

## Architecture

Built on **Approach 3: LangGraph + NetworkX**, chosen for:
- **LangGraph `StateGraph`** — crash-resumable pipeline with built-in checkpointing; each stage is a node with typed inputs/outputs
- **NetworkX `DiGraph`** — queryable traceability graph; `impact("section:1.3")` returns every downstream artifact in one call
- **SQLAlchemy** — 8-table schema storing versions, test plans, code, tests, results, deltas, prompts, and trace snapshots

```
PDF
 │
 ▼
parse_pdf → check_version ──[first run]──→ generate_plan → generate_code → generate_tests → run_tests
                  │                                                               ▲
                  └──────[prior exists]──→ compute_delta ────────────────────────┘
```

The routing condition is whether a **prior version exists** in the database (not just whether the hash changed). This ensures that re-running an updated PDF always goes through delta analysis rather than full regeneration.

### Module Structure

```
task_automation/
├── config.py           # pydantic-settings Config; supports Anthropic, OpenAI, Ollama, none
├── state.py            # LangGraph GraphState TypedDict + all Pydantic data models
├── pdf_extractor.py    # pdfplumber + regex section splitter + sha256 hashing
├── llm_client.py       # Unified LLM wrapper with prompt logging
├── database.py         # SQLAlchemy ORM + repository functions
├── traceability.py     # NetworkX DiGraph helpers (add, impact, serialize, deserialize)
├── graph.py            # Assembles and compiles the LangGraph StateGraph
├── cli.py              # Typer CLI: run, report, diff, trace
└── nodes/
    ├── parse_pdf.py
    ├── check_version.py
    ├── generate_plan.py
    ├── generate_code.py
    ├── generate_tests.py
    ├── compute_delta.py
    └── run_tests.py

tests/
├── conftest.py             # Shared PDF path resolution; skips gracefully if PDF absent
├── test_pdf_extractor.py
├── test_llm_client.py
├── test_traceability.py
├── test_database.py
├── test_nodes.py           # All 7 nodes tested with mocked LLM
└── test_graph.py           # Full pipeline integration test
```

---

## Setup

**Requirements:** Python 3.11+

```bash
pip install langgraph langchain-anthropic langchain-openai langchain-ollama \
            networkx sqlalchemy pdfplumber pydantic pydantic-settings \
            typer pytest pytest-json-report pyyaml
```

---

## Configuration

Edit `config.yaml` to choose your LLM provider.

### Option A — Local / Free (Ollama, no API key needed)

```bash
# 1. Install Ollama: https://ollama.com
# 2. Pull a model
ollama pull llama3.2
# 3. Start the server
ollama serve
```

```yaml
# config.yaml
llm_provider: "ollama"
model_name: "llama3.2"
ollama_base_url: "http://localhost:11434"
```

### Option B — Anthropic

```bash
export ANTHROPIC_API_KEY="sk-ant-..."
```

```yaml
llm_provider: "anthropic"
model_name: "claude-sonnet-4-6"
```

### Option C — OpenAI

```bash
export OPENAI_API_KEY="sk-..."
```

```yaml
llm_provider: "openai"
model_name: "gpt-4o"
```

---

## Usage

### Run the full pipeline

```bash
python -m task_automation.cli run path/to/spec.pdf --config config.yaml
```

### View a version report

```bash
python -m task_automation.cli report <version_id>
```

Prints the test plan, generated code file path, and pass/fail summary.

### Compare two versions

```bash
python -m task_automation.cli diff <v1_id> <v2_id>
```

Shows Added / Removed / Modified test plan items between two runs.

### Trace a spec section

```bash
python -m task_automation.cli trace section:1.3 --version <version_id>
```

Prints every downstream artifact that traces back to that section.

---

## Running the Tests

```bash
pytest tests/ -q
```

26 tests covering PDF extraction, LLM client dispatch, traceability graph operations, all 7 pipeline nodes (with mocked LLM), database round-trips, and a full integration test. Tests that require the input PDF skip automatically in environments where it isn't present.

---

## Key Design Decisions

**Routing on `has_prior_version`, not `is_new_version`**
The pipeline uses two independent flags from `check_version`: `is_new_version` (was a new DB row created?) and `has_prior_version` (does any prior row exist?). Routing is based on the latter — so an updated PDF with a changed hash correctly triggers the delta path rather than full regeneration.

**Delta path loads `module_code` from the database**
The delta path (`compute_delta → generate_tests → run_tests`) skips `generate_code`. `compute_delta` loads the prior version's generated code from the database so `generate_tests` always has it available.

**NetworkX graph carried in LangGraph state**
The `trace_graph` (a `networkx.DiGraph`) is a field in `GraphState`. Each node adds artifact nodes and edges, then passes the graph forward. After `run_tests`, the final graph is serialized to JSON and persisted in `trace_snapshots`, keyed by `version_id`.

**Prompt logging via injected session**
`LLMClient` accepts an optional `db_session`. Every call logs the system prompt, user prompt, raw response, model name, and latency to the `prompts` table. Tests pass `db_session=None` to skip logging without any special mocking.

---

## License

MIT
