import secrets
from contextlib import contextmanager
from threading import Lock
from typing import Generator

from fastapi import APIRouter, Depends, Header, HTTPException, status
from pydantic import SecretStr
from sqlalchemy import func, select, text
from sqlalchemy.orm import Session

from app.core.auth import (
    create_access_token,
    get_current_user,
    hash_password,
    verify_password,
)
from app.core.config import get_settings
from app.database.session import get_db
from app.models.user import User
from app.models.hospital import Hospital
from app.schemas.auth import (
    AdminBootstrapCreate,
    TokenResponse,
    UserLogin,
    UserRead,
    UserRegister,
)
from app.services.persistence import PersistenceConflict, commit_session


router = APIRouter(prefix="/auth", tags=["authentication"])
_ADMIN_BOOTSTRAP_LOCK_ID = 0x52534350554C
_NON_POSTGRES_BOOTSTRAP_LOCK = Lock()


@contextmanager
def _admin_bootstrap_lock(db: Session) -> Generator[None, None, None]:
    if db.get_bind().dialect.name == "postgresql":
        db.execute(
            text("SELECT pg_advisory_xact_lock(:lock_id)"),
            {"lock_id": _ADMIN_BOOTSTRAP_LOCK_ID},
        )
        yield
        return

    with _NON_POSTGRES_BOOTSTRAP_LOCK:
        yield


@router.post("/register", response_model=UserRead, status_code=status.HTTP_201_CREATED)
def register(payload: UserRegister, db: Session = Depends(get_db)) -> UserRead:
    existing = db.scalar(select(User).where(User.email == str(payload.email)))
    if existing is not None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="An account already exists for this email",
        )
    user = User(
        full_name=payload.full_name,
        email=str(payload.email),
        phone_number=payload.phone_number,
        emergency_contact_name=payload.emergency_contact_name,
        emergency_contact_relationship=payload.emergency_contact_relationship,
        emergency_contact_phone=payload.emergency_contact_phone,
        emergency_contact_consent=payload.emergency_contact_consent,
        password_hash=hash_password(payload.password),
        role="operator",
        is_active=True,
    )
    db.add(user)
    try:
        commit_session(db)
    except PersistenceConflict:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Could not create the account",
        ) from None
    db.refresh(user)
    return UserRead.model_validate(user)


@router.post(
    "/bootstrap-admin",
    response_model=UserRead,
    status_code=status.HTTP_201_CREATED,
)
def bootstrap_admin(
    payload: AdminBootstrapCreate,
    bootstrap_key: SecretStr | None = Header(
        default=None,
        alias="X-Admin-Bootstrap-Key",
    ),
    db: Session = Depends(get_db),
) -> UserRead:
    configured_key = get_settings().admin_bootstrap_key
    if configured_key is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Admin bootstrap is not enabled",
        )

    supplied_key = bootstrap_key.get_secret_value() if bootstrap_key else ""
    if not secrets.compare_digest(
        supplied_key.encode("utf-8"),
        configured_key.get_secret_value().encode("utf-8"),
    ):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Invalid bootstrap credentials",
        )

    email = str(payload.email).lower()
    with _admin_bootstrap_lock(db):
        active_admin = db.scalar(
            select(User.id)
            .where(User.role == "admin", User.is_active.is_(True))
            .limit(1)
        )
        if active_admin is not None:
            db.rollback()
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="An active administrator already exists",
            )

        existing_user = db.scalar(
            select(User.id)
            .where(func.lower(User.email) == email)
            .limit(1)
        )
        if existing_user is not None:
            db.rollback()
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="An account already exists for this email",
            )

        user = User(
            full_name=payload.full_name,
            email=email,
            password_hash=hash_password(payload.password),
            role="admin",
            is_active=True,
        )
        db.add(user)
        try:
            commit_session(db)
        except PersistenceConflict:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="Could not create the administrator",
            ) from None
        db.refresh(user)

    return UserRead.model_validate(user)


@router.post("/login", response_model=TokenResponse)
def login(payload: UserLogin, db: Session = Depends(get_db)) -> TokenResponse:
    user = db.scalar(select(User).where(User.email == str(payload.email)))
    if user is None or not user.is_active or not verify_password(
        payload.password, user.password_hash
    ):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid email or password",
        )
    if user.role == "hospital":
        hospital = (
            db.scalar(select(Hospital).where(Hospital.id == user.hospital_id))
            if user.hospital_id is not None
            else None
        )
        if hospital is None or hospital.status != "active":
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Invalid email or password",
            )
    token, expires_in = create_access_token(user)
    return TokenResponse(access_token=token, expires_in=expires_in)


@router.post("/logout", status_code=status.HTTP_204_NO_CONTENT)
def logout(_: User = Depends(get_current_user)) -> None:
    return None


@router.get("/me", response_model=UserRead)
def me(user: User = Depends(get_current_user)) -> UserRead:
    return UserRead.model_validate(user)
