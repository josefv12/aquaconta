from uuid import UUID
from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session
from app.api.deps import AuthContext, get_auth_context
from app.db.session import get_db
from app.models.third_party import ThirdParty
from app.schemas.third_party import ThirdPartyCreate, ThirdPartyOut

router = APIRouter(prefix="/third-parties", tags=["Terceros"])
WRITE_ROLES = {"OWNER", "ADMIN", "ACCOUNTANT"}

@router.get("", response_model=list[ThirdPartyOut], summary="Listar terceros")
def list_third_parties(include_inactive: bool = False, ctx: AuthContext = Depends(get_auth_context), db: Session = Depends(get_db)):
    query = select(ThirdParty).where(ThirdParty.business_id == ctx.business_id)
    if not include_inactive:
        query = query.where(ThirdParty.is_active.is_(True))
    return list(db.scalars(query.order_by(ThirdParty.display_name).limit(500)).all())

@router.post("", response_model=ThirdPartyOut, status_code=status.HTTP_201_CREATED, summary="Crear tercero")
def create_third_party(payload: ThirdPartyCreate, ctx: AuthContext = Depends(get_auth_context), db: Session = Depends(get_db)):
    if ctx.role not in WRITE_ROLES:
        raise HTTPException(status_code=403, detail="No tienes permisos para registrar terceros.")
    party = ThirdParty(
        business_id=ctx.business_id,
        party_type=payload.party_type,
        display_name=payload.display_name.strip(),
        document_type=payload.document_type.strip() if payload.document_type else None,
        document_number=payload.document_number.strip() if payload.document_number else None,
        email=payload.email.strip().lower() if payload.email else None,
        phone=payload.phone.strip() if payload.phone else None,
        address=payload.address.strip() if payload.address else None,
    )
    db.add(party)
    try:
        db.commit()
        db.refresh(party)
    except IntegrityError:
        db.rollback()
        raise HTTPException(status_code=409, detail="Ya existe un tercero con ese tipo y número de documento.")
    return party

@router.patch("/{party_id}/deactivate", summary="Desactivar tercero")
def deactivate_third_party(party_id: UUID, ctx: AuthContext = Depends(get_auth_context), db: Session = Depends(get_db)):
    if ctx.role not in WRITE_ROLES:
        raise HTTPException(status_code=403, detail="No tienes permisos para modificar terceros.")
    party = db.scalar(select(ThirdParty).where(ThirdParty.id == party_id, ThirdParty.business_id == ctx.business_id))
    if party is None:
        raise HTTPException(status_code=404, detail="Tercero no encontrado.")
    party.is_active = False
    db.commit()
    return {"id": str(party.id), "is_active": False}
