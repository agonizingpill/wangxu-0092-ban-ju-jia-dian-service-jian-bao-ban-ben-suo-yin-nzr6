from core.errors import DomainError

from .coverage import coverage_gaps
from .snapshots import current_id, summary


def publish(conn, snapshot_id):
    active = current_id(conn, lock=True)
    candidate = conn.execute("""
        SELECT status, base_snapshot_id FROM index_snapshots WHERE id = %s FOR UPDATE
    """, (snapshot_id,)).fetchone()
    if candidate is None:
        raise DomainError(404, "找不到待发布快照")
    if candidate["status"] != "built":
        raise DomainError(409, "仅能发布已构建的快照")
    if candidate["base_snapshot_id"] != active:
        raise DomainError(409, "现用索引已更新，请基于现用版本重新构建快照")
    gaps = coverage_gaps(conn, snapshot_id)
    if gaps:
        labels = [f"{row['bulletin_code']} {row['serial_from']}–{row['serial_through']}" for row in gaps]
        raise DomainError(409, "必配简报覆盖缺口：" + "，".join(labels))
    conn.execute("UPDATE index_snapshots SET status = 'retired' WHERE id = %s", (active,))
    conn.execute("UPDATE index_snapshots SET status = 'active' WHERE id = %s", (snapshot_id,))
    conn.execute("UPDATE active_index SET snapshot_id = %s WHERE singleton", (snapshot_id,))
    return summary(conn, snapshot_id)
