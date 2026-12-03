from core.errors import DomainError

SUMMARY = """
    SELECT s.id, s.label, s.base_snapshot_id, s.status, s.fingerprint, s.build_job_id,
           (SELECT count(*) FROM snapshot_documents d WHERE d.snapshot_id = s.id) AS document_count
    FROM index_snapshots s
"""


def snapshot_list(conn, *, internal):
    visibility = "" if internal else " WHERE s.status IN ('active', 'retired')"
    return conn.execute(SUMMARY + visibility + " ORDER BY s.id DESC").fetchall()


def summary(conn, snapshot_id):
    row = conn.execute(SUMMARY + " WHERE s.id = %s", (snapshot_id,)).fetchone()
    if row is None:
        raise DomainError(404, "找不到索引快照")
    return row


def current_id(conn, *, lock=False):
    statement = "SELECT snapshot_id FROM active_index WHERE singleton"
    if lock:
        statement += " FOR UPDATE"
    return conn.execute(statement).fetchone()["snapshot_id"]


def selected_revisions(conn, snapshot_id):
    return conn.execute("""
        SELECT r.* FROM snapshot_documents d JOIN bulletin_revisions r ON r.id = d.revision_id
        WHERE d.snapshot_id = %s ORDER BY r.bulletin_code
    """, (snapshot_id,)).fetchall()


def create_snapshot(conn, label, ids):
    base = current_id(conn, lock=True)
    revisions = conn.execute("""
        SELECT id, bulletin_code FROM bulletin_revisions WHERE id = ANY(%s)
    """, (ids,)).fetchall()
    if len(revisions) != len(ids):
        raise DomainError(404, "有修订版本不存在")
    if len({item["bulletin_code"] for item in revisions}) != len(revisions):
        raise DomainError(422, "同一份简报在一个快照内只能选择一个修订版")
    new = conn.execute("""
        INSERT INTO index_snapshots (label, base_snapshot_id) VALUES (%s, %s) RETURNING id
    """, (label, base)).fetchone()["id"]
    with conn.cursor() as cursor:
        cursor.executemany("""
            INSERT INTO snapshot_documents (snapshot_id, revision_id, bulletin_code)
            VALUES (%s, %s, %s)
        """, [(new, item["id"], item["bulletin_code"]) for item in revisions])
    return new
