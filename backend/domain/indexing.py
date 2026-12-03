from collections import Counter
from hashlib import sha256
import json

from core.errors import DomainError

from .snapshots import selected_revisions
from .tokenizer import tokenize


def build(conn, snapshot_id):
    snapshot = conn.execute("""
        SELECT status FROM index_snapshots WHERE id = %s FOR UPDATE
    """, (snapshot_id,)).fetchone()
    if snapshot is None or snapshot["status"] != "queued":
        raise DomainError(409, "索引快照已处理或不存在")

    manifest = []
    for row in selected_revisions(conn, snapshot_id):
        terms = Counter(tokenize(row["title"]) + tokenize(row["body"]))
        if not terms:
            raise DomainError(422, f"简报 {row['bulletin_code']} 没有可检索词项")
        size = sum(terms.values())
        conn.execute("""
            UPDATE snapshot_documents SET document_length = %s WHERE snapshot_id = %s AND revision_id = %s
        """, (size, snapshot_id, row["id"]))
        with conn.cursor() as cursor:
            cursor.executemany("""
                INSERT INTO index_postings (snapshot_id, revision_id, term, term_frequency)
                VALUES (%s, %s, %s, %s)
            """, [(snapshot_id, row["id"], term, count) for term, count in terms.items()])
        manifest.append({**row, "terms": terms})

    version = json.dumps(manifest, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
    fingerprint = sha256(version.encode()).hexdigest()
    conn.execute("""
        UPDATE index_snapshots SET status = 'built', fingerprint = %s WHERE id = %s
    """, (fingerprint, snapshot_id))
    return {"snapshot_id": snapshot_id, "document_count": len(manifest), "fingerprint": fingerprint}
