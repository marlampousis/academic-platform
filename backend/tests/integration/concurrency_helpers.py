
from concurrent.futures import ThreadPoolExecutor
from threading import Event
from time import monotonic, sleep

from sqlalchemy import text

from db_setup import (
    TestSessionLocal,
    verify_test_database,
)


def configure_transaction(db):
    """Bound database waits during concurrency tests."""

    db.execute(
        text("SET LOCAL lock_timeout = '10s'")
    )

    db.execute(
        text("SET LOCAL statement_timeout = '15s'")
    )

    return db.execute(
        text("SELECT pg_backend_pid()")
    ).scalar_one()


def wait_until_blocked(
    db,
    *,
    blocked_pid,
    blocking_pid,
    timeout=5,
):
    """Verify that PostgreSQL reports actual contention."""

    deadline = monotonic() + timeout

    while monotonic() < deadline:
        blockers = db.execute(
            text(
                "SELECT pg_blocking_pids(:pid)"
            ),
            {"pid": blocked_pid},
        ).scalar_one()

        if blocking_pid in blockers:
            return

        sleep(0.05)

    raise AssertionError(
        f"Connection {blocked_pid} was not blocked "
        f"by connection {blocking_pid}."
    )


def run_contended_operations(
    *,
    acquire_first_lock,
    first_operation,
    second_operation,
):
    """
    Run two operations using independent PostgreSQL
    sessions and verify that the second operation
    waits for the first transaction.

    The first operation must commit or roll back.
    """

    verify_test_database()

    first_locked = Event()
    second_ready = Event()
    allow_first_to_finish = Event()

    connection_ids = {}

    def first_worker():
        with TestSessionLocal() as db:
            try:
                connection_ids["first"] = (
                    configure_transaction(db)
                )

                acquire_first_lock(db)

                first_locked.set()

                if not allow_first_to_finish.wait(12):
                    raise TimeoutError(
                        "First transaction timed out"
                    )

                return first_operation(db)

            except Exception:
                db.rollback()
                raise

    def second_worker():
        if not first_locked.wait(12):
            raise TimeoutError(
                "First transaction did not acquire lock"
            )

        with TestSessionLocal() as db:
            try:
                connection_ids["second"] = (
                    configure_transaction(db)
                )

                second_ready.set()

                return second_operation(db)

            except Exception:
                db.rollback()
                raise

    with ThreadPoolExecutor(max_workers=2) as executor:
        first_future = executor.submit(first_worker)
        second_future = executor.submit(second_worker)

        try:
            if not first_locked.wait(6):
                raise TimeoutError(
                    "First lock was not acquired"
                )

            if not second_ready.wait(6):
                raise TimeoutError(
                    "Second transaction did not start"
                )

            if (
                connection_ids["first"]
                == connection_ids["second"]
            ):
                raise AssertionError(
                    "Transactions share a connection"
                )

            with TestSessionLocal() as observer:
                configure_transaction(observer)

                wait_until_blocked(
                    observer,
                    blocked_pid=connection_ids["second"],
                    blocking_pid=connection_ids["first"],
                )

        finally:
            allow_first_to_finish.set()

        return (
            first_future.result(timeout=20),
            second_future.result(timeout=20),
        )
