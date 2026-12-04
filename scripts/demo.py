"""Run the committed synthetic example through the local API and verify replay."""

from __future__ import annotations

import json
import os
from pathlib import Path
import time
from urllib.request import Request, urlopen


API_BASE = os.environ.get("BH_VALIDATOR_API_BASE", "http://127.0.0.1:8000").rstrip("/")
DEMO_FILE = Path(__file__).resolve().parents[1] / "data/sample/validation_request.json"
IDEMPOTENCY_KEY = "portfolio-demo-synthetic-v1"


def request_json(
    path: str,
    *,
    method: str = "GET",
    payload: dict | None = None,
    headers: dict[str, str] | None = None,
) -> tuple[dict, int, object]:
    body = None if payload is None else json.dumps(payload).encode("utf-8")
    request_headers = dict(headers or {})
    if body is not None:
        request_headers["Content-Type"] = "application/json"
    request = Request(
        f"{API_BASE}{path}",
        data=body,
        headers=request_headers,
        method=method,
    )
    with urlopen(request, timeout=5) as response:
        return json.load(response), response.status, response.headers


def wait_for_api() -> dict:
    last_error: OSError | None = None
    for _ in range(30):
        try:
            health, _, _ = request_json("/health")
            if health.get("status") == "ok":
                return health
        except OSError as error:
            last_error = error
        time.sleep(1)
    detail = f" Last connection error: {last_error}" if last_error else ""
    raise RuntimeError(
        f"Could not reach the local API at {API_BASE}.{detail} "
        "Start the service and run the demo again."
    )


def main() -> None:
    health = wait_for_api()
    payload = json.loads(DEMO_FILE.read_text(encoding="utf-8"))
    first, first_status, _ = request_json(
        "/api/v1/runs",
        method="POST",
        payload=payload,
        headers={"Idempotency-Key": IDEMPOTENCY_KEY},
    )
    replay, replay_status, replay_headers = request_json(
        "/api/v1/runs",
        method="POST",
        payload=payload,
        headers={"Idempotency-Key": IDEMPOTENCY_KEY},
    )

    if replay_status != 200 or replay_headers.get("Idempotency-Replayed") != "true":
        raise RuntimeError("The second request did not replay the saved demo run.")
    if first["run_id"] != replay["run_id"]:
        raise RuntimeError("The retry unexpectedly created a different run.")

    run_id = first["run_id"]
    results, _, _ = request_json(f"/api/v1/runs/{run_id}/results")
    exceptions, _, _ = request_json(f"/api/v1/runs/{run_id}/exceptions")
    if results["total"] != first["result_count"]:
        raise RuntimeError("The saved result count does not match the run summary.")
    if exceptions["total"] != first["exception_count"]:
        raise RuntimeError("The saved exception count does not match the run summary.")

    first_outcome = "replayed an existing run" if first_status == 200 else "created a run"
    print(f"Health check: OK (database {health.get('database', 'unknown')})")
    print(f"Synthetic example: {first_outcome} ({first_status})")
    print("Retry check: same run returned again (200; duplicate prevented)")
    print(
        f"Saved records: {results['total']} results, "
        f"{exceptions['total']} exceptions, {first['review_count']} for human review"
    )
    print(f"Interactive API guide: {API_BASE}/docs")


if __name__ == "__main__":
    main()
