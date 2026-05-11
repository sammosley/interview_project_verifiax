from __future__ import annotations

import json
from typing import Optional

import typer

app = typer.Typer(add_completion=False)


def _load_config(config_path: str):
    from task_automation.config import Config
    return Config.from_yaml(config_path)


@app.command()
def run(
    pdf_path: str = typer.Argument(..., help="Path to the problem description PDF"),
    config_path: str = typer.Option("config.yaml", "--config", help="Path to config.yaml"),
):
    """Execute the full generation pipeline on a PDF."""
    from task_automation import graph as g
    config = _load_config(config_path)
    typer.echo(f"Running pipeline on: {pdf_path}")
    final_state = g.run(pdf_path, config)
    version_id = final_state.get("version_id")
    results = final_state.get("results", [])
    passed = sum(1 for r in results if r.passed)
    typer.echo(f"Done. Version ID: {version_id}")
    typer.echo(f"Tests: {len(results)} run, {passed} passed, {len(results)-passed} failed")


@app.command()
def report(
    version_id: int = typer.Argument(..., help="Version ID to report on"),
    config_path: str = typer.Option("config.yaml", "--config"),
):
    """Print test plan, code path, and result summary for a version."""
    from task_automation import database
    config = _load_config(config_path)
    _, SessionLocal = database.init_db(config)
    with SessionLocal() as session:
        plan = database.get_test_plan(session, version_id)
        code_row = (
            session.query(database.GeneratedCodeRow)
            .filter_by(version_id=version_id)
            .first()
        )
        results = (
            session.query(database.ExecutionResultRow)
            .filter_by(version_id=version_id)
            .all()
        )

    typer.echo(f"\n=== Version {version_id} ===")
    typer.echo(f"\nTest Plan ({len(plan)} items):")
    for item in plan:
        typer.echo(f"  {item.id}: {item.description}")

    typer.echo(f"\nGenerated Code: {code_row.file_path if code_row else 'N/A'}")

    passed = sum(1 for r in results if r.passed)
    typer.echo(f"\nResults: {len(results)} tests, {passed} passed, {len(results)-passed} failed")
    for r in results:
        status = "PASS" if r.passed else "FAIL"
        typer.echo(f"  [{status}] {r.test_name} ({r.tp_id})")


@app.command()
def diff(
    version_id_1: int = typer.Argument(...),
    version_id_2: int = typer.Argument(...),
    config_path: str = typer.Option("config.yaml", "--config"),
):
    """Print delta items between two versions."""
    from task_automation import database
    config = _load_config(config_path)
    _, SessionLocal = database.init_db(config)
    with SessionLocal() as session:
        deltas = (
            session.query(database.DeltaItemRow)
            .filter_by(version_id=version_id_2)
            .all()
        )

    typer.echo(f"\n=== Delta: v{version_id_1} → v{version_id_2} ({len(deltas)} changes) ===")
    for d in deltas:
        typer.echo(f"  [{d.type}] {d.tp_id} ({d.delta_id}): {d.description}")


@app.command()
def trace(
    node_id: str = typer.Argument(..., help="Node ID to trace (e.g. section:1.3)"),
    version_id: int = typer.Option(..., "--version", "-v", help="Version ID"),
    config_path: str = typer.Option("config.yaml", "--config"),
):
    """Print all descendants of a node in the traceability graph."""
    from task_automation import database, traceability
    config = _load_config(config_path)
    _, SessionLocal = database.init_db(config)
    with SessionLocal() as session:
        snap = database.load_trace_snapshot(session, version_id)

    if snap is None:
        typer.echo("No trace snapshot found for this version.")
        raise typer.Exit(1)

    G = traceability.deserialize(json.loads(snap))
    descendants = traceability.impact(G, node_id)
    typer.echo(f"\nDescendants of '{node_id}' ({len(descendants)}):")
    for d in sorted(descendants):
        typer.echo(f"  {d}")


if __name__ == "__main__":
    app()
