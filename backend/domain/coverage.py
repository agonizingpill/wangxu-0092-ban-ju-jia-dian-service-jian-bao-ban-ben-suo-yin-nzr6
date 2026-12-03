from .snapshots import selected_revisions, summary


def coverage_gaps(conn, snapshot_id):
    rows = conn.execute("""
        SELECT b.code AS bulletin_code, b.model_code, m.serial_floor, m.serial_ceiling,
               r.serial_from, r.serial_through
        FROM service_bulletins b
        JOIN appliance_models m ON m.code = b.model_code
        LEFT JOIN snapshot_documents d ON d.snapshot_id = %s AND d.bulletin_code = b.code
        LEFT JOIN bulletin_revisions r ON r.id = d.revision_id
        WHERE b.required ORDER BY b.code
    """, (snapshot_id,)).fetchall()
    gaps = []
    for row in rows:
        interval = row["serial_from"], row["serial_through"]
        start, end = row["serial_floor"], row["serial_ceiling"]
        if interval[0] is None:
            missing = [(start, end)]
        else:
            missing = [(start, interval[0] - 1), (interval[1] + 1, end)]
        gaps.extend({
            "model_code": row["model_code"], "bulletin_code": row["bulletin_code"],
            "serial_from": first, "serial_through": last,
        } for first, last in missing if first <= last)
    return gaps


def review(conn, snapshot_id):
    return {
        **summary(conn, snapshot_id), "coverage_gaps": coverage_gaps(conn, snapshot_id),
        "documents": selected_revisions(conn, snapshot_id),
    }
