import unittest
import os
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime

import jwt
from fastapi.testclient import TestClient
from sqlalchemy import BigInteger, create_engine, select
from sqlalchemy.ext.compiler import compiles
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

import app.models  # noqa: F401
import app.main as main_module
from app.core.auth import get_current_user, hash_password
from app.core.config import get_settings
from app.database.session import Base, get_db
from app.main import api_app, app
from app.models.user import User


@compiles(BigInteger, "sqlite")
def compile_bigint_for_sqlite(type_, compiler, **kwargs):
    return "INTEGER"


class Phase6AuthTests(unittest.TestCase):
    def setUp(self) -> None:
        self.previous_bootstrap_key = os.environ.get("ADMIN_BOOTSTRAP_KEY")
        self.bootstrap_key = "phase6-test-bootstrap-key-not-for-production-32"
        os.environ["ADMIN_BOOTSTRAP_KEY"] = self.bootstrap_key
        os.environ["JWT_SECRET"] = "phase6-test-secret-not-for-production"
        get_settings.cache_clear()
        self.previous_worker_database_url = main_module.settings.database_url
        main_module.settings.database_url = None
        self.engine = create_engine(
            "sqlite://",
            connect_args={"check_same_thread": False},
            poolclass=StaticPool,
        )
        Base.metadata.create_all(self.engine)
        self.session_factory = sessionmaker(bind=self.engine)

        def override_get_db():
            with self.session_factory() as db:
                yield db

        api_app.dependency_overrides[get_db] = override_get_db
        self.client = TestClient(app)

    def tearDown(self) -> None:
        self.client.close()
        api_app.dependency_overrides.pop(get_db, None)
        api_app.dependency_overrides.pop(get_current_user, None)
        Base.metadata.drop_all(self.engine)
        self.engine.dispose()
        main_module.settings.database_url = self.previous_worker_database_url
        if self.previous_bootstrap_key is None:
            os.environ.pop("ADMIN_BOOTSTRAP_KEY", None)
        else:
            os.environ["ADMIN_BOOTSTRAP_KEY"] = self.previous_bootstrap_key
        get_settings.cache_clear()

    def bootstrap_admin(
        self,
        *,
        key: str | None = None,
        email: str = "first-admin@example.com",
        password: str = "StrongAdminPass1!",
    ):
        return self.client.post(
            "/api/v1/auth/bootstrap-admin",
            headers={
                "X-Admin-Bootstrap-Key": (
                    self.bootstrap_key if key is None else key
                )
            },
            json={
                "full_name": "First Administrator",
                "email": email,
                "password": password,
            },
        )

    def create_user(self, role: str = "operator") -> tuple[User, str]:
        with self.session_factory() as db:
            user = User(
                full_name="Test User",
                email=f"{role}-{datetime.now(UTC).microsecond}@example.com",
                password_hash=hash_password("StrongPass1!"),
                role=role,
                is_active=True,
            )
            db.add(user)
            db.commit()
            db.refresh(user)
            return user, "StrongPass1!"

    def test_registration_login_me_and_logout(self) -> None:
        registered = self.client.post(
            "/api/v1/auth/register",
            headers={"Origin": "http://localhost:54092"},
            json={
                "full_name": "Phase Six User",
                "phone_number": "+14155552671",
                "email": "phase6@example.com",
                "password": "StrongPass1!",
                "emergency_contact_name": "Emergency Contact",
                "emergency_contact_phone": "+14155552672",
                "emergency_contact_consent": True,
                "role": "admin",
            },
        )
        self.assertEqual(registered.status_code, 201, registered.text)
        self.assertEqual(
            registered.headers["access-control-allow-origin"],
            "http://localhost:54092",
        )
        self.assertTrue(
            registered.headers["content-type"].startswith("application/json")
        )
        self.assertEqual(registered.json()["role"], "operator")
        self.assertNotIn("password", registered.json())
        self.assertNotIn("password_hash", registered.json())
        self.assertNotIn("phone_number", registered.json())
        with self.session_factory() as db:
            user = db.scalar(select(User).where(User.email == "phase6@example.com"))
            self.assertIsNotNone(user)
            self.assertEqual(user.phone_number, "+14155552671")
            self.assertEqual(user.emergency_contact_name, "Emergency Contact")
            self.assertEqual(user.emergency_contact_phone, "+14155552672")
            self.assertTrue(user.emergency_contact_consent)
        login = self.client.post(
            "/api/v1/auth/login",
            headers={"Origin": "http://localhost:54092"},
            json={
                "email": "phase6@example.com",
                "password": "StrongPass1!",
            },
        )
        self.assertEqual(login.status_code, 200, login.text)
        self.assertEqual(
            login.headers["access-control-allow-origin"],
            "http://localhost:54092",
        )
        token = login.json()["access_token"]
        headers = {"authorization": f"Bearer {token}"}
        me = self.client.get("/api/v1/auth/me", headers=headers)
        self.assertEqual(me.status_code, 200)
        logout = self.client.post("/api/v1/auth/logout", headers=headers)
        self.assertIn(logout.status_code, {200, 204})

    def test_invalid_password_is_rejected(self) -> None:
        password = "weak"
        response = self.client.post(
            "/api/v1/auth/register",
            json={
                "full_name": "Weak Password",
                "phone_number": "+14155552671",
                "email": "weak@example.com",
                "password": password,
                "emergency_contact_name": "Emergency Contact",
                "emergency_contact_phone": "+14155552672",
            },
        )
        self.assertEqual(response.status_code, 422)
        self.assertNotIn(password, response.text)

    def test_password_over_bcrypt_limit_is_rejected_without_truncation(self) -> None:
        response = self.client.post(
            "/api/v1/auth/register",
            json={
                "full_name": "Long Password",
                "phone_number": "+14155552671",
                "email": "long-password@example.com",
                "password": "StrongPass1!" + ("x" * 64),
                "emergency_contact_name": "Emergency Contact",
                "emergency_contact_phone": "+14155552672",
            },
        )
        self.assertEqual(response.status_code, 422)

    def test_registration_rejects_invalid_contact_phone(self) -> None:
        response = self.client.post(
            "/api/v1/auth/register",
            json={
                "full_name": "Invalid Contact",
                "phone_number": "555-123",
                "email": "invalid-contact@example.com",
                "password": "StrongPass1!",
                "emergency_contact_name": "Emergency Contact",
                "emergency_contact_phone": "+14155552672",
            },
        )
        self.assertEqual(response.status_code, 422)

    def test_registration_rejects_invalid_emergency_contact_phone(self) -> None:
        response = self.client.post(
            "/api/v1/auth/register",
            json={
                "full_name": "Invalid Emergency Contact",
                "phone_number": "+14155552671",
                "email": "invalid-emergency-contact@example.com",
                "password": "StrongPass1!",
                "emergency_contact_name": "Emergency Contact",
                "emergency_contact_phone": "not-a-phone",
            },
        )
        self.assertEqual(response.status_code, 422)

    def test_invalid_jwt_is_rejected(self) -> None:
        response = self.client.get(
            "/api/v1/incidents",
            headers={"authorization": "Bearer invalid.token.value"},
        )
        self.assertEqual(response.status_code, 401)

    def test_expired_jwt_is_rejected(self) -> None:
        token = jwt.encode(
            {"sub": "1", "role": "admin", "exp": 1},
            get_settings().jwt_secret_value,
            algorithm=get_settings().jwt_algorithm,
        )
        response = self.client.get(
            "/api/v1/incidents",
            headers={"authorization": f"Bearer {token}"},
        )
        self.assertEqual(response.status_code, 401)

    def test_jwt_with_stale_role_is_rejected(self) -> None:
        user, _ = self.create_user("operator")
        with self.session_factory() as db:
            db_user = db.get(User, user.id)
            db_user.role = "dispatcher"
            db.commit()
        token = jwt.encode(
            {
                "sub": str(user.id),
                "role": "operator",
                "exp": 4102444800,
            },
            get_settings().jwt_secret_value,
            algorithm=get_settings().jwt_algorithm,
        )

        response = self.client.get(
            "/api/v1/auth/me",
            headers={"authorization": f"Bearer {token}"},
        )

        self.assertEqual(response.status_code, 401)

    def test_operator_cannot_assign_or_coordinate(self) -> None:
        user, password = self.create_user("operator")
        login = self.client.post(
            "/api/v1/auth/login",
            json={"email": user.email, "password": password},
        )
        token = login.json()["access_token"]
        headers = {"authorization": f"Bearer {token}"}
        self.assertEqual(
            self.client.get(
                "/api/v1/hospitals/applications",
                headers=headers,
            ).status_code,
            403,
        )
        response = self.client.post(
            "/api/v1/incidents/1/ambulance-assignments",
            headers=headers,
            json={"ambulance_id": 1, "approved_by_user_id": user.id},
        )
        self.assertEqual(response.status_code, 403)

    def test_bootstrap_creates_admin_that_can_login_and_access_admin_route(self) -> None:
        response = self.bootstrap_admin()

        self.assertEqual(response.status_code, 201, response.text)
        body = response.json()
        self.assertEqual(body["role"], "admin")
        self.assertTrue(body["is_active"])
        self.assertNotIn("password", body)
        self.assertNotIn("password_hash", body)
        self.assertNotIn("access_token", body)
        self.assertNotIn("StrongAdminPass1!", response.text)

        login = self.client.post(
            "/api/v1/auth/login",
            json={
                "email": "first-admin@example.com",
                "password": "StrongAdminPass1!",
            },
        )
        self.assertEqual(login.status_code, 200, login.text)
        token = login.json()["access_token"]
        admin_headers = {"authorization": f"Bearer {token}"}
        me = self.client.get("/api/v1/auth/me", headers=admin_headers)
        self.assertEqual(me.status_code, 200, me.text)
        self.assertEqual(me.json()["role"], "admin")
        self.assertEqual(
            self.client.get(
                "/api/v1/hospitals/applications",
                headers=admin_headers,
            ).status_code,
            200,
        )

        with self.session_factory() as db:
            admins = db.scalars(
                select(User).where(User.role == "admin", User.is_active.is_(True))
            ).all()
            self.assertEqual(len(admins), 1)
            self.assertNotEqual(admins[0].password_hash, "StrongAdminPass1!")

    def test_bootstrap_rejects_invalid_key(self) -> None:
        response = self.bootstrap_admin(key="incorrect-bootstrap-key")

        self.assertEqual(response.status_code, 403)
        self.assertNotIn("incorrect-bootstrap-key", response.text)
        self.assertNotIn("StrongAdminPass1!", response.text)
        with self.session_factory() as db:
            self.assertEqual(
                db.scalar(select(User.id).where(User.role == "admin")),
                None,
            )

    def test_bootstrap_rejects_weak_password_without_echoing_it(self) -> None:
        password = "weak"
        response = self.bootstrap_admin(password=password)

        self.assertEqual(response.status_code, 422)
        self.assertNotIn(password, response.text)
        self.assertNotIn(self.bootstrap_key, response.text)

    def test_bootstrap_rejects_invalid_email_without_echoing_password(self) -> None:
        password = "StrongAdminPass1!"
        response = self.bootstrap_admin(email="not-an-email", password=password)

        self.assertEqual(response.status_code, 422)
        self.assertNotIn(password, response.text)

    def test_bootstrap_is_disabled_when_environment_key_is_unset(self) -> None:
        os.environ.pop("ADMIN_BOOTSTRAP_KEY", None)
        get_settings.cache_clear()
        try:
            response = self.bootstrap_admin()
        finally:
            os.environ["ADMIN_BOOTSTRAP_KEY"] = self.bootstrap_key
            get_settings.cache_clear()

        self.assertEqual(response.status_code, 404)
        with self.session_factory() as db:
            self.assertEqual(
                db.scalar(select(User.id).where(User.role == "admin")),
                None,
            )

    def test_bootstrap_rejects_when_an_active_admin_exists(self) -> None:
        self.create_user("admin")

        response = self.bootstrap_admin(email="second-admin@example.com")

        self.assertEqual(response.status_code, 409)
        with self.session_factory() as db:
            admins = db.scalars(select(User).where(User.role == "admin")).all()
            self.assertEqual(len(admins), 1)

    def test_bootstrap_does_not_promote_an_existing_user(self) -> None:
        existing, _ = self.create_user("operator")

        response = self.bootstrap_admin(email=existing.email)

        self.assertEqual(response.status_code, 409)
        with self.session_factory() as db:
            stored_user = db.get(User, existing.id)
            self.assertIsNotNone(stored_user)
            self.assertEqual(stored_user.role, "operator")

    def test_concurrent_bootstrap_requests_create_only_one_admin(self) -> None:
        with ThreadPoolExecutor(max_workers=2) as executor:
            responses = list(
                executor.map(
                    lambda email: self.bootstrap_admin(email=email),
                    ("concurrent-one@example.com", "concurrent-two@example.com"),
                )
            )

        self.assertEqual(
            sorted(response.status_code for response in responses),
            [201, 409],
        )
        with self.session_factory() as db:
            admins = db.scalars(
                select(User).where(User.role == "admin", User.is_active.is_(True))
            ).all()
            self.assertEqual(len(admins), 1)

    def test_operator_can_access_only_incidents_they_reported(self) -> None:
        owner, owner_password = self.create_user()
        other_operator, other_password = self.create_user()

        def login(user: User, password: str) -> dict[str, str]:
            response = self.client.post(
                "/api/v1/auth/login",
                json={"email": user.email, "password": password},
            )
            self.assertEqual(response.status_code, 200, response.text)
            return {"authorization": f"Bearer {response.json()['access_token']}"}

        owner_headers = login(owner, owner_password)
        other_headers = login(other_operator, other_password)
        incident = self.client.post(
            "/api/v1/incidents",
            headers=owner_headers,
            json={
                "latitude": 12.9716,
                "longitude": 77.5946,
                "detection_source": "mobile_sensor",
            },
        )
        self.assertEqual(incident.status_code, 201, incident.text)
        incident_id = incident.json()["id"]

        self.assertEqual(
            self.client.get(
                f"/api/v1/incidents/{incident_id}",
                headers=owner_headers,
            ).status_code,
            200,
        )
        self.assertEqual(
            self.client.get(
                f"/api/v1/incidents/{incident_id}",
                headers=other_headers,
            ).status_code,
            404,
        )
        self.assertEqual(
            self.client.post(
                f"/api/v1/incidents/{incident_id}/confirm",
                headers=other_headers,
            ).status_code,
            404,
        )
        self.assertEqual(
            self.client.get(
                f"/api/v1/incidents/{incident_id}/assessments",
                headers=other_headers,
            ).status_code,
            404,
        )
        self.assertEqual(
            self.client.get(
                f"/api/v1/incidents/{incident_id}/rescue-recommendations",
                headers=other_headers,
            ).status_code,
            404,
        )
        self.assertEqual(
            self.client.get(
                "/api/v1/incidents",
                headers=owner_headers,
            ).status_code,
            403,
        )
        self.assertEqual(
            self.client.post(
                f"/api/v1/incidents/{incident_id}/confirm",
                headers=owner_headers,
            ).status_code,
            200,
        )

    def test_jwt_contains_role_and_expiry(self) -> None:
        user, password = self.create_user("dispatcher")
        login = self.client.post(
            "/api/v1/auth/login",
            json={"email": user.email, "password": password},
        )
        token = login.json()["access_token"]
        settings = get_settings()
        payload = jwt.decode(
            token,
            settings.jwt_secret_value,
            algorithms=[settings.jwt_algorithm],
        )
        self.assertEqual(payload["role"], "dispatcher")
        self.assertIn("exp", payload)

