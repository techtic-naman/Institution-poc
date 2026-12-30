import logging
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles
from sqlalchemy.exc import SQLAlchemyError

from app import migrate
from app.config import settings
from app.db import SessionLocal, engine
from app.routers import cases, enquiries, shared
from app.seed import seed_if_empty

logger = logging.getLogger("app")
WEBSITE = Path(__file__).resolve().parents[2] / "frontend" / "dist"


@asynccontextmanager
async def lifespan(_: FastAPI):
    migrate.upgrade(engine)
    with SessionLocal() as db:
        seed_if_empty(db)
    yield


# The API docs page is open to anyone, so it exists only on a developer's machine.
local = settings.app_env == "local"
app = FastAPI(
    title=settings.app_name,
    lifespan=lifespan,
    docs_url="/docs" if local else None,
    redoc_url=None,
    openapi_url="/openapi.json" if local else None,
)
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins,
    allow_methods=["*"],
    allow_headers=["*"],
)
app.include_router(shared.router)
app.include_router(enquiries.router)
app.include_router(cases.router)


@app.exception_handler(SQLAlchemyError)
def database_error(request: Request, exc: SQLAlchemyError) -> JSONResponse:
    # Only the error type is logged: the full message can contain enquiry or case text.
    logger.error("Database error on %s %s: %s", request.method, request.url.path, type(exc).__name__)
    return JSONResponse({"detail": "The database is not available. Nothing was saved. Try again."}, 503)


@app.get("/api/health")
def health() -> dict[str, str]:
    return {"status": "ok", "app": settings.app_name}


def serve_website(to: FastAPI, folder: Path) -> None:
    """Serve the built frontend from this app, so a server needs only one port."""
    if (folder / "index.html").is_file():
        to.mount("/", StaticFiles(directory=folder, html=True), name="website")
    else:
        logger.warning("No website build in %s. Only the API is served. Run: npm run build", folder)


# Locally the Vite dev server shows the current code. Mounted last, so it never hides an API route.
if not local:
    serve_website(app, WEBSITE)
