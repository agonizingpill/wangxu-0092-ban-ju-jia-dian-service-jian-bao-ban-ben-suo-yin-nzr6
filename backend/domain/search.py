from core.errors import DomainError

from .catalog import assert_serial
from .ranking import rank
from .snapshots import current_id, summary
from .tokenizer import tokenize


def search(conn, *, model, serial, text, limit, snapshot_id=None):
    assert_serial(conn, model, serial)
    if snapshot_id is None:
        snapshot_id = current_id(conn)
        if snapshot_id is None:
            raise DomainError(404, "当前没有已发布索引")
    elif summary(conn, snapshot_id)["status"] == "queued":
        raise DomainError(409, "快照正在等待构建，暂不能试搜")
    query = sorted(set(tokenize(text)))
    if not query:
        raise DomainError(422, "输入至少一个可检索的简报词项")
    documents = conn.execute("""
        SELECT r.*, d.document_length
        FROM snapshot_documents d
        JOIN bulletin_revisions r ON r.id = d.revision_id
        JOIN service_bulletins b ON b.code = d.bulletin_code
        WHERE d.snapshot_id = %s AND b.model_code = %s
    """, (snapshot_id, model)).fetchall()
    postings = conn.execute("""
        SELECT revision_id, term, term_frequency FROM index_postings
        WHERE snapshot_id = %s AND revision_id = ANY(%s) AND term = ANY(%s)
    """, (snapshot_id, [row["id"] for row in documents], query)).fetchall()
    return {
        "snapshot_id": snapshot_id, "model_code": model, "serial": serial, "query_terms": query,
        "matches": rank(documents, postings, serial=serial)[:limit],
    }
