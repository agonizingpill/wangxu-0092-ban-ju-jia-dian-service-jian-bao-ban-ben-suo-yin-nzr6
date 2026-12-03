from typing import Annotated

from fastapi import APIRouter, Depends, Query

from core.access import allow
from core.db import transaction
from core.jobs import enqueue

from .catalog import all_models, bulletins_for, register_bulletin, register_model
from .contracts import (
    BuildInput, Bulletin, Model, Revision, RevisionInput, SearchResult, Snapshot, SnapshotReview,
)
from .coverage import review
from .publishing import publish
from .revisions import append_revision, list_revisions
from .search import search
from .snapshots import create_snapshot, snapshot_list

router = APIRouter(prefix="/bulletins", tags=["Service bulletins"])
QueryText = Annotated[str, Query(min_length=1, max_length=100)]
ModelCode = Annotated[str, Query(pattern=r"^[A-Z]{2}-[0-9]{2}$")]
Serial = Annotated[int, Query(gt=0, le=2_147_483_647)]
Limit = Annotated[int, Query(ge=1, le=30)]


@router.get("/models", response_model=list[Model])
def models(_user=Depends(allow())):
    with transaction() as conn:
        return all_models(conn)


@router.post("/models", status_code=201, response_model=Model)
def create_model(model: Model, _user=Depends(allow("admin"))):
    with transaction() as conn:
        return register_model(conn, model)


@router.get("/series", response_model=list[Bulletin])
def series(model: ModelCode, _user=Depends(allow())):
    with transaction() as conn:
        return bulletins_for(conn, model)


@router.post("/series", status_code=201, response_model=Bulletin)
def create_series(change: Bulletin, _user=Depends(allow("admin"))):
    with transaction() as conn:
        return register_bulletin(conn, change)


@router.get("/revisions/{code}", response_model=list[Revision])
def revisions(code: str, _user=Depends(allow("operator", "admin"))):
    with transaction() as conn:
        return list_revisions(conn, code)


@router.post("/revisions/{code}", status_code=201, response_model=Revision)
def revise(code: str, change: RevisionInput, _user=Depends(allow("operator", "admin"))):
    with transaction() as conn:
        return append_revision(conn, code, change)


@router.get("/snapshots", response_model=list[Snapshot])
def snapshots(user=Depends(allow())):
    with transaction() as conn:
        return snapshot_list(conn, internal=user["role"] in {"operator", "admin"})


@router.post("/snapshots", status_code=202)
def queue_build(change: BuildInput, _user=Depends(allow("operator", "admin"))):
    with transaction() as conn:
        snapshot = create_snapshot(conn, change.label, change.revision_ids)
        job = enqueue(conn, "build_bulletin_index", {"snapshot_id": snapshot})
        conn.execute("UPDATE index_snapshots SET build_job_id = %s WHERE id = %s", (job["id"], snapshot))
        return {"snapshot_id": snapshot, "job": job}


@router.get("/snapshots/{snapshot_id}/review", response_model=SnapshotReview)
def review_candidate(snapshot_id: int, _user=Depends(allow("operator", "admin"))):
    with transaction() as conn:
        return review(conn, snapshot_id)


@router.post("/snapshots/{snapshot_id}/publish", response_model=Snapshot)
def release(snapshot_id: int, _user=Depends(allow("admin"))):
    with transaction() as conn:
        return publish(conn, snapshot_id)


@router.get("/search", response_model=SearchResult)
def active_search(model: ModelCode, serial: Serial, q: QueryText, limit: Limit = 10, _user=Depends(allow())):
    with transaction() as conn:
        return search(conn, model=model, serial=serial, text=q, limit=limit)


@router.get("/snapshots/{snapshot_id}/preview", response_model=SearchResult)
def preview(snapshot_id: int, model: ModelCode, serial: Serial, q: QueryText,
            limit: Limit = 10, _user=Depends(allow("operator", "admin"))):
    with transaction() as conn:
        return search(conn, model=model, serial=serial, text=q, limit=limit, snapshot_id=snapshot_id)
