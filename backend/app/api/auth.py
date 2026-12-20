import hmac
from hashlib import sha256
from datetime import date
from zoneinfo import ZoneInfo
from datetime import datetime, timedelta, timezone
from uuid import UUID
import jwt
from fastapi import APIRouter, Depends, HTTPException, status
from pwdlib import PasswordHash
from sqlalchemy import func, select, text
from sqlalchemy.orm import Session
from app.core.config import settings
from app.db.session import get_db
from app.models.accounting import Business
from app.models.users import AppUser, BusinessMembership
from app.models.accounting import AccountingPeriod
from app.services.chart_seed import seed_default_chart
from app.schemas.auth import BootstrapRequest, LoginRequest, TokenResponse

router = APIRouter(prefix="/auth", tags=["Autenticación"])
LOGIN_LIMIT = 10
password_hasher = PasswordHash.recommended()


def issue_token(user: AppUser, membership: BusinessMembership, business: Business) -> TokenResponse:
    if not settings.jwt_secret_key or len(settings.jwt_secret_key) < 32:
        raise HTTPException(status_code=503, detail="JWT_SECRET_KEY debe configurarse con al menos 32 caracteres.")
    expires = datetime.now(timezone.utc) + timedelta(minutes=settings.access_token_minutes)
    token = jwt.encode({"sub": str(user.id), "business_id": str(business.id), "role": membership.role, "iat": datetime.now(timezone.utc), "exp": expires, "iss": "aquaconta"}, settings.jwt_secret_key, algorithm=settings.jwt_algorithm)
    return TokenResponse(access_token=token, expires_in=settings.access_token_minutes * 60, user={"id": str(user.id), "email": user.email, "full_name": user.full_name}, business={"id": str(business.id), "name": business.name, "role": membership.role})


@router.post("/bootstrap", response_model=TokenResponse, status_code=status.HTTP_201_CREATED)
def bootstrap(payload: BootstrapRequest, db: Session = Depends(get_db)) -> TokenResponse:
    """Creates the first owner and business only once. Protect with a one-time bootstrap secret."""
    if not settings.bootstrap_secret or not hmac.compare_digest(payload.bootstrap_secret, settings.bootstrap_secret):
        raise HTTPException(status_code=403, detail="Clave inicial no válida.")
    if not settings.jwt_secret_key or len(settings.jwt_secret_key) < 32:
        raise HTTPException(status_code=503, detail="JWT_SECRET_KEY no está configurada correctamente.")
    try:
        db.execute(text("SELECT pg_advisory_xact_lock(hashtext('aquaconta_first_owner'))"))
        if db.scalar(select(func.count(AppUser.id))) > 0:
            db.rollback()
            raise HTTPException(status_code=409, detail="La configuración inicial ya fue completada.")
        business = Business(name=payload.business_name.strip())
        user = AppUser(email=payload.email, full_name=payload.full_name.strip(), password_hash=password_hasher.hash(payload.password))
        db.add_all([business, user])
        db.flush()
        seed_default_chart(db, business.id)
        local_today = datetime.now(ZoneInfo('America/Bogota')).date()
        db.add(AccountingPeriod(business_id=business.id, period_year=local_today.year, period_month=local_today.month, status='OPEN'))
        membership = BusinessMembership(business_id=business.id, user_id=user.id, role="OWNER", is_active=True)
        db.add(membership)
        db.commit()
        db.refresh(user); db.refresh(business); db.refresh(membership)
        return issue_token(user, membership, business)
    except HTTPException:
        raise
    except Exception:
        db.rollback()
        raise


def _login_email_hash(email: str) -> str:
    return sha256(email.strip().lower().encode("utf-8")).hexdigest()


def _register_login_attempt(db: Session, email: str) -> str:
    """Persist a shared, atomic per-email rate limit in PostgreSQL."""
    email_hash = _login_email_hash(email)
    # Expired hashes are disposable; keep the shared throttle table bounded.
    db.execute(text("DELETE FROM auth_login_rate_limits WHERE updated_at < now() - interval '1 day'"))
    row = db.execute(text("""
        INSERT INTO auth_login_rate_limits(email_hash, window_started_at, attempts)
        VALUES (:email_hash, now(), 1)
        ON CONFLICT (email_hash) DO UPDATE SET
          window_started_at = CASE
            WHEN auth_login_rate_limits.window_started_at <= now() - interval '15 minutes' THEN now()
            ELSE auth_login_rate_limits.window_started_at
          END,
          attempts = CASE
            WHEN auth_login_rate_limits.window_started_at <= now() - interval '15 minutes' THEN 1
            WHEN auth_login_rate_limits.blocked_until > now() THEN auth_login_rate_limits.attempts
            ELSE auth_login_rate_limits.attempts + 1
          END,
          blocked_until = CASE
            WHEN auth_login_rate_limits.window_started_at <= now() - interval '15 minutes' THEN NULL
            WHEN auth_login_rate_limits.blocked_until > now() THEN auth_login_rate_limits.blocked_until
            WHEN auth_login_rate_limits.attempts + 1 >= :limit THEN now() + interval '15 minutes'
            ELSE NULL
          END,
          updated_at = now()
        RETURNING attempts, blocked_until
    """), {"email_hash": email_hash, "limit": LOGIN_LIMIT}).mappings().one()
    db.commit()
    blocked_until = row["blocked_until"]
    if blocked_until is not None and blocked_until > datetime.now(timezone.utc):
        retry_after = max(1, int((blocked_until - datetime.now(timezone.utc)).total_seconds()))
        raise HTTPException(
            status_code=429,
            detail="Demasiados intentos de inicio de sesión. Intenta nuevamente más tarde.",
            headers={"Retry-After": str(retry_after)},
        )
    return email_hash


@router.post("/login", response_model=TokenResponse)
def login(payload: LoginRequest, db: Session = Depends(get_db)) -> TokenResponse:
    email_hash = _register_login_attempt(db, payload.email)
    user = db.scalar(select(AppUser).where(func.lower(AppUser.email) == payload.email, AppUser.is_active.is_(True)))
    if user is None or not password_hasher.verify(payload.password, user.password_hash):
        raise HTTPException(status_code=401, detail="Correo o contraseña incorrectos.")
    db.execute(text("DELETE FROM auth_login_rate_limits WHERE email_hash=:email_hash"), {"email_hash": email_hash})
    db.commit()
    membership = db.scalar(select(BusinessMembership).where(BusinessMembership.user_id == user.id, BusinessMembership.is_active.is_(True)).order_by(BusinessMembership.created_at).limit(1))
    if membership is None:
        raise HTTPException(status_code=403, detail="El usuario no tiene una empresa activa asignada.")
    business = db.get(Business, membership.business_id)
    if business is None:
        raise HTTPException(status_code=403, detail="La empresa asociada no está disponible.")
    return issue_token(user, membership, business)
