import logging
import signal
import threading
import time

from psycopg.types.json import Jsonb

from core.db import transaction
from core.errors import DomainError
from core.readiness import heartbeat
from domain.tasks import run

log = logging.getLogger(__name__)
stop = threading.Event()


def publish_heartbeat():
    while not stop.is_set():
        try:
            heartbeat()
        except Exception:
            log.exception("Cannot update heartbeat")
        stop.wait(3)


def recover_interrupted():
    """Requeue jobs a crash left running so a restarted worker can finish them.

    Evaluation commits one case at a time, so a resumed run only redoes the cases
    still pending and never re-counts a regression that was already recorded.
    """
    with transaction() as conn:
        for row in conn.execute("SELECT id FROM jobs WHERE status='running'").fetchall():
            conn.execute("UPDATE jobs SET status='queued' WHERE id=%s", (row["id"],))
            log.warning("Requeued interrupted job %s", row["id"])


def fail_job(job, error):
    with transaction() as conn:
        conn.execute(
            "UPDATE jobs SET status='failed', error=%s, completed_at=now() WHERE id=%s",
            (error, job["id"]),
        )
        if job["kind"] == "evaluate_bulletin_index":
            conn.execute(
                "UPDATE evaluation_runs SET status='failed', error=%s WHERE id=%s",
                (error, job["payload"]["run_id"]),
            )


def perform_one() -> bool:
    with transaction() as conn:
        job = conn.execute(
            "SELECT id, kind, payload FROM jobs WHERE status='queued' "
            "ORDER BY id LIMIT 1 FOR UPDATE SKIP LOCKED"
        ).fetchone()
        if job is None:
            return False
        conn.execute("UPDATE jobs SET status='running' WHERE id=%s", (job["id"],))
        conn.commit()

    try:
        if job["kind"] == "evaluate_bulletin_index":
            # Evaluation commits each case on its own; mark success afterwards.
            with transaction() as conn:
                result = run(conn, job["kind"], job["payload"])
                conn.commit()
            succeed(job["id"], result)
        else:
            # Build jobs stay atomic: build and job success share one transaction.
            with transaction() as conn:
                result = run(conn, job["kind"], job["payload"])
                conn.execute(
                    "UPDATE jobs SET status='succeeded', result=%s, completed_at=now() WHERE id=%s",
                    (Jsonb(result), job["id"]),
                )
        return True
    except DomainError as exc:
        fail_job(job, exc.detail)
    except Exception:
        log.exception("Job %s failed", job["id"])
        fail_job(job, "Internal calculation error")
    return True


def succeed(job_id, result):
    with transaction() as conn:
        conn.execute(
            "UPDATE jobs SET status='succeeded', result=%s, completed_at=now() WHERE id=%s",
            (Jsonb(result), job_id),
        )


def main():
    signal.signal(signal.SIGTERM, lambda *_: stop.set())
    signal.signal(signal.SIGINT, lambda *_: stop.set())
    logging.basicConfig(level=logging.INFO)
    with transaction() as conn:
        conn.execute("SELECT 1 FROM jobs LIMIT 1")
    recover_interrupted()
    threading.Thread(target=publish_heartbeat, daemon=True).start()
    while not stop.is_set():
        try:
            if not perform_one():
                stop.wait(0.25)
        except Exception:
            log.exception("Worker could not transact")
            time.sleep(1)


if __name__ == "__main__":
    main()
