"""Turn client errors into JSON responses: {"error": {"code", "message", "details"?}}."""

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse

from app.ai.client import AIError
from app.mcp.client import MCPNotAllowedError, MCPToolError, MCPUnavailableError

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
