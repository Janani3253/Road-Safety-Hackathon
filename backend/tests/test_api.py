import unittest
import os
from unittest.mock import patch
import jwt

from fastapi.testclient import TestClient
from starlette.websockets import WebSocketDisconnect
from sqlalchemy import BigInteger, create_engine, event
from sqlalchemy.ext.compiler import compiles
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

import app.models  # noqa: F401
from app.main import api_app, app
from app.core.config import get_settings
from app.core.auth import get_current_user
from app.database.session import Base, get_db
from app.models.user import User


@compiles(BigInteger, "sqlite")
def compile_bigint_for_sqlite(type_, compiler, **kwargs):
    return "INTEGER"


class ApiTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        os.environ["JWT_SECRET"] = "phase6-test-secret-not-for-production"
        get_settings.cache_clear()
        cls.engine = create_engine(
            "sqlite://",
            connect_args={"check_same_thread": False},
            poolclass=StaticPool,
        )

        @event.listens_for(cls.engine, "connect")
        def enable_foreign_keys(connection, _record):
            cursor = connection.cursor()
            cursor.execute("PRAGMA foreign_keys=ON")
            cursor.close()

        Base.metadata.create_all(cls.engine)
        cls.session_factory = sessionmaker(bind=cls.engine)

        def override_get_db():
            with cls.session_factory() as db:
                yield db

        api_app.dependency_overrides[get_db] = override_get_db
        api_app.dependency_overrides[get_current_user] = lambda: User(
            id=1,
            full_name="Test Admin",
            email="admin@example.com",
            password_hash="unused",
            role="admin",
            is_active=True,
        )
        with cls.session_factory() as db:
            db.add(
                User(
                    id=1,
                    full_name="Test Admin",
                    email="admin@example.com",
                    password_hash="unused",
                    role="admin",
                    is_active=True,
                )
            )
            db.commit()
        cls.client = TestClient(app)

    @classmethod
    def tearDownClass(cls) -> None:
        cls.client.close()
        api_app.dependency_overrides.pop(get_current_user, None)
        api_app.dependency_overrides.pop(get_db, None)
        Base.metadata.drop_all(cls.engine)
        cls.engine.dispose()

    def test_health_check(self) -> None:
        response = self.client.get("/health")

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json(), {"status": "ok"})

    def test_incident_list_is_empty_without_records(self) -> None:
        with patch("app.routers.incidents.list_incidents", return_value=([], 0)):
            response = self.client.get(
                "/api/v1/incidents",
                headers={"authorization": "Bearer test-token"},
            )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["items"], [])
        self.assertEqual(response.json()["total"], 0)

    def test_swagger_documentation_is_available(self) -> None:
        response = self.client.get("/docs")

        self.assertEqual(response.status_code, 200)

    def test_dashboard_registration_preflight_allows_configured_origins(self) -> None:
        for origin in (
            "http://localhost:54092",
            "http://localhost:5173",
            "http://127.0.0.1:5173",
        ):
            with self.subTest(origin=origin):
                response = self.client.options(
                    "/api/v1/auth/register",
                    headers={
                        "Origin": origin,
                        "Access-Control-Request-Method": "POST",
                        "Access-Control-Request-Headers": "authorization,content-type",
                    },
                )

                self.assertEqual(response.status_code, 200)
                self.assertEqual(
                    response.headers["access-control-allow-origin"],
                    origin,
                )
                self.assertEqual(
                    response.headers["access-control-allow-credentials"],
                    "true",
                )
                allowed_methods = response.headers[
                    "access-control-allow-methods"
                ].upper()
                self.assertIn("POST", allowed_methods)
                allowed_headers = response.headers[
                    "access-control-allow-headers"
                ].lower()
                self.assertIn("authorization", allowed_headers)
                self.assertIn("content-type", allowed_headers)
                self.assertNotEqual(
                    response.headers["access-control-allow-origin"],
                    "*",
                )

    def test_registration_post_validation_response_includes_cors_headers(self) -> None:
        response = self.client.post(
            "/api/v1/auth/register",
            headers={
                "Origin": "http://localhost:54092",
                "Content-Type": "application/json",
            },
            content="{}",
        )

        self.assertEqual(response.status_code, 422)
        self.assertEqual(
            response.headers["access-control-allow-origin"],
            "http://localhost:54092",
        )
        self.assertTrue(response.headers["content-type"].startswith("application/json"))

    def test_unhandled_error_response_keeps_dashboard_cors_headers(self) -> None:
        with patch("app.routers.status.get_engine", side_effect=KeyError("test")):
            response = TestClient(app, raise_server_exceptions=False).get(
                "/api/v1/status",
                headers={"origin": "http://localhost:54092"},
            )

        self.assertEqual(response.status_code, 500)
        self.assertEqual(
            response.headers["access-control-allow-origin"],
            "http://localhost:54092",
        )

    def test_database_status_reports_unavailable_when_connection_fails(self) -> None:
        with patch(
            "app.routers.status.get_engine",
            side_effect=RuntimeError("database configuration unavailable"),
        ):
            response = self.client.get("/api/v1/status")

        self.assertEqual(response.status_code, 503)
        self.assertIn("PostgreSQL", response.json()["detail"])

    def test_websocket_accepts_and_echoes_text(self) -> None:
        settings = get_settings()
        token = jwt.encode(
            {"sub": "1", "role": "admin", "exp": 4102444800},
            settings.jwt_secret_value,
            algorithm=settings.jwt_algorithm,
        )
        with self.client.websocket_connect(
            "/api/v1/ws",
            subprotocols=[f"bearer.{token}"],
        ) as websocket:
            websocket.send_text("connection-test")
            self.assertEqual(websocket.receive_text(), "connection-test")

    def test_websocket_rejects_query_string_tokens(self) -> None:
        settings = get_settings()
        token = jwt.encode(
            {"sub": "1", "role": "admin", "exp": 4102444800},
            settings.jwt_secret_value,
            algorithm=settings.jwt_algorithm,
        )
        with self.assertRaises(WebSocketDisconnect):
            with self.client.websocket_connect(f"/api/v1/ws?token={token}"):
                pass

    def test_websocket_rejects_expired_tokens(self) -> None:
        settings = get_settings()
        token = jwt.encode(
            {"sub": "1", "role": "admin", "exp": 1},
            settings.jwt_secret_value,
            algorithm=settings.jwt_algorithm,
        )
        with self.assertRaises(WebSocketDisconnect):
            with self.client.websocket_connect(
                "/api/v1/ws",
                subprotocols=[f"bearer.{token}"],
            ):
                pass

    def test_websocket_rejects_tokens_with_stale_roles(self) -> None:
        settings = get_settings()
        token = jwt.encode(
            {"sub": "1", "role": "operator", "exp": 4102444800},
            settings.jwt_secret_value,
            algorithm=settings.jwt_algorithm,
        )
        with self.assertRaises(WebSocketDisconnect):
            with self.client.websocket_connect(
                "/api/v1/ws",
                subprotocols=[f"bearer.{token}"],
            ):
                pass


if __name__ == "__main__":
    unittest.main()

