#!/usr/bin/env python3
"""Validate the consistency of the Douban 8+ catalogue data snapshots.

The repository keeps two views of the same aggregate data:

  data/topic-snapshots.json   canonical structured record
  data/catalogue-overview.csv flat projection, one row per metric

This script performs four groups of checks with the Python standard library
only (no third-party dependencies):

  1. Schema      - required fields, ISO dates, non-negative integer metrics.
  2. Projection  - the CSV must match the JSON exactly: same keys, same values,
                   same units and source URLs, no duplicates, no extra rows.
  3. Arithmetic  - every declared check in the JSON must hold:
                     sum_equals            sum(sum_of) == equals
                     sum_lte               sum(sum_of) <= lte
                     bounded               0 <= metrics[i] <= max
                     inclusion_exclusion   a + b - intersection == union
  4. Title data  - required fields for each title record, score inside the
                   8.0-10.0 range, positive counts where recorded.

Exit status: 0 if every check passes, 1 otherwise.

Usage:
    python3 scripts/validate_snapshots.py [--json] [--data-dir PATH]
"""
from __future__ import annotations

import argparse
import csv
import json
import sys
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DEFAULT_DATA_DIR = ROOT / "data"

CSV_COLUMNS = ["snapshot_date", "topic", "metric_id", "value", "unit", "source_url", "notes"]
SNAPSHOT_REQUIRED = ["id", "topic", "title", "snapshot_date", "source_url", "unit", "metrics", "checks", "notes"]
TITLE_REQUIRED = ["catalogue_id", "url", "english_title", "release_year", "region", "category_id",
                  "category", "douban_score", "checked_at"]
CHECK_KINDS = {"sum_equals", "sum_lte", "bounded", "inclusion_exclusion"}


class ValidationError(Exception):
    """Raised when a structural problem prevents further checks."""


def is_iso_date(value: object) -> bool:
    if not isinstance(value, str):
        return False
    try:
        date.fromisoformat(value)
    except ValueError:
        return False
    return True


def load_document(data_dir: Path) -> dict:
    path = data_dir / "topic-snapshots.json"
    if not path.is_file():
        raise ValidationError(f"missing file: {path}")
    try:
        doc = json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        raise ValidationError(f"invalid JSON in {path.name}: {exc}") from exc
    if not isinstance(doc, dict):
        raise ValidationError("top-level JSON value must be an object")
    return doc


def load_csv_rows(data_dir: Path) -> list[dict]:
    path = data_dir / "catalogue-overview.csv"
    if not path.is_file():
        raise ValidationError(f"missing file: {path}")
    with path.open("r", encoding="utf-8", newline="") as fh:
        reader = csv.DictReader(fh)
        if reader.fieldnames != CSV_COLUMNS:
            raise ValidationError(f"CSV header mismatch: {reader.fieldnames!r} != {CSV_COLUMNS!r}")
        return list(reader)


def check_schema(doc: dict, errors: list[str]) -> list[dict]:
    for key in ("schema_version", "dataset", "publisher", "rating", "generated_at", "snapshots", "title_records"):
        if key not in doc:
            errors.append(f"schema: top-level key missing: {key}")
    if not is_iso_date(doc.get("generated_at")):
        errors.append(f"schema: generated_at is not an ISO date: {doc.get('generated_at')!r}")

    snapshots = doc.get("snapshots")
    if not isinstance(snapshots, list) or not snapshots:
        errors.append("schema: snapshots must be a non-empty list")
        return []

    seen_ids: set[str] = set()
    seen_keys: set[tuple[str, str]] = set()
    for i, snap in enumerate(snapshots):
        where = f"snapshot[{i}]"
        if not isinstance(snap, dict):
            errors.append(f"schema: {where} is not an object")
            continue
        where = f"snapshot {snap.get('id', i)!r}"
        missing = [k for k in SNAPSHOT_REQUIRED if k not in snap]
        if missing:
            errors.append(f"schema: {where} missing fields: {missing}")
            continue
        if snap["id"] in seen_ids:
            errors.append(f"schema: duplicate snapshot id {snap['id']!r}")
        seen_ids.add(snap["id"])
        key = (snap["snapshot_date"], snap["topic"])
        if key in seen_keys:
            errors.append(f"schema: duplicate (snapshot_date, topic) {key}")
        seen_keys.add(key)
        if not is_iso_date(snap["snapshot_date"]):
            errors.append(f"schema: {where} snapshot_date is not an ISO date: {snap['snapshot_date']!r}")
        elif snap["snapshot_date"] > doc["generated_at"]:
            errors.append(f"schema: {where} snapshot_date {snap['snapshot_date']} is after generated_at {doc['generated_at']}")
        if not str(snap["source_url"]).startswith("https://"):
            errors.append(f"schema: {where} source_url must be https: {snap['source_url']!r}")
        metrics = snap["metrics"]
        if not isinstance(metrics, dict) or not metrics:
            errors.append(f"schema: {where} metrics must be a non-empty object")
            continue
        for name, value in metrics.items():
            if isinstance(value, bool) or not isinstance(value, int):
                errors.append(f"schema: {where} metric {name!r} is not an integer: {value!r}")
            elif value < 0:
                errors.append(f"schema: {where} metric {name!r} is negative: {value}")
        if not isinstance(snap["checks"], list):
            errors.append(f"schema: {where} checks must be a list")
        if not isinstance(snap["notes"], list):
            errors.append(f"schema: {where} notes must be a list")
    return snapshots


def check_projection(snapshots: list[dict], rows: list[dict], errors: list[str]) -> int:
    expected: dict[tuple[str, str, str], tuple[str, str, str]] = {}
    for snap in snapshots:
        for metric_id, value in snap.get("metrics", {}).items():
            key = (snap["snapshot_date"], snap["topic"], metric_id)
            expected[key] = (str(value), snap["unit"], snap["source_url"])

    actual: dict[tuple[str, str, str], tuple[str, str, str]] = {}
    for line_no, row in enumerate(rows, start=2):
        key = (row["snapshot_date"], row["topic"], row["metric_id"])
        if key in actual:
            errors.append(f"projection: CSV line {line_no} duplicates key {key}")
        actual[key] = (row["value"], row["unit"], row["source_url"])

    for key in sorted(expected.keys() - actual.keys()):
        errors.append(f"projection: CSV is missing {key}")
    for key in sorted(actual.keys() - expected.keys()):
        errors.append(f"projection: CSV has unexpected row {key}")
    for key in sorted(expected.keys() & actual.keys()):
        exp_val, exp_unit, exp_src = expected[key]
        act_val, act_unit, act_src = actual[key]
        if act_val != exp_val:
            errors.append(f"projection: value mismatch for {key}: csv={act_val!r} json={exp_val!r}")
        if act_unit != exp_unit:
            errors.append(f"projection: unit mismatch for {key}: csv={act_unit!r} json={exp_unit!r}")
        if act_src != exp_src:
            errors.append(f"projection: source_url mismatch for {key}: csv={act_src!r} json={exp_src!r}")
    return len(expected)


def check_arithmetic(snapshots: list[dict], errors: list[str]) -> int:
    total = 0
    for snap in snapshots:
        where = f"snapshot {snap['id']!r}"
        metrics = snap.get("metrics", {})
        for check in snap.get("checks", []):
            total += 1
            cid = check.get("id", "?")
            kind = check.get("kind")
            label = f"{where} check {cid!r}"
            if kind not in CHECK_KINDS:
                errors.append(f"{label}: unknown kind {kind!r}")
                continue

            def value_of(name: str) -> int | None:
                if name not in metrics:
                    errors.append(f"{label}: unknown metric {name!r}")
                    return None
                return metrics[name]

            if kind == "sum_equals":
                parts = [value_of(m) for m in check.get("sum_of", [])]
                target = value_of(check.get("equals", ""))
                if parts and target is not None and all(p is not None for p in parts):
                    if sum(parts) != target:  # type: ignore[arg-type]
                        errors.append(f"{label}: sum({check['sum_of']}) = {sum(parts)} != {check['equals']} = {target}")
            elif kind == "sum_lte":
                parts = [value_of(m) for m in check.get("sum_of", [])]
                limit = value_of(check.get("lte", ""))
                if parts and limit is not None and all(p is not None for p in parts):
                    if sum(parts) > limit:  # type: ignore[arg-type]
                        errors.append(f"{label}: sum({check['sum_of']}) = {sum(parts)} > {check['lte']} = {limit}")
            elif kind == "bounded":
                cap = value_of(check.get("max", ""))
                if cap is None:
                    continue
                for name in check.get("metrics", []):
                    val = value_of(name)
                    if val is not None and not (0 <= val <= cap):
                        errors.append(f"{label}: metric {name!r} = {val} is outside 0..{check['max']} ({cap})")
            elif kind == "inclusion_exclusion":
                a = value_of(check.get("a", ""))
                b = value_of(check.get("b", ""))
                inter = value_of(check.get("intersection", ""))
                union = value_of(check.get("union", ""))
                if None not in (a, b, inter, union):
                    if a + b - inter != union:  # type: ignore[operator]
                        errors.append(f"{label}: {a} + {b} - {inter} = {a + b - inter} != union {union}")  # type: ignore[operator]
    return total


def check_title_records(doc: dict, errors: list[str]) -> int:
    records = doc.get("title_records", [])
    if not isinstance(records, list):
        errors.append("title_records: must be a list")
        return 0
    threshold = float(doc.get("rating", {}).get("inclusion_threshold", 8.0))
    seen: set[str] = set()
    for i, rec in enumerate(records):
        where = f"title_record[{i}]"
        if not isinstance(rec, dict):
            errors.append(f"{where}: not an object")
            continue
        where = f"title_record {rec.get('catalogue_id', i)!r}"
        missing = [k for k in TITLE_REQUIRED if k not in rec]
        if missing:
            errors.append(f"{where}: missing fields {missing}")
            continue
        if rec["catalogue_id"] in seen:
            errors.append(f"{where}: duplicate catalogue_id")
        seen.add(rec["catalogue_id"])
        score = rec["douban_score"]
        if isinstance(score, bool) or not isinstance(score, (int, float)):
            errors.append(f"{where}: douban_score is not numeric: {score!r}")
        elif not (threshold <= float(score) <= 10.0):
            errors.append(f"{where}: douban_score {score} outside {threshold}-10.0")
        for field in ("episodes", "runtime_minutes"):
            if field in rec:
                val = rec[field]
                if isinstance(val, bool) or not isinstance(val, int) or val <= 0:
                    errors.append(f"{where}: {field} must be a positive integer, got {val!r}")
        if not is_iso_date(rec.get("checked_at")):
            errors.append(f"{where}: checked_at is not an ISO date: {rec.get('checked_at')!r}")
        if not str(rec["url"]).startswith("https://"):
            errors.append(f"{where}: url must be https")
    return len(records)


def validate(data_dir: Path) -> dict:
    errors: list[str] = []
    try:
        doc = load_document(data_dir)
        rows = load_csv_rows(data_dir)
    except ValidationError as exc:
        return {"ok": False, "errors": [str(exc)], "snapshots": [], "totals": {}}

    snapshots = check_schema(doc, errors)
    metric_count = check_projection(snapshots, rows, errors) if snapshots else 0
    check_count = check_arithmetic(snapshots, errors) if snapshots else 0
    title_count = check_title_records(doc, errors)

    per_snapshot = []
    for snap in snapshots:
        prefix_a = f"snapshot {snap['id']!r}"
        failed = [e for e in errors if e.startswith(prefix_a) or e.startswith("schema:") and snap["id"] in e]
        per_snapshot.append({
            "id": snap["id"],
            "snapshot_date": snap["snapshot_date"],
            "topic": snap["topic"],
            "metrics": len(snap["metrics"]),
            "checks": len(snap["checks"]),
            "status": "FAIL" if failed else "PASS",
        })
    global_errors = [e for e in errors if not any(e.startswith(f"snapshot {s['id']!r}") for s in snapshots)]
    if global_errors and per_snapshot:
        per_snapshot[0]["status"] = "FAIL"
    return {
        "ok": not errors,
        "errors": errors,
        "snapshots": per_snapshot,
        "totals": {
            "snapshots": len(snapshots),
            "metrics": metric_count,
            "arithmetic_checks": check_count,
            "title_records": title_count,
        },
    }


def print_report(result: dict) -> None:
    print("db8plus catalogue data validation")
    print("-" * 72)
    totals = result.get("totals", {})
    print(f"snapshots: {totals.get('snapshots', 0)}  metrics: {totals.get('metrics', 0)}  "
          f"checks: {totals.get('arithmetic_checks', 0)}  title_records: {totals.get('title_records', 0)}")
    print()
    header = f"{'snapshot_date':<14} {'topic':<28} {'metrics':>7} {'checks':>7}  status"
    print(header)
    for row in result.get("snapshots", []):
        print(f"{row['snapshot_date']:<14} {row['topic']:<28} {row['metrics']:>7} {row['checks']:>7}  {row['status']}")
    print("-" * 72)
    if result["ok"]:
        print(f"OK: all {totals['snapshots']} snapshots passed "
              f"({totals['metrics']} metrics, {totals['arithmetic_checks']} arithmetic checks, "
              f"{totals['title_records']} title records).")
    else:
        print(f"FAILED: {len(result['errors'])} error(s)")
        for err in result["errors"]:
            print(f"  - {err}")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Validate db8plus catalogue data snapshots.")
    parser.add_argument("--data-dir", type=Path, default=DEFAULT_DATA_DIR, help="directory holding the data files")
    parser.add_argument("--json", action="store_true", help="print a machine-readable summary")
    args = parser.parse_args(argv)

    result = validate(args.data_dir)
    if args.json:
        print(json.dumps(result, ensure_ascii=True, indent=2))
    else:
        print_report(result)
    return 0 if result["ok"] else 1


if __name__ == "__main__":
    sys.exit(main())
