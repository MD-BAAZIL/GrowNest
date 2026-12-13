"""Public tunnel target. The main API process owns schema setup and the worker."""

from fastapi import FastAPI
from .channel_routes import router

app = FastAPI(openapi_url=None, docs_url=None, redoc_url=None)
app.include_router(router)
