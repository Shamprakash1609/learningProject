import logging
from contextlib import asynccontextmanager

from database.databasemanager import init_db
from fastapi import FastAPI, HTTPException, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from helpers.config import settings
from routes import (
    approval_routes,
    auth_routes,
    project_routes,
    report_routes,
    timesheet_routes,
    user_routes,
)

logger = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Initialize database tables on application startup using global DatabaseManager."""
    init_db()
    yield


app = FastAPI(
    title="Employee Timesheet Management System",
    description="Enterprise-inspired Employee Timesheet Management API built with FastAPI and SQLAlchemy.",
    version="1.0.0",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.CORS_ORIGINS,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.exception_handler(HTTPException)
async def http_exception_handler(request: Request, exc: HTTPException):
    return JSONResponse(
        status_code=exc.status_code,
        content={"detail": exc.detail},
    )


@app.exception_handler(Exception)
async def unhandled_exception_handler(request: Request, exc: Exception):
    logger.exception(
        "Unhandled API exception at %s %s", request.method, request.url.path
    )
    return JSONResponse(
        status_code=500,
        content={"detail": "An unexpected internal server error occurred."},
    )


app.include_router(auth_routes.router, prefix=settings.API_URL)
app.include_router(user_routes.router, prefix=settings.API_URL)
app.include_router(project_routes.router, prefix=settings.API_URL)
app.include_router(timesheet_routes.router, prefix=settings.API_URL)
app.include_router(approval_routes.router, prefix=settings.API_URL)
app.include_router(report_routes.router, prefix=settings.API_URL)


@app.get("/", tags=["Health"])
def health_check():
    """Root health-check endpoint."""
    return {
        "status": "healthy",
        "service": "Employee Timesheet Management System",
        "api_prefix": settings.API_URL,
    }
