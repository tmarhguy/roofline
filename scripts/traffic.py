"""Generate mixed traffic against a Roofline Lab instance so dashboards move.

Usage: python scripts/traffic.py --url http://localhost:8000 --seconds 120
Standard library only.
"""

import argparse
import json
import random
import time
import urllib.error
import urllib.request


def post(url: str, payload: dict) -> int:
    req = urllib.request.Request(
        url + "/api/analyze",
        data=json.dumps(payload).encode(),
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=5) as resp:
            return resp.status
    except urllib.error.HTTPError as err:
        return err.code


def get(url: str) -> int:
    try:
        with urllib.request.urlopen(url, timeout=5) as resp:
            return resp.status
    except urllib.error.HTTPError as err:
        return err.code


def random_payload() -> dict:
    roll = random.random()
    if roll < 0.15:  # invalid input -> 422
        return {
            "peak_tflops": 20,
            "memory_bandwidth_gbps": 0,
            "arithmetic_intensity": 8,
        }
    return {
        "peak_tflops": round(random.uniform(5, 200), 2),
        "memory_bandwidth_gbps": round(random.uniform(200, 4000), 1),
        "arithmetic_intensity": round(10 ** random.uniform(-1, 3), 3),
    }


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--url", default="http://localhost:8000")
    parser.add_argument("--seconds", type=int, default=120)
    parser.add_argument("--rps", type=float, default=5.0)
    args = parser.parse_args()

    url = args.url.rstrip("/")
    deadline = time.monotonic() + args.seconds
    counts: dict[int, int] = {}
    while time.monotonic() < deadline:
        if random.random() < 0.1:
            status = get(url + random.choice(["/", "/health", "/not-a-page"]))
        else:
            status = post(url, random_payload())
        counts[status] = counts.get(status, 0) + 1
        time.sleep(1 / args.rps)
    print("status counts:", dict(sorted(counts.items())))


if __name__ == "__main__":
    main()
