
import unittest
from uuid import uuid4

from sqlalchemy import text
from sqlalchemy.exc import DBAPIError

from db_setup import (
    test_engine,
    verify_test_database,
)


class TestPostgreSQLLocking(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        verify_test_database()

        if test_engine.dialect.name != "postgresql":
            raise RuntimeError(
                "These tests require PostgreSQL."
            )

    def test_row_lock_blocks_second_transaction(self):
        table = f"s06_lock_probe_{uuid4().hex}"

        # Create a committed synthetic test fixture.
        with test_engine.begin() as connection:
            connection.execute(
                text(f"""
                    CREATE TABLE public.{table} (
                        id INTEGER PRIMARY KEY,
                        version INTEGER NOT NULL
                    )
                """)
            )

            connection.execute(
                text(f"""
                    INSERT INTO public.{table}
                    (id, version)
                    VALUES (1, 1)
                """)
            )

        try:
            with test_engine.connect() as connection_a:
                with test_engine.connect() as connection_b:

                    transaction_a = connection_a.begin()
                    transaction_b = connection_b.begin()

                    try:
                        # Verify independent PostgreSQL connections.
                        pid_a = connection_a.execute(
                            text("SELECT pg_backend_pid()")
                        ).scalar_one()

                        pid_b = connection_b.execute(
                            text("SELECT pg_backend_pid()")
                        ).scalar_one()

                        self.assertNotEqual(pid_a, pid_b)

                        # Transaction A acquires the row lock.
                        version_a = connection_a.execute(
                            text(f"""
                                SELECT version
                                FROM public.{table}
                                WHERE id = 1
                                FOR UPDATE
                            """)
                        ).scalar_one()

                        self.assertEqual(version_a, 1)

                        # Transaction B must not acquire the lock.
                        with self.assertRaises(DBAPIError) as error:
                            connection_b.execute(
                                text(f"""
                                    SELECT version
                                    FROM public.{table}
                                    WHERE id = 1
                                    FOR UPDATE NOWAIT
                                """)
                            )

                        original_error = error.exception.orig

                        sqlstate = (
                            getattr(original_error, "sqlstate", None)
                            or getattr(original_error, "pgcode", None)
                        )

                        self.assertEqual(sqlstate, "55P03")

                        transaction_b.rollback()

                        # Transaction A commits the new version.
                        connection_a.execute(
                            text(f"""
                                UPDATE public.{table}
                                SET version = 2
                                WHERE id = 1
                            """)
                        )

                        transaction_a.commit()

                        # Transaction B can now acquire the lock.
                        with connection_b.begin():
                            version_b = connection_b.execute(
                                text(f"""
                                    SELECT version
                                    FROM public.{table}
                                    WHERE id = 1
                                    FOR UPDATE NOWAIT
                                """)
                            ).scalar_one()

                            self.assertEqual(version_b, 2)

                    finally:
                        if transaction_a.is_active:
                            transaction_a.rollback()

                        if transaction_b.is_active:
                            transaction_b.rollback()

        finally:
            # Remove only this test's synthetic fixture.
            with test_engine.begin() as connection:
                connection.execute(
                    text(f"DROP TABLE IF EXISTS public.{table}")
                )


if __name__ == "__main__":
    unittest.main()
