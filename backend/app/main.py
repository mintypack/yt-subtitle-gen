import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api import jobs, meta, settings as settings_api, videos
from app.api.errors import install_handlers
from app.config import settings
from app.db import crud
from app.db.session import SessionLocal, init_db
from app.worker import pipeline
from app.worker.queue import job_queue


# uvicorn only configures its own loggers, so without a handler on the root
# logger everything the app logs is dropped and a failed job leaves no trace
# outside its database row.
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s %(levelname)s %(name)s: %(message)s",
)
# httpx logs a line per request, which is one per translation batch.
logging.getLogger("httpx").setLevel(logging.WARNING)


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Create the tables and run the job worker for as long as the app lives."""
    init_db()
    with SessionLocal() as db:
        crud.fail_interrupted(db)
    settings.make_dirs()
    job_queue.runner = pipeline.run_job
    job_queue.start()
    yield
    await job_queue.stop()


app = FastAPI(title="Transcribe things", lifespan=lifespan)

app.add_middleware(
    CORSMiddleware,
    allow_origins=[settings.frontend_origin],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

install_handlers(app)

app.include_router(videos.router, prefix="/api")
app.include_router(jobs.router, prefix="/api")
app.include_router(settings_api.router, prefix="/api")
app.include_router(meta.router, prefix="/api")


@app.get("/api/health")
def health() -> dict:
    return {"ok": True}
