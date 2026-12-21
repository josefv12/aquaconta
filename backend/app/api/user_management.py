import hashlib
import secrets
from datetime import datetime, timedelta, timezone
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, Field, field_validator
from pwdlib import PasswordHash
from sqlalchemy import func, select, text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.api.deps import AuthContext, get_auth_context
from app.db.session import get_db
from app.models.users import AppUser, BusinessMembership

router = APIRouter(prefix="/users", tags=["Administración de usuarios"])
password_hasher = PasswordHash.recommended()
ADMIN_ROLES = {"OWNER", "ADMIN"}
ALLOWED_CREATED_ROLE = "INTEGRATION_OPERATOR"


class UserCreate(BaseModel):
    email: str = Field(min_length=5, max_length=254)
    full_name: str = Field(min_length=2, max_length=160)

    @field_validator("email")
    @classmethod
    def normalize_email(cls, value: str) -> str:
        value = value.strip().lower()
        if "@" not in value or value.startswith("@") or value.endswith("@"):
            raise ValueError("Correo electrónico no válido.")
        return value


class ActivateUser(BaseModel):
    token: str = Field(min_length=32, max_length=256)
    password: str = Field(min_length=12, max_length=128)


def require_admin(ctx: AuthContext) -> None:
    if ctx.role not in ADMIN_ROLES:
        raise HTTPException(status_code=403, detail="Solo un propietario o administrador puede gestionar usuarios.")


@router.get("", summary="Listar usuarios de la empresa")
def list_users(ctx: AuthContext = Depends(get_auth_context), db: Session = Depends(get_db)):
    require_admin(ctx)
    rows = db.execute(
        select(AppUser.id, AppUser.email, AppUser.full_name, AppUser.is_active,
               BusinessMembership.role, BusinessMembership.is_active.label("membership_active"),
               BusinessMembership.created_at)
        .join(BusinessMembership, BusinessMembership.user_id == AppUser.id)
        .where(BusinessMembership.business_id == ctx.business_id)
        .order_by(BusinessMembership.created_at)
    ).mappings().all()
    return {"items": [{
        "id": str(r["id"]), "email": r["email"], "full_name": r["full_name"],
        "is_active": bool(r["is_active"] and r["membership_active"]),
        "role": r["role"], "created_at": r["created_at"].isoformat()
    } for r in rows]}


@router.post("", status_code=status.HTTP_201_CREATED, summary="Crear operador temporal")
def create_user(payload: UserCreate, ctx: AuthContext = Depends(get_auth_context), db: Session = Depends(get_db)):
    require_admin(ctx)
    email = payload.email.strip().lower()
    existing = db.scalar(select(AppUser).where(func.lower(AppUser.email) == email))
    if existing is not None:
        raise HTTPException(status_code=409, detail="Ya existe un usuario con ese correo.")
    # An unpredictable unusable password is replaced only after redeeming the
    # single-use activation token. Never return or log this initial value.
    user = AppUser(email=email, full_name=payload.full_name.strip(),
                   password_hash=password_hasher.hash(secrets.token_urlsafe(48)), is_active=False)
    db.add(user)
    try:
        db.flush()
        membership = BusinessMembership(business_id=ctx.business_id, user_id=user.id,
                                        role=ALLOWED_CREATED_ROLE, is_active=False)
        db.add(membership)
        raw_token = secrets.token_urlsafe(40)
        token_hash = hashlib.sha256(raw_token.encode("utf-8")).hexdigest()
        db.execute(
            text("""
                INSERT INTO user_activation_invites
                  (business_id,user_id,token_hash,expires_at,created_by)
                VALUES (:business_id,:user_id,:token_hash,:expires_at,:created_by)
            """),
            {"business_id": str(ctx.business_id), "user_id": str(user.id),
             "token_hash": token_hash, "expires_at": datetime.now(timezone.utc) + timedelta(minutes=30),
             "created_by": str(ctx.user_id)}
        )
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(status_code=409, detail="No fue posible crear el usuario; verifica si el correo ya está registrado.")
    except Exception:
        db.rollback()
        raise
    return {
        "id": str(user.id), "email": user.email, "full_name": user.full_name,
        "role": ALLOWED_CREATED_ROLE, "expires_in_minutes": 30,
        "activation_token": raw_token,
        "activation_path": "/activar-cuenta",
        "message": "Copia el enlace de activación y entrégalo al destinatario por un canal privado. Solo se puede usar una vez."
    }


@router.post("/activate", summary="Activar cuenta y establecer contraseña")
def activate_user(payload: ActivateUser, db: Session = Depends(get_db)):
    token_hash = hashlib.sha256(payload.token.encode("utf-8")).hexdigest()
    now = datetime.now(timezone.utc)
    row = db.execute(
        __import__("sqlalchemy").text("""
            SELECT id,user_id FROM user_activation_invites
            WHERE token_hash=:token_hash AND used_at IS NULL AND revoked_at IS NULL
              AND expires_at>:now
            FOR UPDATE
        """), {"token_hash": token_hash, "now": now}
    ).mappings().first()
    if row is None:
        raise HTTPException(status_code=400, detail="El enlace no es válido, ya fue usado o ha vencido.")
    user = db.get(AppUser, row["user_id"])
    if user is None:
        raise HTTPException(status_code=400, detail="La cuenta no está disponible.")
    membership = db.scalar(select(BusinessMembership).where(
        BusinessMembership.user_id == user.id,
        BusinessMembership.business_id == db.execute(
            text("SELECT business_id FROM user_activation_invites WHERE id=:id"), {"id": str(row["id"])}
        ).scalar_one(),
    ))
    if membership is None or membership.is_active:
        raise HTTPException(status_code=400, detail="La invitación no corresponde a una cuenta pendiente.")
    user.password_hash = password_hasher.hash(payload.password)
    user.is_active = True
    membership.is_active = True
    db.execute(
        __import__("sqlalchemy").text("UPDATE user_activation_invites SET used_at=:now WHERE id=:id"),
        {"now": now, "id": str(row["id"])}
    )
    db.commit()
    return {"status": "activated", "message": "Cuenta activada. Ya puedes iniciar sesión."}


@router.post("/{user_id}/deactivate", summary="Revocar acceso de un usuario")
def deactivate_user(user_id: UUID, ctx: AuthContext = Depends(get_auth_context), db: Session = Depends(get_db)):
    require_admin(ctx)
    if user_id == ctx.user_id:
        raise HTTPException(status_code=422, detail="No puedes desactivar tu propia cuenta.")
    membership = db.scalar(select(BusinessMembership).where(
        BusinessMembership.user_id == user_id, BusinessMembership.business_id == ctx.business_id,
        BusinessMembership.is_active.is_(True)
    ))
    if membership is None:
        raise HTTPException(status_code=404, detail="El usuario no está activo en esta empresa.")
    if membership.role == "OWNER":
        raise HTTPException(status_code=403, detail="No se puede desactivar al propietario desde este módulo.")
    membership.is_active = False
    db.execute(
        __import__("sqlalchemy").text("""
            UPDATE user_activation_invites SET revoked_at=now()
            WHERE business_id=:business_id AND user_id=:user_id
              AND used_at IS NULL AND revoked_at IS NULL
        """), {"business_id": str(ctx.business_id), "user_id": str(user_id)}
    )
    db.commit()
    return {"status": "deactivated", "user_id": str(user_id)}
