import asyncio
import time

from fastapi import APIRouter, Depends, WebSocket, WebSocketDisconnect
import jwt
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.database.session import get_db
from app.models.user import User
from app.models.hospital import Hospital


class ConnectionManager:
    def __init__(self) -> None:
        self.active: dict[WebSocket, tuple[int, str, int | None]] = {}

    async def connect(self, websocket: WebSocket, user: User) -> None:
        await websocket.accept()
        self.active[websocket] = (user.id, user.role, user.hospital_id)

    def disconnect(self, websocket: WebSocket) -> None:
        self.active.pop(websocket, None)

    async def broadcast(
        self,
        message: dict,
        *,
        hospital_id: int | None = None,
        broadcast_hospitals: bool = False,
    ) -> None:
        stale: list[WebSocket] = []
        for websocket, (_, role, linked_hospital_id) in tuple(self.active.items()):
            if role in {"admin", "dispatcher"}:
                pass
            elif role == "hospital" and (
                broadcast_hospitals or hospital_id == linked_hospital_id
            ):
                pass
            else:
                continue
            try:
                await websocket.send_json(message)
            except (WebSocketDisconnect, RuntimeError):
                stale.append(websocket)
        for websocket in stale:
            self.disconnect(websocket)


manager = ConnectionManager()

router = APIRouter(tags=["realtime"])


@router.websocket("/ws")
async def websocket_endpoint(
    websocket: WebSocket,
    db: Session = Depends(get_db),
) -> None:
    token = next(
        (
            subprotocol.removeprefix("bearer.")
            for subprotocol in websocket.scope.get("subprotocols", [])
            if subprotocol.startswith("bearer.")
        ),
        None,
    )
    if not token:
        await websocket.close(code=1008)
        return
    try:
        settings = get_settings()
        payload = jwt.decode(
            token,
            settings.jwt_secret_value,
            algorithms=[settings.jwt_algorithm],
            options={"require": ["sub", "exp", "role"]},
        )
        user = db.scalar(select(User).where(User.id == int(payload["sub"])))
        if (
            user is None
            or not user.is_active
            or user.role not in {"operator", "dispatcher", "admin", "hospital"}
            or payload.get("role") != user.role
        ):
            await websocket.close(code=1008)
            return
        if user.role == "hospital":
            hospital = (
                db.scalar(select(Hospital).where(Hospital.id == user.hospital_id))
                if user.hospital_id is not None
                else None
            )
            if hospital is None or hospital.status != "active":
                await websocket.close(code=1008)
                return
        expires_at = float(payload["exp"])
    except (jwt.PyJWTError, KeyError, TypeError, ValueError, RuntimeError):
        await websocket.close(code=1008)
        return
    await manager.connect(websocket, user)
    try:
        while True:
            remaining_seconds = expires_at - time.time()
            if remaining_seconds <= 0:
                await websocket.close(code=1008)
                break
            try:
                message = await asyncio.wait_for(
                    websocket.receive_text(),
                    timeout=remaining_seconds,
                )
            except asyncio.TimeoutError:
                await websocket.close(code=1008)
                break
            await websocket.send_text(message)
    except WebSocketDisconnect:
        pass
    finally:
        manager.disconnect(websocket)

