"""Maps service errors to HTTP responses in FastAPI's default error format."""

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse

from app.market import TickerError
from app.services import NotFoundError, TradingError


async def _bad_request(_request: Request, exc: Exception) -> JSONResponse:
    return JSONResponse({"detail": str(exc)}, status_code=400)


async def _not_found(_request: Request, exc: Exception) -> JSONResponse:
    return JSONResponse({"detail": str(exc)}, status_code=404)


def register_error_handlers(app: FastAPI) -> None:
    app.add_exception_handler(TradingError, _bad_request)
    app.add_exception_handler(TickerError, _bad_request)
    app.add_exception_handler(NotFoundError, _not_found)
