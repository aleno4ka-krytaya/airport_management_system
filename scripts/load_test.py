"""Reproduce the read-only load scenario against the local Docker instance."""

import json
import statistics
import time
import urllib.request
from concurrent.futures import ThreadPoolExecutor


def request(index):
    is_flight_request = index % 2 == 1
    path = "/api/flights" if is_flight_request else "/api/health"
    started = time.perf_counter()
    try:
        with urllib.request.urlopen(f"http://localhost:8081{path}", timeout=5) as response:
            data = json.load(response)
            valid = isinstance(data, list) if is_flight_request else data.get("status") == "ok"
            accepted = response.status == 200 and valid
    except (OSError, ValueError, AttributeError):
        accepted = False
    return accepted, 1000 * (time.perf_counter() - started)


def main():
    start = time.perf_counter()
    with ThreadPoolExecutor(max_workers=10) as pool:
        results = list(pool.map(request, range(100)))
    durations = sorted(duration for _, duration in results)
    successful = sum(accepted for accepted, _ in results)
    p95 = durations[94]
    print(f"accepted={successful}/100, p50_ms={statistics.median(durations):.1f}, "
          f"p95_ms={p95:.1f}, duration_s={time.perf_counter() - start:.2f}")
    return 0 if successful == 100 and p95 <= 750 else 1


if __name__ == "__main__":
    raise SystemExit(main())
