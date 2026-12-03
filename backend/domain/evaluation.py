from core.errors import DomainError

from .catalog import serial_bounds
from .tokenizer import tokenize

CASE_FIELDS = (
    "id", "model_code", "serial", "query", "status", "correct_bulletin", "finalized_at",
    "decision_source", "decided_by", "decision_note", "created_by", "created_at",
)
ANNOTATION_FIELDS = ("id", "actor", "bulletin_code", "note", "created_at", "updated_at")


def _case_or_404(conn, case_id, *, lock=False):
    case = conn.execute(
        "SELECT * FROM evaluation_cases WHERE id = %s" + (" FOR UPDATE" if lock else ""),
        (case_id,),
    ).fetchone()
    if case is None:
        raise DomainError(404, "找不到评测用例")
    return case


def _annotations(conn, case_id):
    return conn.execute("""
        SELECT id, actor, bulletin_code, note, created_at, updated_at
        FROM evaluation_annotations WHERE case_id = %s ORDER BY created_at, id
    """, (case_id,)).fetchall()


def _present(conn, case):
    return {**{field: case[field] for field in CASE_FIELDS},
            "annotations": [{field: row[field] for field in ANNOTATION_FIELDS}
                            for row in _annotations(conn, case["id"])]}


def _check_bulletin(conn, code, model_code):
    row = conn.execute(
        "SELECT model_code FROM service_bulletins WHERE code = %s", (code,)
    ).fetchone()
    if row is None:
        raise DomainError(404, f"找不到服务简报 {code}")
    if row["model_code"] != model_code:
        raise DomainError(422, f"简报 {code} 不属于机型 {model_code}")


def _finalize(conn, case_id, bulletin, source, actor, note):
    return conn.execute("""
        UPDATE evaluation_cases
        SET status = 'finalized', correct_bulletin = %s, finalized_at = now(),
            decision_source = %s, decided_by = %s, decision_note = %s
        WHERE id = %s AND status <> 'finalized' RETURNING *
    """, (bulletin, source, actor, note, case_id)).fetchone()


def _settle(conn, case_id, *, locked=False):
    """两名坐席标注一致即定案；不一致则挂起等主管裁定。"""
    current = _case_or_404(conn, case_id, lock=locked)
    if current["status"] == "finalized":
        return current
    annotations = _annotations(conn, case_id)
    if len(annotations) < 2:
        if current["status"] == "escalated":
            conn.execute("UPDATE evaluation_cases SET status = 'open' WHERE id = %s", (case_id,))
        return current
    votes = {row["bulletin_code"] for row in annotations}
    if len(votes) != 1:
        if current["status"] == "open":
            conn.execute("UPDATE evaluation_cases SET status = 'escalated' WHERE id = %s", (case_id,))
        return _case_or_404(conn, case_id)
    note = f"{len(annotations)} 名坐席意见一致"
    return _finalize(conn, case_id, votes.pop(), "agreement", "agreement", note) or _case_or_404(conn, case_id)


def create_case(conn, *, model_code, serial, query, actor):
    lower, upper = serial_bounds(conn, model_code)
    if not lower <= serial <= upper:
        raise DomainError(422, f"序列号超出型号 {model_code} 的登记区间 {lower}–{upper}")
    if not tokenize(query):
        raise DomainError(422, "问法至少需要一个可检索的简报词项")
    case = conn.execute("""
        INSERT INTO evaluation_cases (model_code, serial, query, created_by)
        VALUES (%s, %s, %s, %s) RETURNING *
    """, (model_code, serial, query, actor)).fetchone()
    return _present(conn, case)


def cases(conn, *, unscheduled=None):
    query = "SELECT * FROM evaluation_cases"
    if unscheduled:
        query += (" WHERE status IN ('finalized', 'escalated')"
                  " AND NOT EXISTS (SELECT 1 FROM evaluation_run_cases rc WHERE rc.case_id = evaluation_cases.id)")
    query += " ORDER BY id"
    return [_present(conn, row) for row in conn.execute(query).fetchall()]


def case(conn, case_id):
    return _present(conn, _case_or_404(conn, case_id))


def annotate(conn, case_id, *, actor, bulletin_code, note):
    current = _case_or_404(conn, case_id, lock=True)
    if current["status"] == "finalized":
        raise DomainError(409, "用例已定案，不能再提交标注")
    _check_bulletin(conn, bulletin_code, current["model_code"])
    conn.execute("""
        INSERT INTO evaluation_annotations (case_id, actor, bulletin_code, note)
        VALUES (%s, %s, %s, %s)
        ON CONFLICT (case_id, actor) DO UPDATE
        SET bulletin_code = EXCLUDED.bulletin_code,
            note = EXCLUDED.note, updated_at = now()
    """, (case_id, actor, bulletin_code, note))
    _settle(conn, case_id, locked=True)
    return _present(conn, _case_or_404(conn, case_id))


def adjudicate(conn, case_id, *, actor, bulletin_code, note):
    current = _case_or_404(conn, case_id, lock=True)
    if current["status"] == "finalized":
        raise DomainError(409, "用例已定案")
    annotations = _annotations(conn, case_id)
    if len(annotations) < 2:
        raise DomainError(409, "需至少两名坐席提交标注后才可裁定")
    if {row["bulletin_code"] for row in annotations} == {bulletin_code}:
        raise DomainError(409, "标注意见已一致，无需裁定")
    _check_bulletin(conn, bulletin_code, current["model_code"])
    finalized = _finalize(conn, case_id, bulletin_code, "adjudication", actor, note)
    if finalized is None:
        raise DomainError(409, "用例已定案")
    return _present(conn, finalized)
