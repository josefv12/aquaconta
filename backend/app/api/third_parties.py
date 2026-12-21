from uuid import UUID
from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session
from app.api.deps import AuthContext, get_auth_context
from app.db.session import get_db
from app.models.third_party import ThirdParty
from app.schemas.third_party import ThirdPartyCreate, ThirdPartyOut, ThirdPartyUpdate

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
    display_name = payload.display_name.strip()
    if len(display_name) < 2:
        raise HTTPException(status_code=422, detail="El nombre debe contener al menos dos caracteres no vacíos.")
    party = ThirdParty(
        business_id=ctx.business_id,
        party_type=payload.party_type,
        display_name=display_name,
        document_type=(payload.document_type.strip() or None) if payload.document_type else None,
        document_number=(payload.document_number.strip() or None) if payload.document_number else None,
        email=(payload.email.strip().lower() or None) if payload.email else None,
        phone=(payload.phone.strip() or None) if payload.phone else None,
        address=(payload.address.strip() or None) if payload.address else None,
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


@router.patch("/{party_id}", response_model=ThirdPartyOut, summary="Actualizar datos o estado de un tercero")
def update_third_party(party_id: UUID, payload: ThirdPartyUpdate, ctx: AuthContext = Depends(get_auth_context), db: Session = Depends(get_db)):
    if ctx.role not in WRITE_ROLES:
        raise HTTPException(status_code=403, detail="No tienes permisos para modificar terceros.")
    party = db.scalar(select(ThirdParty).where(ThirdParty.id == party_id, ThirdParty.business_id == ctx.business_id).with_for_update())
    if party is None:
        raise HTTPException(status_code=404, detail="Tercero no encontrado.")
    changes = payload.model_dump(exclude_unset=True)
    for required_field in ("party_type", "display_name", "is_active"):
        if required_field in changes and changes[required_field] is None:
            raise HTTPException(status_code=422, detail=f"El campo {required_field} no puede ser nulo.")
    if "display_name" in changes:
        changes["display_name"] = changes["display_name"].strip()
        if len(changes["display_name"]) < 2:
            raise HTTPException(status_code=422, detail="El nombre debe contener al menos dos caracteres no vacíos.")
    if "document_type" in changes and changes["document_type"] is not None:
        changes["document_type"] = changes["document_type"].strip() or None
    if "document_number" in changes and changes["document_number"] is not None:
        changes["document_number"] = changes["document_number"].strip() or None
    if "email" in changes and changes["email"] is not None:
        changes["email"] = changes["email"].strip().lower() or None
    if "phone" in changes and changes["phone"] is not None:
        changes["phone"] = changes["phone"].strip() or None
    if "address" in changes and changes["address"] is not None:
        changes["address"] = changes["address"].strip() or None
    for field, value in changes.items():
        setattr(party, field, value)
    try:
        db.commit()
        db.refresh(party)
    except IntegrityError as exc:
        db.rollback()
        raise HTTPException(status_code=409, detail="Ya existe un tercero con ese tipo y número de documento.") from exc
    return party
