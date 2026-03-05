"""
Punto de entrada de la aplicación FastAPI.
Ejecutar con: uvicorn main:app --reload
"""

from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.staticfiles import StaticFiles
from fastapi.middleware.gzip import GZipMiddleware

from database import init_db
from scheduler import start_scheduler, stop_scheduler
from routes import dashboard_router, analysis_router, sync_router


@asynccontextmanager
async def lifespan(app: FastAPI):
    # Startup
    init_db()
    start_scheduler()
    yield
    # Shutdown
    stop_scheduler()


app = FastAPI(
    title="Dashboard de Inventario",
    description="Consulta y análisis de discrepancias entre Shopify, Holded y Google Sheets.",
    version="1.0.0",
    lifespan=lifespan,
    docs_url="/api/docs",
    redoc_url=None,
)

app.add_middleware(GZipMiddleware, minimum_size=1000)
app.mount("/static", StaticFiles(directory="static"), name="static")

app.include_router(dashboard_router)
app.include_router(analysis_router)
app.include_router(sync_router)
