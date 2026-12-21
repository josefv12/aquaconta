import os
import re
import uuid
from pathlib import PurePath
from urllib.parse import quote

import boto3
from botocore.config import Config
from botocore.exceptions import BotoCoreError, ClientError
from fastapi import APIRouter, Depends, File, HTTPException, UploadFile, status
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.deps import AuthContext, get_auth_context
from app.db.session import get_db
from app.models.accounting import Voucher
from app.models.third_party import VoucherDocument

router = APIRouter(prefix="/vouchers/{voucher_id}/documents", tags=["Soportes de comprobantes"])
BUCKET = os.getenv("VOUCHER_DOCUMENTS_BUCKET", "aquaconta-voucher-documents")
MAX_SIZE = 10 * 1024 * 1024
ALLOWED_TYPES = {"application/pdf", "image/jpeg", "image/png", "image/webp"}
WRITE_ROLES = {"OWNER", "ADMIN", "ACCOUNTANT"}


class UploadIntent(BaseModel):
    file_name: str = Field(min_length=1, max_length=255)
    content_type: str = Field(min_length=1, max_length=120)
    size_bytes: int = Field(gt=0, le=MAX_SIZE)


class UploadFinalize(BaseModel):
    object_key: str = Field(min_length=1, max_length=512)
    file_name: str = Field(min_length=1, max_length=255)
    content_type: str = Field(min_length=1, max_length=120)
    size_bytes: int = Field(gt=0, le=MAX_SIZE)


def _storage():
    required = ("AWS_ACCESS_KEY_ID", "AWS_SECRET_ACCESS_KEY", "AWS_ENDPOINT_URL_S3", "AWS_REGION")
    missing = [key for key in required if not os.getenv(key)]
    if missing:
        raise HTTPException(status_code=503, detail="El almacenamiento de documentos aún no está configurado en el servidor.")
    return boto3.client(
        "s3",
        endpoint_url=os.environ["AWS_ENDPOINT_URL_S3"],
        region_name=os.environ["AWS_REGION"],
        aws_access_key_id=os.environ["AWS_ACCESS_KEY_ID"],
        aws_secret_access_key=os.environ["AWS_SECRET_ACCESS_KEY"],
        config=Config(s3={"addressing_style": "path"}),
    )


def _voucher(voucher_id: uuid.UUID, ctx: AuthContext, db: Session) -> Voucher:
    voucher = db.scalar(select(Voucher).where(Voucher.id == voucher_id, Voucher.business_id == ctx.business_id))
    if voucher is None:
        raise HTTPException(status_code=404, detail="Comprobante no encontrado.")
    return voucher


def _matches_file_signature(content_type: str, header: bytes) -> bool:
    """Reject files whose bytes do not match the declared allowed media type."""
    media_type = content_type.lower()
    if media_type == "application/pdf":
        return header.startswith(b"%PDF-")
    if media_type == "image/jpeg":
        return header.startswith(bytes([255, 216, 255]))
    if media_type == "image/png":
        return header.startswith(bytes([137, 80, 78, 71, 13, 10, 26, 10]))
    if media_type == "image/webp":
        return len(header) >= 12 and header[:4] == b"RIFF" and header[8:12] == b"WEBP"
    return False


def _document_payload(doc: VoucherDocument) -> dict:
    return {
        "id": str(doc.id),
        "voucher_id": str(doc.voucher_id),
        "file_name": doc.file_name,
        "content_type": doc.content_type,
        "size_bytes": doc.size_bytes,
        "uploaded_at": doc.uploaded_at.isoformat() if doc.uploaded_at else None,
    }


@router.get("", summary="Listar soportes de un comprobante")
def list_documents(voucher_id: uuid.UUID, ctx: AuthContext = Depends(get_auth_context), db: Session = Depends(get_db)):
    _voucher(voucher_id, ctx, db)
    docs = db.scalars(select(VoucherDocument).where(
        VoucherDocument.business_id == ctx.business_id,
        VoucherDocument.voucher_id == voucher_id,
    ).order_by(VoucherDocument.uploaded_at.desc())).all()
    return [_document_payload(doc) for doc in docs]


@router.post("/upload", status_code=status.HTTP_201_CREATED, summary="Cargar un soporte directamente a Neon Storage")
async def upload_document_direct(
    voucher_id: uuid.UUID,
    file: UploadFile = File(...),
    ctx: AuthContext = Depends(get_auth_context),
    db: Session = Depends(get_db),
):
    """Proxy seguro: el navegador envía el archivo a Render; Render lo guarda en Neon S3."""
    if ctx.role not in WRITE_ROLES:
        raise HTTPException(status_code=403, detail="No tienes permisos para adjuntar documentos.")
    _voucher(voucher_id, ctx, db)
    content_type = (file.content_type or "").lower()
    if content_type not in ALLOWED_TYPES:
        raise HTTPException(status_code=415, detail="Tipo de archivo no permitido. Usa PDF, JPG, PNG o WEBP.")
    raw = await file.read(MAX_SIZE + 1)
    if not raw:
        raise HTTPException(status_code=422, detail="El archivo está vacío.")
    if len(raw) > MAX_SIZE:
        raise HTTPException(status_code=413, detail="El archivo supera el límite de 10 MB.")
    if not _matches_file_signature(content_type, raw[:12]):
        raise HTTPException(status_code=422, detail="El contenido real del archivo no corresponde al formato declarado.")
    original_name = PurePath((file.filename or "documento").replace("\\\\", "/")).name
    safe_name = re.sub(r"[^A-Za-z0-9._-]", "_", original_name)[:180] or "documento"
    object_key = f"{ctx.business_id}/{voucher_id}/{uuid.uuid4()}-{safe_name}"
    storage = _storage()
    try:
        storage.put_object(
            Bucket=BUCKET,
            Key=object_key,
            Body=raw,
            ContentType=content_type,
        )
    except (BotoCoreError, ClientError) as exc:
        raise HTTPException(status_code=502, detail="No fue posible guardar el documento en Neon Storage.") from exc
    try:
        doc = VoucherDocument(
            business_id=ctx.business_id,
            voucher_id=voucher_id,
            file_name=original_name[:255],
            content_type=content_type,
            size_bytes=len(raw),
            object_key=object_key,
            uploaded_by=ctx.user_id,
        )
        db.add(doc)
        db.commit()
        db.refresh(doc)
        return _document_payload(doc)
    except Exception:
        db.rollback()
        try:
            storage.delete_object(Bucket=BUCKET, Key=object_key)
        except (BotoCoreError, ClientError):
            pass
        raise


@router.post("/upload-url", summary="Generar URL segura para cargar un soporte")
def create_upload_url(voucher_id: uuid.UUID, payload: UploadIntent, ctx: AuthContext = Depends(get_auth_context), db: Session = Depends(get_db)):
    if ctx.role not in WRITE_ROLES:
        raise HTTPException(status_code=403, detail="No tienes permisos para adjuntar documentos.")
    _voucher(voucher_id, ctx, db)
    if payload.content_type.lower() not in ALLOWED_TYPES:
        raise HTTPException(status_code=415, detail="Tipo de archivo no permitido. Usa PDF, JPG, PNG o WEBP.")
    safe_name = PurePath(payload.file_name.replace("\\", "/")).name
    safe_name = re.sub(r"[^A-Za-z0-9._-]", "_", safe_name)[:180] or "documento"
    object_key = f"{ctx.business_id}/{voucher_id}/{uuid.uuid4()}-{safe_name}"
    try:
        upload = _storage().generate_presigned_post(
            Bucket=BUCKET,
            Key=object_key,
            Fields={"Content-Type": payload.content_type.lower()},
            Conditions=[
                {"Content-Type": payload.content_type.lower()},
                ["content-length-range", 1, MAX_SIZE],
            ],
            ExpiresIn=600,
        )
    except (BotoCoreError, ClientError) as exc:
        raise HTTPException(status_code=502, detail="No fue posible preparar la carga del documento.") from exc
    return {"method": "POST", "url": upload["url"], "fields": upload["fields"], "object_key": object_key, "expires_in": 600}


@router.post("/confirm", status_code=status.HTTP_201_CREATED, summary="Confirmar y registrar un soporte cargado")
def confirm_upload(voucher_id: uuid.UUID, payload: UploadFinalize, ctx: AuthContext = Depends(get_auth_context), db: Session = Depends(get_db)):
    if ctx.role not in WRITE_ROLES:
        raise HTTPException(status_code=403, detail="No tienes permisos para adjuntar documentos.")
    _voucher(voucher_id, ctx, db)
    if payload.content_type.lower() not in ALLOWED_TYPES:
        raise HTTPException(status_code=415, detail="Tipo de archivo no permitido.")
    prefix = f"{ctx.business_id}/{voucher_id}/"
    if not payload.object_key.startswith(prefix) or ".." in payload.object_key:
        raise HTTPException(status_code=422, detail="La referencia del archivo no corresponde a este comprobante.")
    if db.scalar(select(VoucherDocument.id).where(VoucherDocument.business_id == ctx.business_id, VoucherDocument.object_key == payload.object_key)):
        raise HTTPException(status_code=409, detail="Este archivo ya fue registrado.")
    try:
        head = _storage().head_object(Bucket=BUCKET, Key=payload.object_key)
    except ClientError as exc:
        code = exc.response.get("Error", {}).get("Code", "")
        if code in {"404", "NoSuchKey", "NotFound"}:
            raise HTTPException(status_code=422, detail="El archivo todavía no aparece en el almacenamiento.") from exc
        raise HTTPException(status_code=502, detail="No fue posible verificar el archivo cargado.") from exc
    if head.get("ContentLength") != payload.size_bytes or head.get("ContentLength", 0) > MAX_SIZE:
        raise HTTPException(status_code=422, detail="El tamaño del archivo no coincide con lo declarado o supera 10 MB.")
    if head.get("ContentType", "").lower() != payload.content_type.lower():
        raise HTTPException(status_code=422, detail="El tipo de contenido del archivo no coincide.")
    try:
        sample = _storage().get_object(Bucket=BUCKET, Key=payload.object_key, Range="bytes=0-11")
        header = sample["Body"].read(12)
    except (BotoCoreError, ClientError, KeyError) as exc:
        raise HTTPException(status_code=502, detail="No fue posible validar el contenido del archivo.") from exc
    if not _matches_file_signature(payload.content_type, header):
        raise HTTPException(status_code=422, detail="El contenido real del archivo no corresponde al formato declarado.")
    doc = VoucherDocument(
        business_id=ctx.business_id,
        voucher_id=voucher_id,
        file_name=PurePath(payload.file_name.replace("\\", "/")).name[:255],
        content_type=payload.content_type.lower(),
        size_bytes=payload.size_bytes,
        object_key=payload.object_key,
        uploaded_by=ctx.user_id,
    )
    db.add(doc)
    db.commit()
    db.refresh(doc)
    return _document_payload(doc)


@router.get("/{document_id}/download-url", summary="Generar enlace temporal de descarga")
def create_download_url(voucher_id: uuid.UUID, document_id: uuid.UUID, ctx: AuthContext = Depends(get_auth_context), db: Session = Depends(get_db)):
    _voucher(voucher_id, ctx, db)
    doc = db.scalar(select(VoucherDocument).where(
        VoucherDocument.id == document_id,
        VoucherDocument.business_id == ctx.business_id,
        VoucherDocument.voucher_id == voucher_id,
    ))
    if doc is None:
        raise HTTPException(status_code=404, detail="Soporte no encontrado.")
    try:
        url = _storage().generate_presigned_url(
            "get_object",
            Params={"Bucket": BUCKET, "Key": doc.object_key, "ResponseContentDisposition": f'attachment; filename="{quote(doc.file_name)}"'},
            ExpiresIn=300,
            HttpMethod="GET",
        )
    except (BotoCoreError, ClientError) as exc:
        raise HTTPException(status_code=502, detail="No fue posible preparar la descarga.") from exc
    return {"url": url, "expires_in": 300}


@router.get("/{document_id}/download", summary="Descargar soporte de forma autenticada")
def download_document(
    voucher_id: uuid.UUID,
    document_id: uuid.UUID,
    ctx: AuthContext = Depends(get_auth_context),
    db: Session = Depends(get_db),
):
    """Transfiere el archivo por la API; el bucket permanece privado y no se expone una URL S3."""
    _voucher(voucher_id, ctx, db)
    doc = db.scalar(select(VoucherDocument).where(
        VoucherDocument.id == document_id,
        VoucherDocument.business_id == ctx.business_id,
        VoucherDocument.voucher_id == voucher_id,
    ))
    if doc is None:
        raise HTTPException(status_code=404, detail="Soporte no encontrado.")
    try:
        stored = _storage().get_object(Bucket=BUCKET, Key=doc.object_key)
        body = stored["Body"]
    except ClientError as exc:
        code = exc.response.get("Error", {}).get("Code", "")
        if code in {"404", "NoSuchKey", "NotFound"}:
            raise HTTPException(status_code=404, detail="El archivo no existe en el almacenamiento.") from exc
        raise HTTPException(status_code=502, detail="Neon Storage no permitió leer el documento.") from exc
    except (BotoCoreError, KeyError) as exc:
        raise HTTPException(status_code=502, detail="No fue posible recuperar el documento.") from exc

    safe_name = re.sub(r"[^A-Za-z0-9._-]", "_", doc.file_name)[:180] or "documento"
    headers = {
        "Content-Disposition": f"attachment; filename=\"{safe_name}\"; filename*=UTF-8''{quote(doc.file_name)}",
        "Content-Length": str(doc.size_bytes),
        "Cache-Control": "private, no-store",
        "X-Content-Type-Options": "nosniff",
    }
    return StreamingResponse(body.iter_chunks(chunk_size=64 * 1024), media_type=doc.content_type, headers=headers)
