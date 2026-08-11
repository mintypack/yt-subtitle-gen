from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.db import crud
from app.db.session import get_db
from app.schemas.settings import ConnectionTestResult, SettingsIn, SettingsOut, to_settings_out
from app.services.llm import LLMClient, client_from_settings  # noqa: F401  (patched in tests)

router = APIRouter(tags=["settings"])


@router.get("/settings", response_model=SettingsOut)
def read_settings(db: Session = Depends(get_db)) -> SettingsOut:
    return to_settings_out(crud.get_settings(db))


@router.put("/settings", response_model=SettingsOut)
def write_settings(body: SettingsIn, db: Session = Depends(get_db)) -> SettingsOut:
    """Save the settings document. Leave the api key out to keep the stored one."""
    return to_settings_out(crud.save_settings(db, body))


@router.post("/settings/test-connection", response_model=ConnectionTestResult)
async def test_connection(db: Session = Depends(get_db)) -> ConnectionTestResult:
    """Check the saved provider endpoint and credentials."""
    return await client_from_settings(crud.get_settings(db)).test_connection()
