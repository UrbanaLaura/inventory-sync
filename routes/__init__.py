from routes.dashboard import router as dashboard_router
from routes.analysis import router as analysis_router
from routes.sync import router as sync_router

__all__ = ["dashboard_router", "analysis_router", "sync_router"]
