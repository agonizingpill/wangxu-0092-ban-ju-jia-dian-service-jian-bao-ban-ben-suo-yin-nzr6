from fastapi import APIRouter, Depends

from core.access import allow
from core.db import transaction
from core.errors import DomainError
from core.jobs import enqueue

from .evaluation import adjudicate, annotate, case, cases, create_case
from .evaluation_contracts import (
    AdjudicationInput, Annotation, AnnotationInput, EvaluationCase, EvaluationCaseInput,
    EvaluationRun, EvaluationRunDetail, RunInput,
)
from .evaluation_runs import create_run, detail_of, run_list

router = APIRouter(prefix="/evaluations", tags=["Index evaluations"])
@router.get("/cases", response_model=list[EvaluationCase])
def list_cases(unscheduled: bool = False, _user=Depends(allow("operator", "admin"))):
    with transaction() as conn:
        return cases(conn, unscheduled=unscheduled)


@router.post("/cases", status_code=201, response_model=EvaluationCase)
def open_case(body: EvaluationCaseInput, user=Depends(allow("operator", "admin"))):
    with transaction() as conn:
        return create_case(conn, model_code=body.model_code, serial=body.serial,
                           query=body.query, actor=user["username"])


@router.get("/cases/{case_id}", response_model=EvaluationCase)
def read_case(case_id: int, _user=Depends(allow("operator", "admin"))):
    with transaction() as conn:
        return case(conn, case_id)


@router.post("/cases/{case_id}/annotations", response_model=Annotation)
def submit_annotation(case_id: int, body: AnnotationInput,
                      user=Depends(allow("operator", "admin"))):
    with transaction() as conn:
        annotate(conn, case_id, actor=user["username"],
                 bulletin_code=body.bulletin_code, note=body.note)
        return next(row for row in conn.execute("""
            SELECT id, actor, bulletin_code, note, created_at, updated_at
            FROM evaluation_annotations WHERE case_id = %s AND actor = %s
        """, (case_id, user["username"])).fetchall())


@router.post("/cases/{case_id}/adjudication", response_model=EvaluationCase)
def decide(case_id: int, body: AdjudicationInput, user=Depends(allow("admin"))):
    with transaction() as conn:
        return adjudicate(conn, case_id, actor=user["username"],
                          bulletin_code=body.bulletin_code, note=body.note)


@router.get("/runs", response_model=list[EvaluationRun])
def list_runs(_user=Depends(allow("operator", "admin"))):
    with transaction() as conn:
        return run_list(conn)


@router.post("/runs", status_code=202, response_model=EvaluationRun)
def start_run(body: RunInput, user=Depends(allow("admin"))):
    with transaction() as conn:
        return create_run(conn, label=body.label,
                          baseline_snapshot_id=body.baseline_snapshot_id,
                          candidate_snapshot_id=body.candidate_snapshot_id,
                          actor=user["username"])


@router.get("/runs/{run_id}", response_model=EvaluationRunDetail)
def read_run(run_id: int, _user=Depends(allow("operator", "admin"))):
    with transaction() as conn:
        return detail_of(conn, run_id)


@router.post("/runs/{run_id}/retry", status_code=202, response_model=EvaluationRun)
def retry_run(run_id: int, _user=Depends(allow("admin"))):
    """Requeue a stalled or failed run. Finished cases are kept; only pending ones run."""
    with transaction() as conn:
        run = conn.execute(
            "SELECT status, job_id FROM evaluation_runs WHERE id = %s", (run_id,)
        ).fetchone()
        if run is None:
            raise DomainError(404, "找不到评测运行")
        if run["status"] == "completed":
            raise DomainError(409, "评测已完成，无需重试")
        job = enqueue(conn, "evaluate_bulletin_index", {"run_id": run_id})
        conn.execute(
            "UPDATE evaluation_runs SET job_id = %s, status = 'queued', error = NULL WHERE id = %s",
            (job["id"], run_id),
        )
        return detail_of(conn, run_id)
