from core.errors import DomainError

from .evaluation_tasks import evaluate
from .indexing import build


def run(conn, kind, payload):
    if kind == "build_bulletin_index":
        return build(conn, payload["snapshot_id"])
    if kind == "evaluate_bulletin_index":
        return evaluate(conn, payload["run_id"])
    raise DomainError(422, f"不支持的任务类型 {kind}")
