from core.errors import DomainError
from core.jobs import enqueue

from .search import search
from .snapshots import summary

TOP = 3
SEARCH_DEPTH = 1000
RUN_FIELDS = """
    r.id, r.label, r.baseline_snapshot_id, r.candidate_snapshot_id, r.status, r.job_id,
    r.claimed_at, r.cases_selected, r.error, r.created_at, r.completed_at
"""


def _snapshot_usable(conn, snapshot_id):
    item = summary(conn, snapshot_id)
    if item["status"] not in {"built", "active", "retired"}:
        raise DomainError(409, f"快照 {snapshot_id} 尚未构建完成，不能参与评测")
    if item["document_count"] == 0:
        raise DomainError(409, f"快照 {snapshot_id} 没有文档，不能参与评测")
    return item


def create_run(conn, *, label, baseline_snapshot_id, candidate_snapshot_id, actor):
    if baseline_snapshot_id == candidate_snapshot_id:
        raise DomainError(422, "基准与候选必须是两个不同的快照")
    _snapshot_usable(conn, baseline_snapshot_id)
    _snapshot_usable(conn, candidate_snapshot_id)
    run = conn.execute("""
        INSERT INTO evaluation_runs (label, baseline_snapshot_id, candidate_snapshot_id, created_by)
        VALUES (%s, %s, %s, %s) RETURNING id
    """, (label, baseline_snapshot_id, candidate_snapshot_id, actor)).fetchone()["id"]
    job = enqueue(conn, "evaluate_bulletin_index", {"run_id": run})
    conn.execute("UPDATE evaluation_runs SET job_id = %s WHERE id = %s", (job["id"], run))
    return summary_of(conn, run)


def _counts(conn, run_id):
    row = conn.execute("""
        SELECT count(*) AS total,
               count(*) FILTER (WHERE status = 'evaluated') AS evaluated
        FROM evaluation_run_cases WHERE run_id = %s
    """, (run_id,)).fetchone()
    return row["total"], row["evaluated"]


def _position(rank):
    return "未命中" if rank is None else f"第 {rank} 名"


def _regressions(conn, run_id):
    rows = conn.execute("""
        SELECT rc.case_id, c.model_code, c.serial, c.query, rc.correct_bulletin AS bulletin_code,
               rc.baseline_rank, rc.candidate_rank
        FROM evaluation_regressions g
        JOIN evaluation_run_cases rc ON rc.run_id = g.run_id AND rc.case_id = g.case_id
        JOIN evaluation_cases c ON c.id = g.case_id
        WHERE g.run_id = %s ORDER BY rc.case_id
    """, (run_id,)).fetchall()
    return [
        {**row, "baseline_position": _position(row["baseline_rank"]),
         "candidate_position": _position(row["candidate_rank"])}
        for row in rows
    ]


def summary_of(conn, run_id):
    run = conn.execute("SELECT " + RUN_FIELDS + " FROM evaluation_runs r WHERE r.id = %s",
                       (run_id,)).fetchone()
    if run is None:
        raise DomainError(404, "找不到评测运行")
    total, evaluated = _counts(conn, run_id)
    return {**run, "total_cases": total, "evaluated_cases": evaluated,
            "regressions": _regressions(conn, run_id)}


def detail_of(conn, run_id):
    run = summary_of(conn, run_id)
    rows = conn.execute("""
        SELECT rc.case_id, rc.correct_bulletin AS bulletin_code, c.model_code, c.serial, c.query,
               rc.status, rc.baseline_rank, rc.candidate_rank, rc.regressed, rc.evaluated_at
        FROM evaluation_run_cases rc JOIN evaluation_cases c ON c.id = rc.case_id
        WHERE rc.run_id = %s ORDER BY rc.case_id
    """, (run_id,)).fetchall()
    cases = [
        {**row, "baseline_position": _position(row["baseline_rank"]),
         "candidate_position": _position(row["candidate_rank"])}
        for row in rows
    ]
    return {**run, "cases": cases}


def run_list(conn):
    rows = conn.execute("SELECT " + RUN_FIELDS + " FROM evaluation_runs r ORDER BY r.id DESC").fetchall()
    return [summary_of(conn, row["id"]) for row in rows]


# ---------------------------------------------------------------------------
# Worker side: claim once, freeze the then-finalized case set, evaluate one case
# per commit so an interruption resumes without redoing finished cases.
# ---------------------------------------------------------------------------

def claim(conn, run_id):
    row = conn.execute("SELECT status FROM evaluation_runs WHERE id = %s FOR UPDATE",
                       (run_id,)).fetchone()
    if row is None:
        raise DomainError(404, "找不到评测运行")
    if row["status"] == "completed":
        return
    claimed_at = conn.execute("SELECT now() AS at").fetchone()["at"]
    conn.execute("""
        UPDATE evaluation_runs
        SET claimed_at = COALESCE(claimed_at, %s), status = 'running'
        WHERE id = %s
    """, (claimed_at, run_id))
    selected = conn.execute("SELECT cases_selected FROM evaluation_runs WHERE id = %s",
                            (run_id,)).fetchone()["cases_selected"]
    if selected:
        return
    conn.execute("""
        INSERT INTO evaluation_run_cases (run_id, case_id, correct_bulletin)
        SELECT %s, c.id, c.correct_bulletin
        FROM evaluation_cases c
        WHERE c.status = 'finalized' AND c.finalized_at <= %s
    """, (run_id, claimed_at))
    conn.execute("UPDATE evaluation_runs SET cases_selected = true WHERE id = %s", (run_id,))


def next_pending(conn, run_id):
    return conn.execute("""
        SELECT rc.case_id, rc.correct_bulletin, c.model_code, c.serial, c.query
        FROM evaluation_run_cases rc JOIN evaluation_cases c ON c.id = rc.case_id
        WHERE rc.run_id = %s AND rc.status = 'pending'
        ORDER BY rc.case_id LIMIT 1 FOR UPDATE
    """, (run_id,)).fetchone()


def _rank_for(conn, snapshot_id, case):
    result = search(conn, model=case["model_code"], serial=case["serial"],
                    text=case["query"], limit=SEARCH_DEPTH, snapshot_id=snapshot_id)
    for position, match in enumerate(result["matches"], start=1):
        if match["bulletin_code"] == case["correct_bulletin"]:
            return position
    return None


def evaluate_case(conn, run_id, case, *, baseline_snapshot_id, candidate_snapshot_id):
    baseline_rank = _rank_for(conn, baseline_snapshot_id, case)
    candidate_rank = _rank_for(conn, candidate_snapshot_id, case)
    regressed = (baseline_rank is not None and baseline_rank <= TOP
                 and (candidate_rank is None or candidate_rank > TOP))
    conn.execute("""
        UPDATE evaluation_run_cases
        SET status = 'evaluated', baseline_rank = %s, candidate_rank = %s,
            regressed = %s, evaluated_at = now()
        WHERE run_id = %s AND case_id = %s
    """, (baseline_rank, candidate_rank, regressed, run_id, case["case_id"]))
    if regressed:
        conn.execute("""
            INSERT INTO evaluation_regressions
                (run_id, case_id, bulletin_code, baseline_rank, candidate_rank)
            VALUES (%s, %s, %s, %s, %s)
            ON CONFLICT (run_id, case_id) DO NOTHING
        """, (run_id, case["case_id"], case["correct_bulletin"], baseline_rank, candidate_rank))
    return regressed


def finish(conn, run_id):
    conn.execute("""
        UPDATE evaluation_runs SET status = 'completed', completed_at = now(), error = NULL
        WHERE id = %s
    """, (run_id,))
