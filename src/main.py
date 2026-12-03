"""CLV Retention Engine API entry point.

Run from the project root:
    uvicorn src.api.main:app --reload
"""
from src.api.main import app

__all__ = ["app"]
