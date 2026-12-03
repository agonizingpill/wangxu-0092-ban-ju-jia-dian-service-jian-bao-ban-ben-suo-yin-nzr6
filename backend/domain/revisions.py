from core.errors import DomainError

from .catalog import serial_bounds
from .tokenizer import tokenize


def list_revisions(conn, code):
    if conn.execute("SELECT 1 FROM service_bulletins WHERE code = %s", (code,)).fetchone() is None:
        raise DomainError(404, "找不到服务简报")
    return conn.execute("""
        SELECT * FROM bulletin_revisions WHERE bulletin_code = %s ORDER BY revision DESC
    """, (code,)).fetchall()


def append_revision(conn, code, change):
    bulletin = conn.execute("""
        SELECT model_code FROM service_bulletins WHERE code = %s FOR UPDATE
    """, (code,)).fetchone()
    if bulletin is None:
        raise DomainError(404, "找不到服务简报")
    lower, upper = serial_bounds(conn, bulletin["model_code"])
    if change.serial_from < lower or change.serial_through > upper:
        raise DomainError(422, f"修订覆盖范围需位于型号登记区间 {lower}–{upper}")
    if not tokenize(change.title) and not tokenize(change.body):
        raise DomainError(422, "标题和内容中至少需要一个可检索词项")
    previous = conn.execute("""
        SELECT id, revision FROM bulletin_revisions WHERE bulletin_code = %s
        ORDER BY revision DESC LIMIT 1
    """, (code,)).fetchone()
    return conn.execute("""
        INSERT INTO bulletin_revisions
            (bulletin_code, revision, serial_from, serial_through, title, body, source_file, supersedes_id)
        VALUES (%s, %s, %s, %s, %s, %s, %s, %s) RETURNING *
    """, (code, previous["revision"] + 1 if previous else 1, change.serial_from,
          change.serial_through, change.title, change.body, change.source_file,
          previous["id"] if previous else None)).fetchone()
