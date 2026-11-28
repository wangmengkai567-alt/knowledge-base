"""汇总浏览器问答计时，原始答案和运行编号不会写入基准报告。"""

from __future__ import annotations

import argparse
import json
import math
from collections import Counter
from pathlib import Path

FIXTURES = Path(__file__).with_name("latency_cases.json")
CACHE_STATES = ("cold", "warm")


def distribution(values: list[float]) -> dict:
    values = sorted(values)
    return {
        "samples": len(values),
        "p50_ms": round(values[math.ceil(len(values) * 0.50) - 1], 2),
        "p95_ms": round(values[math.ceil(len(values) * 0.95) - 1], 2),
    }


def summarize(rows: list[dict]) -> dict:
    counts = Counter(row["status"] for row in rows)
    stage_names = sorted({stage for row in rows for stage in (row["stages"] or {})})
    server_values = [row["server_ms"] for row in rows if row["server_ms"] is not None]
    return {
        "browser": distribution([row["duration_ms"] for row in rows]),
        "server": distribution(server_values) if server_values else None,
        "status_counts": dict(counts),
        "timeout_rate": round(counts["timeout"] / len(rows), 4),
        "expected_results": sum(row["expected_result"] for row in rows),
        "stages": {
            stage: distribution([row["stages"][stage]["elapsed_ms"] for row in rows if stage in (row["stages"] or {})])
            for stage in stage_names
        },
    }


def report(samples: list[dict], cases: dict) -> dict:
    rows = []
    for sample in samples:
        case = cases[sample["case_id"]]
        if sample["cache"] not in CACHE_STATES or sample["knowledge_base_count"] != len(case["knowledge_bases"]):
            raise ValueError(f"Invalid cache cohort or knowledge-base scope for {sample['case_id']}")
        row = {key: sample[key] for key in (
            "case_id", "cache", "duration_ms", "status", "knowledge_base_count", "server_ms", "stages",
        )}
        row["expected_result"] = (
            sample["status"] == case["expected_status"] and sample["expected_terms_present"]
        )
        rows.append(row)
    actual = {(row["case_id"], row["cache"]) for row in rows}
    expected = {(case_id, state) for case_id in cases for state in CACHE_STATES}
    if actual != expected:
        raise ValueError(f"Missing benchmark cohorts: {sorted(expected - actual)}")
    return {
        "overall": summarize(rows),
        "by_cache": {state: summarize([row for row in rows if row["cache"] == state]) for state in CACHE_STATES},
        "by_case": {case_id: summarize([row for row in rows if row["case_id"] == case_id]) for case_id in cases},
        "samples": rows,
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("samples", type=Path, help="包含 case_id、cache、duration_ms 和浏览器计时 detail 的 JSON 数组")
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    cases = {item["id"]: item for item in json.loads(FIXTURES.read_text(encoding="utf-8"))["cases"]}
    summary = report(json.loads(args.samples.read_text(encoding="utf-8")), cases)
    with args.out.open("x", encoding="utf-8", newline="\n") as handle:
        json.dump(summary, handle, ensure_ascii=False, indent=2)
        handle.write("\n")


if __name__ == "__main__":
    main()
