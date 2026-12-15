from fastapi import APIRouter

router = APIRouter(tags=["Sistema"])


@router.get("/health", summary="Estado de la API")
def health() -> dict[str, str]:
    return {"status": "ok", "service": "aquaconta-api", "version": "0.1.0"}
