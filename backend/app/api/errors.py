"""Every error response has the same shape: {"error": {"code", "message", "details"?}}."""

import logging

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse

from app.ai.client import AIError
from app.mcp.client import MCPNotAllowedError, MCPToolError, MCPUnavailableError
from app.services.chat import ConfirmationNotFound

log = logging.getLogger(__name__)

TOOL_ERROR_STATUS = {
    "not_found": 404,
    "invalid_argument": 422,
    "tool_error": 422,
    "confirmation_required": 409,
    "duplicate_id": 409,
    "corrupt_record": 409,
    "spreadsheet_busy": 503,
}


def error_response(status: int, error: dict) -> JSONResponse:
    return JSONResponse(status_code=status, content={"error": error})


def register_error_handlers(app: FastAPI) -> None:
    @app.exception_handler(MCPUnavailableError)
    async def mcp_unavailable(_: Request, e: MCPUnavailableError) -> JSONResponse:
        return error_response(503, e.to_dict())

    @app.exception_handler(MCPToolError)
    async def mcp_tool_error(_: Request, e: MCPToolError) -> JSONResponse:
        return error_response(TOOL_ERROR_STATUS.get(e.code, 500), e.to_dict())

    @app.exception_handler(MCPNotAllowedError)
    async def mcp_not_allowed(_: Request, e: MCPNotAllowedError) -> JSONResponse:
        return error_response(403, e.to_dict())

    @app.exception_handler(AIError)
    async def ai_error(_: Request, e: AIError) -> JSONResponse:
        return error_response(503, e.to_dict())

    @app.exception_handler(ConfirmationNotFound)
    async def confirmation_not_found(_: Request, e: ConfirmationNotFound) -> JSONResponse:
        message = "This confirmation does not exist, was already used, or has expired."
        return error_response(404, {"code": "confirmation_not_found", "message": message})

    @app.exception_handler(RequestValidationError)
    async def invalid_request(_: Request, e: RequestValidationError) -> JSONResponse:
        details = [
            {"field": ".".join(str(p) for p in err["loc"][1:]) or "body", "message": err["msg"]}
            for err in e.errors()
        ]
        first = details[0] if details else {"field": "body", "message": "invalid"}
        message = f"Invalid request: {first['field']}: {first['message']}"
        return error_response(
            422, {"code": "invalid_request", "message": message, "details": details}
        )

    @app.exception_handler(Exception)
    async def unexpected(request: Request, e: Exception) -> JSONResponse:
        log.exception("Unhandled error on %s %s", request.method, request.url.path)
        return error_response(
            500, {"code": "internal_error", "message": "Something went wrong on the server."}
        )
