from .indexing import build
from .publishing import publish
from .snapshots import create_snapshot


def seed(conn):
    with conn.cursor() as cursor:
        cursor.executemany("""
            INSERT INTO appliance_models (code, display_name, serial_floor, serial_ceiling)
            VALUES (%s, %s, %s, %s) ON CONFLICT (code) DO NOTHING
        """, [("QX-17", "轻栖台面清洁机", 1000, 2999), ("JF-04", "简风展示机", 4100, 4499)])
        cursor.executemany("""
            INSERT INTO service_bulletins (code, model_code, required) VALUES (%s, %s, %s)
            ON CONFLICT (code) DO NOTHING
        """, [("QX-KIT", "QX-17", True), ("QX-BOX", "QX-17", False), ("JF-LABEL", "JF-04", True)])
        cursor.executemany("""
            INSERT INTO bulletin_revisions
                (bulletin_code, revision, serial_from, serial_through, title, body, source_file)
            VALUES (%s, 1, %s, %s, %s, %s, %s) ON CONFLICT (bulletin_code, revision) DO NOTHING
        """, [
            ("QX-KIT", 1000, 2999, "套件标签位置", "旧工单仍使用青标套件索引，代码 KIT12。",
             "QX-KIT-r1.pdf"),
            ("QX-BOX", 1700, 2400, "套件外箱贴签", "机型存在两种外箱编号，使用青标签注明批次。",
             "QX-BOX-r1.pdf"),
            ("JF-LABEL", 4100, 4499, "门店陈列标签", "陈列标签的样机编号放在包装清单。",
             "JF-LABEL-r1.pdf"),
        ])
    existing = conn.execute("SELECT 1 FROM index_snapshots WHERE label = '2026-11 基线'").fetchone()
    if not existing:
        ids = [row["id"] for row in conn.execute("""
            SELECT id FROM bulletin_revisions
            WHERE revision = 1 AND bulletin_code IN ('QX-KIT', 'QX-BOX', 'JF-LABEL')
        """)]
        initial = create_snapshot(conn, "2026-11 基线", ids)
        build(conn, initial)
        publish(conn, initial)
