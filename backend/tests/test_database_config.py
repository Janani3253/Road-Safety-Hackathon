import unittest
from importlib.util import find_spec

from sqlalchemy import create_engine
from sqlalchemy.orm import Session

from app.core.config import Settings


class DatabaseConfigTests(unittest.TestCase):
    def test_database_url_is_secret_and_uses_psycopg(self) -> None:
        settings = Settings(
            _env_file=None,
            database_url="postgresql+psycopg://test-user:test-password@localhost/test-db",
        )

        self.assertEqual(
            str(settings.database_url),
            "**********",
        )
        self.assertTrue(
            settings.sqlalchemy_database_url.startswith("postgresql+psycopg://")
        )

    def test_postgresql_engine_and_session_can_be_created_with_ssl(self) -> None:
        if find_spec("psycopg") is None:
            self.skipTest("Install requirements.txt to test the psycopg engine")
        settings = Settings(
            _env_file=None,
            database_url="postgresql+psycopg://test-user:test-password@localhost/test-db",
        )
        try:
            engine = create_engine(
                settings.sqlalchemy_database_url,
                connect_args={"sslmode": "require"},
            )
        except ImportError:
            self.skipTest("Install psycopg[binary] to test PostgreSQL engine creation")
        try:
            self.assertEqual(engine.dialect.name, "postgresql")
            self.assertEqual(engine.dialect.driver, "psycopg")
            with Session(bind=engine) as session:
                self.assertEqual(session.get_bind(), engine)
        finally:
            engine.dispose()


if __name__ == "__main__":
    unittest.main()
