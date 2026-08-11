from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.api.errors import ApiError
from app.db import crud
from app.db.session import get_db
from app.languages import LANGUAGES
from app.schemas.meta import Language
from app.schemas.settings import ModelInfo
from app.services.llm import LLMClient, LLMError, client_from_settings  # noqa: F401

router = APIRouter(tags=["meta"])


@router.get("/models", response_model=list[ModelInfo])
async def list_models(db: Session = Depends(get_db)) -> list[ModelInfo]:
    """Model catalogue from the configured provider, for the model pickers."""
    try:
        return await client_from_settings(crud.get_settings(db)).list_models()
    except LLMError as exc:
        raise ApiError(502, "provider_error", str(exc)) from exc


@router.get("/languages", response_model=list[Language])
def list_languages() -> list[Language]:
    """Languages offered in the source and target pickers."""
    return [Language(code=code, name=name) for code, name in LANGUAGES]
