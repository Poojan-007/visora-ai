"""Evaluation endpoints: start a Recall@10 run, read the latest results."""
import json

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel

from app.evaluation import runner
from app.utils.security import require_admin

router = APIRouter(prefix="/api/evaluate", tags=["evaluation"])


class EvaluateRequest(BaseModel):
    approaches: list[str] = runner.DEFAULT_METHODS
    query_types: list[str] = runner.QUERY_TYPES


@router.post("", status_code=202, dependencies=[Depends(require_admin)])
def start_evaluation(req: EvaluateRequest = EvaluateRequest()):
    try:
        runner.load_queries()
    except FileNotFoundError as exc:
        raise HTTPException(409, str(exc)) from exc
    unknown = [m for m in req.approaches if m not in runner.METHODS]
    if unknown:
        raise HTTPException(422, f"Unknown methods {unknown}; choose from {list(runner.METHODS)}")
    if not runner.start_background(req.approaches, req.query_types):
        raise HTTPException(409, "An evaluation is already running.")
    return {"started": True, **runner.status()}


@router.get("/status")
def evaluation_status():
    return runner.status()


@router.get("/results")
def evaluation_results():
    path = runner.results_path()
    if not path.exists():
        raise HTTPException(404, "No evaluation results yet. POST /api/evaluate to run one.")
    return {"status": runner.status(), **json.loads(path.read_text())}


@router.get("/queries")
def evaluation_queries():
    try:
        return runner.load_queries()
    except FileNotFoundError as exc:
        raise HTTPException(404, str(exc)) from exc
