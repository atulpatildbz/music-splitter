"""Localhost web app for splitting songs into stems.

Run with:  python app.py        (or: .venv/bin/python app.py)
"""

from __future__ import annotations

import json
import re
import threading
import time
import uuid
from pathlib import Path
from typing import Any

import uvicorn
from fastapi import FastAPI, File, Form, HTTPException, UploadFile
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

from splitter import separate

ROOT = Path(__file__).parent
OUTPUT_DIR = ROOT / "output"
STATIC_DIR = ROOT / "static"
OUTPUT_DIR.mkdir(exist_ok=True)

MODELS_INFO = [
    {
        "name": "htdemucs",
        "stems": 4,
        "speed": 4,
        "quality": 4,
        "summary": "Best balance of speed and quality. Recommended default.",
        "description": "Hybrid Transformer Demucs. 4 stems: vocals, drums, bass, other. ~45s on M-series MPS for a 4-min track.",
    },
    {
        "name": "htdemucs_ft",
        "stems": 4,
        "speed": 1,
        "quality": 5,
        "summary": "Highest quality, ~4x slower.",
        "description": "Fine-tuned htdemucs — runs 4 specialized models (one per stem). Cleaner vocals and bass separation, but takes ~3-4 min for a 4-min track on MPS.",
    },
    {
        "name": "htdemucs_6s",
        "stems": 6,
        "speed": 4,
        "quality": 3,
        "summary": "6 stems (adds piano + guitar). Experimental.",
        "description": "Same speed as htdemucs but outputs 6 stems: vocals, drums, bass, other, piano, guitar. Piano/guitar quality is hit-or-miss on tracks where they aren't prominent.",
    },
    {
        "name": "mdx_extra",
        "stems": 4,
        "speed": 3,
        "quality": 4,
        "summary": "Pre-transformer model. Winner of MDX Challenge 2021.",
        "description": "Hybrid Demucs v3. Slightly different artefact profile than htdemucs — sometimes preferred for bass-heavy or electronic tracks. ~1.5x slower than htdemucs.",
    },
    {
        "name": "mdx_extra_q",
        "stems": 4,
        "speed": 3,
        "quality": 3,
        "summary": "Quantized mdx_extra. Smaller download, lower memory.",
        "description": "Quantized version of mdx_extra (~120 MB vs ~300 MB) with a small quality cost. Good for low-RAM machines.",
    },
]
AVAILABLE_MODELS = [m["name"] for m in MODELS_INFO]

app = FastAPI(title="music_splitter")

_jobs: dict[str, dict[str, Any]] = {}
_jobs_lock = threading.Lock()


def _slug(s: str) -> str:
    s = re.sub(r"[^\w\s.-]", "", s, flags=re.UNICODE).strip()
    s = re.sub(r"\s+", "_", s)
    return s[:80] or "song"


def _update(job_id: str, **fields: Any) -> None:
    with _jobs_lock:
        if job_id in _jobs:
            _jobs[job_id].update(fields)


def _scan_disk_job(job_dir: Path) -> dict[str, Any] | None:
    meta_file = job_dir / "meta.json"
    if not meta_file.exists():
        return None
    try:
        meta = json.loads(meta_file.read_text())
    except (OSError, json.JSONDecodeError):
        return None
    stems = sorted(p.stem for p in job_dir.glob("*.wav"))
    if not stems:
        return None
    return {
        "id": job_dir.name,
        "name": meta.get("name", job_dir.name),
        "model": meta.get("model", "unknown"),
        "two_stems": meta.get("two_stems", False),
        "created_at": meta.get("created_at", job_dir.stat().st_mtime),
        "status": "done",
        "progress": 100,
        "stems": stems,
    }


def _run_job(job_id: str, input_path: Path, job_dir: Path, model: str, two_stems: bool) -> None:
    try:
        _update(job_id, status="running", message="starting")

        def progress_cb(stage: str, pct: float) -> None:
            _update(job_id, message=stage, progress=pct)

        separate(input_path, job_dir, model_name=model, two_stems=two_stems, progress_cb=progress_cb)

        stems = sorted(p.stem for p in job_dir.glob("*.wav"))
        _update(job_id, status="done", progress=100, message="complete", stems=stems)
    except Exception as e:  # noqa: BLE001 — surface any failure to the UI
        _update(job_id, status="error", message=f"{type(e).__name__}: {e}")


@app.get("/api/models")
def list_models() -> dict[str, list[dict[str, Any]]]:
    return {"models": MODELS_INFO}


@app.post("/api/jobs")
async def create_job(
    file: UploadFile = File(...),
    model: str = Form("htdemucs"),
    two_stems: bool = Form(False),
) -> dict[str, str]:
    if model not in AVAILABLE_MODELS:
        raise HTTPException(400, f"Unknown model: {model}")

    original_name = file.filename or "song"
    base_slug = _slug(Path(original_name).stem)
    job_id = f"{base_slug}__{uuid.uuid4().hex[:6]}"
    job_dir = OUTPUT_DIR / job_id
    job_dir.mkdir(parents=True, exist_ok=True)

    suffix = Path(original_name).suffix or ".bin"
    input_path = job_dir / f"original{suffix}"
    with open(input_path, "wb") as f:
        while chunk := await file.read(1024 * 1024):
            f.write(chunk)

    meta = {
        "id": job_id,
        "name": original_name,
        "model": model,
        "two_stems": two_stems,
        "created_at": time.time(),
    }
    (job_dir / "meta.json").write_text(json.dumps(meta, indent=2))

    with _jobs_lock:
        _jobs[job_id] = {
            **meta,
            "status": "pending",
            "progress": 0,
            "message": "queued",
            "stems": [],
        }

    threading.Thread(
        target=_run_job, args=(job_id, input_path, job_dir, model, two_stems), daemon=True
    ).start()
    return {"job_id": job_id}


@app.get("/api/jobs")
def list_jobs() -> list[dict[str, Any]]:
    seen: dict[str, dict[str, Any]] = {}
    for d in OUTPUT_DIR.iterdir():
        if not d.is_dir():
            continue
        info = _scan_disk_job(d)
        if info:
            seen[info["id"]] = info
    with _jobs_lock:
        for jid, j in _jobs.items():
            seen[jid] = {**seen.get(jid, {}), **j}
    return sorted(seen.values(), key=lambda j: j.get("created_at", 0), reverse=True)


@app.get("/api/jobs/{job_id}")
def get_job(job_id: str) -> dict[str, Any]:
    with _jobs_lock:
        if job_id in _jobs:
            return dict(_jobs[job_id])
    job_dir = OUTPUT_DIR / job_id
    if job_dir.exists():
        info = _scan_disk_job(job_dir)
        if info:
            return info
    raise HTTPException(404, "job not found")


@app.get("/api/jobs/{job_id}/stems/{stem}")
def get_stem(job_id: str, stem: str) -> FileResponse:
    if not re.fullmatch(r"[A-Za-z0-9_-]+", stem):
        raise HTTPException(400, "invalid stem name")
    path = OUTPUT_DIR / job_id / f"{stem}.wav"
    if not path.exists():
        raise HTTPException(404, "stem not found")
    return FileResponse(path, media_type="audio/wav")


app.mount("/", StaticFiles(directory=str(STATIC_DIR), html=True), name="static")


if __name__ == "__main__":
    uvicorn.run(app, host="127.0.0.1", port=8000, log_level="info")
