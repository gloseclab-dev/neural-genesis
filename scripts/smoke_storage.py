"""Verify SQLite persistence across two local backend processes. Port 8000 must be free."""
import json
import os
from pathlib import Path
import socket
import subprocess
import sys
from tempfile import TemporaryDirectory
import time
from urllib.error import URLError
from urllib.request import Request, urlopen

BASE = "http://127.0.0.1:8000"


def request(path, method="GET", data=None):
    body = json.dumps(data).encode() if data is not None else None
    headers = {"Content-Type": "application/json"} if body else {}
    with urlopen(Request(BASE + path, data=body, headers=headers, method=method), timeout=3) as response:
        return json.load(response)


def start(database):
    env = {**os.environ, "NEURAL_GENESIS_RESEARCH_DB": str(database)}
    process = subprocess.Popen([sys.executable, "-m", "uvicorn", "neural_genesis.api.app:app",
                                "--host", "127.0.0.1", "--port", "8000"],
                               env=env, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    for _ in range(100):
        if process.poll() is not None:
            raise RuntimeError("Backend exited before startup.")
        try:
            request("/api/health")
            return process
        except (URLError, TimeoutError):
            time.sleep(.1)
    process.terminate()
    process.wait()
    raise RuntimeError("Backend did not start.")


def stop(process):
    process.terminate()
    process.wait(timeout=10)


def main():
    with socket.socket() as probe:
        try:
            probe.bind(("127.0.0.1", 8000))
        except OSError:
            raise SystemExit("Port 8000 is in use. Stop the local backend first.")
    with TemporaryDirectory() as directory:
        db = Path(directory) / "research.sqlite3"
        first = start(db)
        try:
            for _ in range(10):
                request("/api/step", "POST")
            request("/api/scientist")
            job = request("/api/experiments", "POST", {"ticks": 10, "seeds": [42],
                          "baseline": {"population": 2}, "experimental": {"population": 2}})
            request(f"/api/experiments/{job['id']}/start", "POST", {"approved": True})
            for _ in range(200):
                jobs = request("/api/experiments")
                status = next(j["status"] for j in jobs if j["id"] == job["id"])
                if status == "complete":
                    break
                if status == "failed":
                    raise RuntimeError("Experiment failed.")
                time.sleep(.1)
            else:
                raise RuntimeError("Experiment timed out.")
            before = request("/api/research/storage")
        finally:
            stop(first)
        second = start(db)
        try:
            after = request("/api/research/storage")
        finally:
            stop(second)
        old = {(r["session"], r["id"]) for r in before["lineage"]}
        new = {(r["session"], r["id"]) for r in after["lineage"]}
        if not old or not old <= new:
            raise SystemExit("Persisted lineage was missing after restart.")
        for kind in ("discoveries", "experiments", "reports"):
            if not before[kind] or not all(record in after[kind] for record in before[kind]):
                raise SystemExit(f"Persisted {kind} were missing after restart.")
        print(json.dumps({"restart_verified": True, "previous_lineage_records": len(old),
                          "retained_lineage_records": len(old & new),
                          "retained_discoveries": len(before["discoveries"]),
                          "retained_experiments": len(before["experiments"]),
                          "retained_reports": len(before["reports"])}))


if __name__ == "__main__":
    main()
