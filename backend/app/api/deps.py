from dataclasses import dataclass
from uuid import UUID
import jwt
from fastapi import Depends, HTTPException, Request
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.orm import Session
from app.core.config import settings
from app.db.session import get_db
from app.models.users import AppUser, BusinessMembership

bearer = HTTPBearer(auto_error=False)

@dataclass(frozen=True)
class AuthContext:
    user_id: UUID
    business_id: UUID
    role: str
    email: str


def get_auth_context(request: Request, credentials: HTTPAuthorizationCredentials | None = Depends(bearer), db: Session = Depends(get_db)) -> AuthContext:
    if credentials is None or credentials.scheme.lower() != "bearer":
        raise HTTPException(status_code=401, detail="Se requiere autenticación.", headers={"WWW-Authenticate":"Bearer"})
    if not settings.jwt_secret_key:
        raise HTTPException(status_code=503, detail="La autenticación no está configurada.")
    try:
        claims = jwt.decode(credentials.credentials, settings.jwt_secret_key, algorithms=[settings.jwt_algorithm], issuer="aquaconta")
        user_id = UUID(claims["sub"]); business_id = UUID(claims["business_id"])
    except (jwt.PyJWTError, KeyError, ValueError):
        raise HTTPException(status_code=401, detail="Sesión inválida o expirada.", headers={"WWW-Authenticate":"Bearer"})
    user = db.get(AppUser, user_id)
    membership = db.query(BusinessMembership).filter_by(user_id=user_id, business_id=business_id, is_active=True).first()
    if user is None or not user.is_active or membership is None:
        raise HTTPException(status_code=401, detail="La sesión ya no tiene acceso a esta empresa.")
    if membership.role == 'INTEGRATION_OPERATOR':
        path = request.url.path
        allowed_get = (
            path.endswith('/integrations/biofloc/status')
            or path.endswith('/integrations/biofloc/expenses')
            or path.endswith('/integrations/biofloc/inventory')
            or path.endswith('/integrations/biofloc/inventory/valuation')
            or path.endswith('/integrations/biofloc/inventory/kardex')
            or path.endswith('/integrations/biofloc/cycles/comparison')
            or '/integrations/biofloc/cycles/' in path
        )
        allowed_post = path.endswith('/integrations/biofloc/sync')
        if not ((request.method == 'GET' and allowed_get) or (request.method == 'POST' and allowed_post)):
            raise HTTPException(status_code=403, detail='El rol de integración solo permite consultar Biofloc y ejecutar sincronizaciones.')
    return AuthContext(user_id=user_id, business_id=business_id, role=membership.role, email=user.email)
