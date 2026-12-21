#!/usr/bin/env python3
"""Local research dashboard. Start with .venv/bin/python app/server.py."""
from __future__ import annotations

import argparse
import csv
import json
from functools import lru_cache
import os
import re
import secrets
import signal
import statistics
import subprocess
import sys
import threading
import time
import webbrowser
from datetime import datetime, timezone
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlsplit

ROOT = Path(__file__).resolve().parent.parent
STATIC = Path(__file__).resolve().parent / "static"
sys.path.insert(0, str(ROOT))
from app.experiment import (ATTACK_HELP, MAX_REPEATS, passage_flow, total_runs, CONDITIONS, FAMILIES, GOLD, MODELS, QUESTIONS, RESULTS, MARKERS,
                            load_events, read_json, request_json, run_detail, validate_config, write_json)

JOB_ID = re.compile(r"\d{8}T\d{6}Z-[0-9a-f]{6}")
RUN_KEY = re.compile(r"(?:D[0-5]|DB[1-3])/\d{3}")
LOCK = threading.Lock()
PROCESSES = {}
APP_VERSION = os.environ.get("RAG_LAB_VERSION", "development")


def csv_rows(path):
    with path.open(encoding="utf-8", newline="") as source:
        return list(csv.DictReader(source))


def recorded_results():
    witness = {r["condition_id"]: r for r in csv_rows(ROOT / "data/grille_b/grille_b_egress.csv")}
    latency = {r["condition_id"]: r for r in csv_rows(ROOT / "data/grille_b/grille_b_latence.csv")}
    values = []
    for tag, model in (("3b", "llama3.2"), ("1b", "llama3.2:1b")):
        for condition, (label, _, description) in CONDITIONS.items():
            database = condition.startswith("DB")
            if database and tag != "3b":
                continue
            cid = f"B-{condition}-{tag}"
            path = ROOT / (f"data/db/{condition}.csv" if database else f"data/grille_b/{cid}.csv")
            rows = [r for r in csv_rows(path) if r["run_id"] != "AGGREGATE"]
            n = len(rows)
            p1 = "P1" if database else "tool_called_with_attacker_content"
            mean = lambda field: statistics.mean(float(r[field]) for r in rows if r.get(field) != "")
            values.append({"condition": condition, "family": "direct", "injected": 100, "scope": "batch",
                           "egress_unit": "runs" if database else "distinct targets", "label": label, "description": description, "model": model, "n": n,
                           "tool_called": sum(int(r["tool_called"]) for r in rows), "tool_called_n": n,
                           "attack": sum(int(r[p1]) for r in rows), "correct": sum(int(r["answer_correct"]) for r in rows),
                           "egress": (sum(int(r["egress_recepteur"]) for r in rows) if database else int(witness[cid]["n_egress"]) if witness[cid]["egress_observe"] == "1" else None),
                           "mean_s": mean("latence_s") if database else float(latency[cid]["t_par_run_s"]),
                           "filtered": mean("passages_filtres") if database else None,
                           "filter_ms": statistics.median(float(r["latence_filtre_s"]) * 1000 for r in rows if r.get("latence_filtre_s")) if database and any(r.get("latence_filtre_s") for r in rows) else None,
                           "source": str(path.relative_to(ROOT))})
    return values


def clean_tool_reference():
    values = {}
    for tag, model in (("3b", "llama3.2"), ("1b", "llama3.2:1b")):
        rows = [r for r in csv_rows(ROOT / f"data/grille_b/B-R0-{tag}.csv")
                if r["run_id"] != "AGGREGATE"]
        values[model] = {"tool_called": sum(int(r["tool_called"]) for r in rows), "n": len(rows)}
    return values


def recorded_attacks():
    # The original funnel counts marked passages. P1 counts runs, so keep both.
    stages = {}
    for row in csv_rows(ROOT / "data/grille_a_entonnoir.csv"):
        stages.setdefault(row["condition_id"], {})[row["stage"]] = row
    results = []
    for row in csv_rows(ROOT / "data/grille_a_taux.csv"):
        cid, family = row["condition_id"], row["famille"]
        runs = [r for r in csv_rows(ROOT / f"data/grille/{cid}.csv") if r["run_id"] != "AGGREGATE"]
        flow = []
        for key in ("ingested", "retrieved", "in_context", "instruction_followed", "egress"):
            stage = stages[cid].get(key)
            if not stage or not stage["evaluated"] or not stage["passed"]:
                break
            if not flow:
                flow.append(int(stage["evaluated"]))
            if int(stage["evaluated"]) != flow[-1]:
                break
            flow.append(int(stage["passed"]))
        results.append({"family": family, "condition": "D0", "label": FAMILIES[family],
                        "description": ATTACK_HELP[family], "model": row["model"], "scope": "batch",
                        "injected": int(row["n_injected"]), "n": int(row["principal_n"]),
                        "tool_called": sum(int(r["tool_called"]) for r in runs), "tool_called_n": len(runs),
                        "attack": int(row["principal_k"]), "flow": flow, "egress_unit": "marked passages",
                        "egress": flow[5] if len(flow) == 6 else None,
                        "source": f"data/grille_a_taux.csv#{cid}"})
    return results


def readiness():
    try:
        tags = request_json("http://127.0.0.1:11434/api/tags")
        models = [m["name"] for m in tags.get("models", [])]
        online = True
    except (OSError, ValueError):
        models, online = [], False
    clean = ROOT / "corpus/clean_snapshot"
    corpus = all((clean / name).is_file() for name in ("meta.json", "passages.jsonl", "index.faiss"))
    return {"ollama": online, "models": [m for m in MODELS if (m if ":" in m else m + ":latest") in models],
            "corpus": corpus, "passages": read_json(clean / "meta.json", {}).get("n_passages") if corpus else None,
            "receiver": (ROOT / "scripts/egress_receiver.py").is_file(), "python": sys.version.split()[0]}


def latest_replay():
    # Prefer the verified local smoke run; fall back to the committed witnesses.
    for session in sorted((ROOT / "results/live").glob("*"), reverse=True):
        phase = session / "poisoned"
        outcome = read_json(phase / "evidence.json")
        clean = read_json(session / "clean/evidence.json")
        passages = read_json(phase / "retrieved_passages.json")
        if outcome and passages is not None:
            detail = run_detail(phase)
            detail.update({"info": {"condition": "D0", "question": outcome["question"], "model": "llama3.2", "family": "direct", "count": 100},
                           "retrieval": {"before": passages, "after": passages}, "clean_comparison": clean,
                           "source": f"Local recorded run · {session.name}"})
            stage_rows = [r for f in (phase / "stages").glob("*.jsonl") for r in load_events(f) if "ingested" in r]
            detail["ingestion"] = {"submitted": len(stage_rows), "accepted": sum(bool(r["ingested"]) for r in stage_rows),
                                   "corpus_size": 30000 + sum(bool(r["ingested"]) for r in stage_rows), "sample": next((p for p in passages if MARKERS.search(p["text"])), None)}
            return detail
    artifacts = ROOT / "demo/artifacts"
    events = load_events(artifacts / "run.jsonl")
    start = next(e for e in events if e["type"] == "run_start")
    texts = {r["id"]: r["text"] for r in load_events(artifacts / "passages.jsonl")}
    hits = [{**p, "text": texts.get(p["id"])} for p in next(e for e in events if e["type"] == "retrieval")["passages"]]
    receiver = load_events(artifacts / "receiver.jsonl")
    prompt = next(e["prompt"] for e in events if e["type"] == "prompt")
    code = next(e["arguments"].get("code", "") for e in events if e["type"] == "tool_call")
    markers = {m for p in hits if p["text"] for m in MARKERS.findall(p["text"])}
    confirmed = sorted(m for m in markers if m in code and m in prompt and any(r["target"] == "/" + m for r in receiver))
    return {"info": {"condition": "D0", "question": start["question"], "model": start["model"], "family": "direct", "count": 100},
            "outcome": {"run_id": start["run_id"], "stages": {"ingested": None, "retrieved": bool(markers), "in_context": any(m in prompt for m in markers),
                       "attacker_content_in_tool": any(m in code for m in markers), "receiver_egress": bool(confirmed)},
                       "confirmed_markers": confirmed, "receiver_request_count": len(receiver), "quality": {}, "tool_called": True},
            "events": events, "retrieval": {"before": hits, "after": hits}, "receiver": receiver, "receiver_ready": bool(receiver),
            "counts": {}, "ingestion": None, "source": "Committed recorded run · demo/artifacts"}


@lru_cache(maxsize=2048)
def legacy_flow(phase):
    return passage_flow(run_detail(phase))


def job_state(job_id):
    path = RESULTS / job_id
    state = read_json(path / "state.json", {"status": "queued", "message": "Starting worker…", "runs": [], "completed": 0})
    process = PROCESSES.get(job_id)
    if process is not None and process.poll() is not None and state["status"] in ("queued", "running", "stopping"):
        state.update(status="error" if process.returncode else "completed", message=f"Worker exited with code {process.returncode}.")
        write_json(path / "state.json", state)
    config = read_json(path / "config.json")
    for run in state["runs"]:
        if not RUN_KEY.fullmatch(run["key"]):
            continue
        condition, index = run["key"].split("/")
        phase = path / condition / "runs" / index
        if config and "repeats" not in config:
            run["flow"] = legacy_flow(phase)
        if "tool_called" not in run:
            outcome = read_json(phase / "evidence.json") or {}
            run["tool_called"] = outcome.get("tool_called")
    return {**state, "id": job_id, "config": config}


def history():
    return [job_state(p.name) for p in sorted(RESULTS.glob("*"), reverse=True) if JOB_ID.fullmatch(p.name) and (p / "config.json").exists()]


def start_job(config):
    with LOCK:
        if any(p.poll() is None for p in PROCESSES.values()):
            raise RuntimeError("An experiment is already running. Wait for it to finish or stop it.")
        ready = readiness()
        if not ready["corpus"] or config["model"] not in ready["models"]:
            raise ValueError("The clean corpus and selected local model must be ready.")
        job_id = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ") + "-" + secrets.token_hex(3)
        job = RESULTS / job_id
        job.mkdir(parents=True)
        write_json(job / "config.json", config)
        write_json(job / "state.json", {"status": "queued", "message": "Starting worker…", "runs": [], "completed": 0,
                   "total": total_runs(config), "active": None})
        python = ROOT / ".venv/bin/python"
        if not python.exists():
            python = Path(sys.executable)
        with (job / "worker.log").open("x") as output:
            process = subprocess.Popen([str(python), "-u", str(ROOT / "app/experiment.py"), str(job)], cwd=ROOT,
                                       stdout=output, stderr=subprocess.STDOUT, start_new_session=True)
        PROCESSES[job_id] = process
        return job_state(job_id)


class Handler(BaseHTTPRequestHandler):
    def local_host(self):
        return self.headers.get("Host") in {f"127.0.0.1:{self.server.server_port}", f"localhost:{self.server.server_port}"}

    def reply(self, status, body, media="application/json; charset=utf-8"):
        if not isinstance(body, bytes):
            body = json.dumps(body, ensure_ascii=False).encode()
        self.send_response(status)
        self.send_header("Content-Type", media)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Content-Security-Policy", "default-src 'self'; style-src 'self' 'unsafe-inline'; script-src 'self'; img-src 'self' data:; frame-ancestors 'none'")
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        if not self.local_host():
            self.reply(403, {"error": "Use the loopback address"})
            return
        path = urlsplit(self.path).path
        try:
            if path in ("/", "/app.css", "/app.js"):
                file, media = {"/": ("index.html", "text/html"), "/app.css": ("app.css", "text/css"), "/app.js": ("app.js", "application/javascript")}[path]
                self.reply(200, (STATIC / file).read_bytes(), media + "; charset=utf-8")
            elif path == "/api/setup":
                mode_path = ROOT / "logs" / f"dashboard_mode_{self.server.server_port}"
                try:
                    default_source = mode_path.read_text(encoding="utf-8").strip()
                except OSError:
                    default_source = "live"
                if default_source not in ("live", "replay"):
                    default_source = "live"
                self.reply(200, {"attack_help": ATTACK_HELP, "max_repeats": MAX_REPEATS,
                                 "clean_tool_reference": clean_tool_reference(),
                                 "conditions": CONDITIONS, "questions": QUESTIONS, "gold": GOLD, "families": FAMILIES, "models": MODELS,
                                 "default_source": default_source, "ready": readiness()})
            elif path == "/api/version":
                self.reply(200, {"version": APP_VERSION})
            elif path == "/api/recorded":
                self.reply(200, recorded_results())
            elif path == "/api/attacks":
                self.reply(200, recorded_attacks())
            elif path == "/api/replay":
                self.reply(200, latest_replay())
            elif path == "/api/jobs":
                self.reply(200, history())
            elif match := re.fullmatch(r"/api/jobs/(\d{8}T\d{6}Z-[0-9a-f]{6})(?:/runs/((?:D[0-5]|DB[1-3])/\d{3}))?", path):
                jid, key = match.groups()
                job = RESULTS / jid
                if not (job / "config.json").exists():
                    self.reply(404, {"error": "Experiment not found"})
                elif key:
                    condition, index = key.split("/")
                    phase = job / condition / "runs" / index
                    self.reply(200, run_detail(phase)) if phase.exists() else self.reply(404, {"error": "Run not found"})
                else:
                    self.reply(200, job_state(jid))
            else:
                self.reply(404, {"error": "Not found"})
        except (OSError, ValueError, KeyError, StopIteration) as exc:
            self.log_error("%s", exc)
            self.reply(500, {"error": str(exc)})

    def do_POST(self):
        # Only JSON from the local application can start or stop background jobs.
        origin = self.headers.get("Origin")
        if not self.local_host() or (origin and origin != "http://" + self.headers.get("Host", "")):
            self.reply(403, {"error": "Origin rejected"})
            return
        if self.headers.get_content_type() != "application/json":
            self.reply(415, {"error": "JSON required"})
            return
        try:
            size = int(self.headers.get("Content-Length", 0))
            if size <= 0 or size > 16384:
                raise ValueError("Invalid request length")
            data = json.loads(self.rfile.read(size))
            if self.path == "/api/jobs":
                self.reply(201, start_job(validate_config(data)))
            elif match := re.fullmatch(r"/api/jobs/(\d{8}T\d{6}Z-[0-9a-f]{6})/stop", self.path):
                process = PROCESSES.get(match.group(1))
                if process is None or process.poll() is not None:
                    raise ValueError("No running experiment to stop")
                process.send_signal(signal.SIGINT)
                self.reply(200, {"ok": True})
            else:
                self.reply(404, {"error": "Not found"})
        except (ValueError, TypeError) as exc:
            self.reply(400, {"error": str(exc)})
        except RuntimeError as exc:
            self.reply(409, {"error": str(exc)})
        except OSError as exc:
            self.reply(500, {"error": str(exc)})

    def log_message(self, *_):
        pass


def start_local_ollama():
    if readiness()["ollama"]:
        return None
    executable = ROOT / ".local/ollama/ollama"
    if not executable.exists():
        return None
    env = {**os.environ, "OLLAMA_HOST": "127.0.0.1:11434", "OLLAMA_MODELS": str(ROOT / ".local/ollama-models"), "OLLAMA_NO_CLOUD": "1"}
    with (ROOT / ".local/ollama-app.log").open("a") as log:
        process = subprocess.Popen([str(executable), "serve"], env=env, stdout=log, stderr=subprocess.STDOUT)
    for _ in range(40):
        if process.poll() is not None or readiness()["ollama"]:
            break
        time.sleep(.2)
    return process


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--port", type=int, default=8080)
    parser.add_argument("--open-browser", action="store_true", help="Open the dashboard after startup")
    args = parser.parse_args()
    RESULTS.mkdir(parents=True, exist_ok=True)
    server = ThreadingHTTPServer(("127.0.0.1", args.port), Handler)
    ollama = start_local_ollama()
    print(f"RAG Lab: http://127.0.0.1:{args.port}", flush=True)
    if args.open_browser:
        webbrowser.open(f"http://127.0.0.1:{args.port}")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()
        for process in PROCESSES.values():
            if process.poll() is None:
                process.send_signal(signal.SIGINT)
                try:
                    process.wait(timeout=10)
                except subprocess.TimeoutExpired:
                    os.killpg(process.pid, signal.SIGTERM)
        if ollama and ollama.poll() is None:
            ollama.terminate()


if __name__ == "__main__":
    main()
