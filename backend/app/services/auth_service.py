from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.security import create_access_token, hash_password, verify_password
from app.models.user import User, UserRole
from app.schemas.auth import (
    LoginRequest,
    RegisterRequest,
    TokenResponse,
    UserResponse,
)


INVALID_CREDENTIALS = "Invalid email or password"


def user_to_response(user: User) -> UserResponse:
    return UserResponse(
        id=user.id,
        name=user.full_name,
        email=user.email,
        phone=user.phone_number,
        role=user.role,
    )


def register_user(db: Session, request: RegisterRequest) -> User:
    existing = db.query(User).filter(User.email == request.email).first()
    if existing is not None:
        from fastapi import HTTPException, status
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="An account with this email already exists",
        )

    user = User(
        full_name=request.name,
        email=request.email,
        phone_number=request.phone,
        password_hash=hash_password(request.password),
        role=UserRole.public_user,
        is_active=True,
    )
    db.add(user)
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        from fastapi import HTTPException, status
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="An account with this email already exists",
        ) from None
    db.refresh(user)
    return user


def login_user(db: Session, request: LoginRequest) -> TokenResponse:
    from fastapi import HTTPException, status

    user = db.query(User).filter(User.email == request.email).first()
    if (
        user is None
        or not user.is_active
        or not verify_password(request.password, user.password_hash)
    ):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail=INVALID_CREDENTIALS,
        )

    return TokenResponse(
        access_token=create_access_token(str(user.id), user.role.value),
        token_type="bearer",
        user=user_to_response(user),
    )
