"""One error shape for every response (specs/api/04_foundation.md):
{"error": {"code": "<snake_case>", "message": "<plain sentence>", "details": <obj|null>, "request_id": "<id>"}}
"""
from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException as StarletteHTTPException

from .request_id import current_request_id

SAFE_500 = "Something went wrong. Please try again."

CODES = {400: "bad_request", 401: "not_authenticated", 403: "forbidden", 404: "not_found",
         405: "method_not_allowed", 409: "conflict", 413: "too_large", 422: "validation_error", 423: "locked",
         429: "too_many_requests", 500: "internal_error", 502: "bad_gateway", 503: "service_unavailable"}
DEFAULT_MESSAGES = {404: "Not found.", 405: "This method is not allowed here.", 401: "Please sign in.",
                    403: "You do not have access to this."}


class AppError(Exception):
    def __init__(self, code: str, message: str, status: int = 400, details: dict | list | None = None,
                 headers: dict | None = None):
        super().__init__(message)
        self.code, self.message, self.status, self.details, self.headers = code, message, status, details, headers


def error_body(code: str, message: str, details=None) -> dict:
    return {"error": {"code": code, "message": message, "details": details, "request_id": current_request_id()}}


def error_response(status: int, code: str, message: str, details=None, headers=None) -> JSONResponse:
    return JSONResponse(error_body(code, message, details), status_code=status, headers=headers)


def _sentence(text: str) -> str:
    text = (text or "").strip()
    if not text:
        return text
    text = text[0].upper() + text[1:]
    return text if text.endswith((".", "!", "?")) else text + "."


def install(app: FastAPI) -> None:
    @app.exception_handler(AppError)
    async def _app_error(request: Request, exc: AppError):
        return error_response(exc.status, exc.code, _sentence(exc.message), exc.details, headers=exc.headers)

    @app.exception_handler(StarletteHTTPException)
    async def _http_error(request: Request, exc: StarletteHTTPException):
        message = exc.detail if isinstance(exc.detail, str) and exc.detail not in ("Not Found", "Method Not Allowed") \
            else DEFAULT_MESSAGES.get(exc.status_code, "The request could not be completed.")
        return error_response(exc.status_code, CODES.get(exc.status_code, "error"), _sentence(message),
                              headers=getattr(exc, "headers", None))

    @app.exception_handler(RequestValidationError)
    async def _validation_error(request: Request, exc: RequestValidationError):
        fields = []
        for e in exc.errors():
            loc = [str(p) for p in e.get("loc", ()) if p not in ("body", "query", "path", "header", "cookie")]
            fields.append({"field": ".".join(loc) or None,
                           "message": str(e.get("msg", "")).removeprefix("Value error, ")})
        first = fields[0] if fields else {"field": None, "message": "invalid value"}
        message = f"{first['field']}: {first['message']}" if first["field"] else first["message"]
        return error_response(422, "validation_error", _sentence(message), {"fields": fields})
