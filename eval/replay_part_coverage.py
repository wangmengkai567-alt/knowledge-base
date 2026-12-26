"""Replay the public part-coverage cases against an isolated Compose deployment."""

from __future__ import annotations

import argparse
import json
import os
import subprocess
from datetime import datetime, timedelta
from pathlib import Path

import httpx

from evidence_metrics import audit_evidence
from run_eval import write_results

BASES = "/api/v1/knowledge/bases"
FIXTURE = Path(__file__).with_name("part_coverage_cases.json")


def catalog_ids(catalog: list[dict], wanted: list[str], *, require_all: bool = True) -> dict[str, int]:
    """Resolve only the fixture libraries in the authenticated account's catalog."""
    ids = {}
    for name in wanted:
        matches = [kb["id"] for kb in catalog if kb["name"] == name]
        if len(matches) > 1:
            raise ValueError(f"duplicate knowledge base name: {name}")
        if len(matches) == 1:
            ids[name] = matches[0]
        elif require_all:
            raise ValueError(f"missing knowledge base: {name}")
    return ids


def resolve_case(case: dict, ids: dict[str, int]) -> dict:
    primary = case["primary_knowledge_base"]
    scope = case["knowledge_bases"]
    if primary not in scope or len(scope) != len(set(scope)):
        raise ValueError(f"{case['id']}: the primary library must be in a unique search scope")
    missing = set(scope) - ids.keys()
    if missing:
        raise ValueError(f"{case['id']}: missing knowledge bases: {sorted(missing)}")
    return {
        "primary_knowledge_base": {"name": primary, "id": ids[primary]},
        "knowledge_bases": [{"name": name, "id": ids[name]} for name in scope],
    }


def request(client: httpx.Client, method: str, path: str, **kwargs) -> dict:
    response = client.request(method, path, **kwargs)
    if response.is_error:
        raise RuntimeError(f"{method} {path} returned HTTP {response.status_code}")
    return response.json()


def check_corpus(client: httpx.Client, fixtures: list[dict], *, prepare: bool) -> dict[str, int]:
    wanted = [kb["name"] for kb in fixtures]
    current = request(client, "GET", BASES)["knowledge_bases"]
    ids = catalog_ids(current, wanted, require_all=not prepare)
    for kb in fixtures:
        name = kb["name"]
        if name not in ids:
            ids[name] = request(client, "POST", BASES, json={"name": name})["id"]
        path = f"{BASES}/{ids[name]}/documents"
        documents = request(client, "GET", path)["documents"]
        expected = {doc["filename"]: doc["content"] for doc in kb["documents"]}
        actual = {doc["filename"]: doc for doc in documents}
        if len(actual) != len(documents) or actual.keys() - expected.keys():
            raise ValueError(f"{name}: corpus contains duplicate or unexpected documents")
        for filename, content in expected.items():
            doc = actual.get(filename)
            if doc is None and prepare:
                doc = request(client, "POST", path, files={"file": (filename, content.encode(), "text/markdown")})
            if doc is None or doc["ingestion_status"] != "ready" or doc["parsed_content"] != content:
                raise ValueError(f"{name}/{filename}: fixture missing, changed or not ready")
    return ids


def coverage(parts: list[dict], sources: list[dict], ids: dict[str, int]) -> list[dict]:
    rows = []
    for index, part in enumerate(parts, 1):
        proof = part["evidence"]
        matched = [] if proof is None else [
            source["citation_id"] for source in sources
            if source["knowledge_base_id"] == ids[proof["knowledge_base"]]
            and source["document_filename"] == proof["filename"] and proof["quote"] in source["content"]
        ]
        rows.append({"part": index, "label": part["label"], "answerable": proof is not None,
                     "covered": bool(matched), "citation_ids": matched})
    return rows


def check_citations(client: httpx.Client, snapshot: dict) -> dict:
    result = snapshot["result"]
    audit = audit_evidence(snapshot)
    evidence_ids = {value for claim in snapshot["answer_claims"] for value in claim["evidence_ids"]}
    cited_ids = {entry["citation_id"] for entry in result["evidence_catalog"] if entry["evidence_id"] in evidence_ids}
    checked = []
    for source in result["sources"]:
        if source["citation_id"] not in cited_ids:
            continue
        path = f"{BASES}/{source['knowledge_base_id']}/documents/{source['document_id']}"
        doc = request(client, "GET", path)
        chunks = {chunk["id"]: chunk for chunk in request(client, "GET", f"{path}/chunks")["chunks"]}
        document_version = doc["updated_at"] or doc["created_at"]
        valid = (
            doc["ingestion_status"] == "ready" and doc["filename"] == source["document_filename"]
            and datetime.fromisoformat(document_version) == datetime.fromisoformat(source["document_updated_at"])
            and source["content"] == "\n".join(part["content"] for part in source["segments"])
            and all(
                part["chunk_id"] in chunks and part["position"] == chunks[part["chunk_id"]]["position"]
                and 0 <= part["start"] < part["end"] <= len(chunks[part["chunk_id"]]["content"])
                and chunks[part["chunk_id"]]["content"][part["start"]:part["end"]] == part["content"]
                for part in source["segments"]
            )
        )
        checked.append({"citation_id": source["citation_id"], "verified": valid})
    return {
        "evidence_binding_valid": audit["evidence_binding_valid"],
        "checked": checked,
        "cited_text_matches_original": all(item["verified"] for item in checked) if checked else None,
    }


def embedding_receipts(docker: str, container: str, snapshot: dict, first_finished_ms: int) -> dict:
    """Count successful upstream requests after the cache and verify against provider spans."""
    started = datetime.fromisoformat(snapshot["started_at"])
    proc = subprocess.run(
        [docker, "logs", "--since", started.isoformat(), container],
        check=True, capture_output=True, encoding="utf-8",
    )
    rows = []
    for line in proc.stdout.splitlines():
        if line.startswith("{"):
            row = json.loads(line)
            # The service's UnicodeEncoder serializes these ASCII fields as byte-string representations.
            if row["event"].removeprefix("b'").removesuffix("'") == "embedding_api_success":
                row["timestamp"] = datetime.fromisoformat(row["timestamp"].removeprefix("b'").removesuffix("'"))
                rows.append(row)
    provider_calls = snapshot["latency"].get("embedding_provider", {}).get("calls", 0)
    if len(rows) != provider_calls:
        raise ValueError(f"expected {provider_calls} Embedding receipts from the isolated backend, got {len(rows)}")
    first_finished = started + timedelta(milliseconds=first_finished_ms + 1)
    tokens = [row.get("provider_total_tokens") for row in rows]
    return {
        "inputs_by_request": [row["batch_size"] for row in rows],
        "total_inputs": sum(row["batch_size"] for row in rows),
        "first_search_inputs": sum(row["batch_size"] for row in rows if row["timestamp"] <= first_finished),
        "provider_total_tokens": sum(tokens) if all(type(token) is int for token in tokens) else None,
    }


def replay(client: httpx.Client, case: dict, ids: dict[str, int], scope: dict, args) -> dict:
    path = f"{BASES}/{scope['primary_knowledge_base']['id']}/rag/query"
    body = {
        "query": case["query"], "top_k": case["top_k"], "rerank": case["rerank"],
        "knowledge_base_ids": [kb["id"] for kb in scope["knowledge_bases"]],
        "allow_web": False, "temperature": 0,
    }
    result = request(client, "POST", path, json=body)
    paths = list(args.run_dir.glob(f"user-*/run-{result['run_id']}.json"))
    if len(paths) != 1:
        raise ValueError(f"{case['id']}: expected exactly one saved v6 snapshot")
    snapshot = json.loads(paths[0].read_text(encoding="utf-8"))
    if snapshot["result"] != result or snapshot["query"] != body["query"]:
        raise ValueError(f"{case['id']}: snapshot differs from the result")
    program = [event for event in result["events"]
               if event["data"].get("origin") == "program" and event["data"].get("tool") == "knowledge_base_search"]
    started = next(event for event in program if event["kind"] == "tool_started")
    finished = next(event for event in program if event["kind"] == "tool_finished"
                    and event["data"]["call_id"] == started["data"]["call_id"])
    first = next(tool for tool in snapshot["tool_results"] if tool["call_id"] == started["data"]["call_id"])
    return {
        "id": case["id"], **scope, "request": body,
        "run_id": result["run_id"], "status": result["status"], "error_code": result["error_code"],
        "first_search_ms": finished["elapsed_ms"] - started["elapsed_ms"],
        "elapsed_ms": result["events"][-1]["elapsed_ms"],
        "model_calls": result["usage"]["model_calls"],
        "exploration_stop_reason": result["exploration_stop_reason"],
        "reviews": [event["data"] for event in result["events"] if event["kind"] == "knowledge_reviewed"],
        "followup_searches": sum(
            event["kind"] == "tool_started" and event["data"].get("origin") == "model"
            and event["data"].get("tool") == "knowledge_base_search" for event in result["events"]
        ),
        "first_search_document_ids": finished["data"].get("retrieval_document_ids", []),
        "first_search_coverage": coverage(case["parts"], first["sources"], ids),
        "final_coverage": coverage(case["parts"], result["sources"], ids),
        "citations": check_citations(client, snapshot),
        "embedding": embedding_receipts(args.docker, args.backend_container, snapshot, finished["elapsed_ms"]),
        "chat_total_tokens": result["usage"]["actual_total_tokens"],
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--seed", action="store_true", help="create and verify the public corpus; do not run questions")
    parser.add_argument("--run-dir", type=Path, help="mounted answer-runs directory of the isolated backend")
    parser.add_argument("--backend-container", help="isolated backend container with JSON DEBUG logging")
    parser.add_argument("--docker", default="docker")
    parser.add_argument("--revision", help="label for the running service revision")
    parser.add_argument("--out", type=Path, help="new JSON output path")
    args = parser.parse_args()
    if not args.seed and (not all((args.run_dir, args.backend_container, args.revision, args.out)) or args.out.exists()):
        parser.error("replay requires --run-dir, --backend-container, --revision and a new --out")
    base = os.environ.get("EVAL_BASE_URL", "http://127.0.0.1:8085")
    username, password = os.environ.get("EVAL_USERNAME"), os.environ.get("EVAL_PASSWORD")
    if not username or not password:
        parser.error("set EVAL_USERNAME and EVAL_PASSWORD for the isolated evaluation account")
    dataset = json.loads(FIXTURE.read_text(encoding="utf-8"))
    with httpx.Client(base_url=base, timeout=180, trust_env=False) as client:
        login = request(client, "POST", "/api/v1/users/login", json={"username": username, "password": password})
        client.headers["Authorization"] = f"Bearer {login['access_token']}"
        ids = check_corpus(client, dataset["knowledge_bases"], prepare=args.seed)
        cases = [(case, resolve_case(case, ids)) for case in dataset["cases"]]
        if args.seed:
            print(f"Verified {len(ids)} fixture libraries")
            return
        settings = request(client, "GET", "/api/v1/model-settings")
        models = {kind: {key: value for key, value in settings[kind].items() if key != "base_url"}
                  for kind in ("chat", "embedding")}
        payload = {"revision": args.revision, "base_url": base, "models": models, "rows": []}
        for case, scope in cases:
            row = replay(client, case, ids, scope, args)
            payload["rows"].append(row)
            write_results(args.out, payload)
            print(f"{row['id']}: {row['status']}, initial search {row['first_search_ms']} ms", flush=True)
            if row["status"] not in ("completed", "insufficient"):
                raise SystemExit(f"replay stopped after {row['id']}: {row['error_code']}")


if __name__ == "__main__":
    main()
