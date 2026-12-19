"""Run the same regional engine as Express. No caller-supplied commands or paths."""
import json
import subprocess
from pathlib import Path

from fastapi import APIRouter, Depends, HTTPException

from .security import require_api_key

router = APIRouter(prefix="/api", dependencies=[Depends(require_api_key)])
ROOT = Path(__file__).resolve().parent.parent


def run(action, payload):
    try:
        proc = subprocess.run(
            ["node", "server/cli.js", action], cwd=ROOT, input=json.dumps(payload),
            capture_output=True, text=True, timeout=60, check=False,
        )
    except subprocess.TimeoutExpired as exc:
        raise HTTPException(504, "Supplier search timed out") from exc
    except OSError as exc:
        raise HTTPException(503, "Node engine unavailable") from exc
    if proc.returncode == 2:
        raise HTTPException(400, proc.stderr.strip())
    if proc.returncode:
        raise HTTPException(502, "Sourcing engine error")
    return json.loads(proc.stdout)


@router.get("/agents")
def agents():
    return run("agents", {})


@router.get("/parts/search/{part_number}")
def search_number(part_number: str, region: str = "usa", brand: str = ""):
    return run("search", {"partNumber": part_number, "brand": brand, "region": region})


@router.post("/parts/source")
def source(payload: dict):
    return run("source", payload)


@router.post("/parts/add-to-cart")
def cart(payload: dict):
    return run("cart", payload)
