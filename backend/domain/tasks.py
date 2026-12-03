from core.errors import DomainError

from .indexing import build


def run(conn, kind, payload):
    if kind != "build_bulletin_index":
        raise DomainError(422, f"不支持的任务类型 {kind}")
    return build(conn, payload["snapshot_id"])
