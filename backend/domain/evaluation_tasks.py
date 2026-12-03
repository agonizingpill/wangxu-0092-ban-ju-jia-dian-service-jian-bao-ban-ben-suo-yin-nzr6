from core.errors import DomainError

from .evaluation_runs import claim, evaluate_case, finish, next_pending


def evaluate(conn, run_id):
    """Evaluate a run against two snapshots from the worker.

    The run is claimed once; the case set is frozen from the cases finalized by the
    claim moment. Each case is committed on its own, so an interrupted run resumes
    with only the pending cases and never re-records an already counted case.
    """
    run = conn.execute("""
        SELECT baseline_snapshot_id, candidate_snapshot_id, status
        FROM evaluation_runs WHERE id = %s FOR UPDATE
    """, (run_id,)).fetchone()
    if run is None:
        raise DomainError(404, "找不到评测运行")
    if run["status"] == "completed":
        return {"run_id": run_id, "already_completed": True}
    claim(conn, run_id)
    conn.commit()
    baseline = run["baseline_snapshot_id"]
    candidate = run["candidate_snapshot_id"]
    evaluated = 0
    while True:
        case = next_pending(conn, run_id)
        if case is None:
            break
        evaluate_case(conn, run_id, case,
                      baseline_snapshot_id=baseline, candidate_snapshot_id=candidate)
        conn.commit()
        evaluated += 1
    finish(conn, run_id)
    conn.commit()
    return {"run_id": run_id, "evaluated": evaluated}
