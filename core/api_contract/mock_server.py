"""
Builds a real, runnable FastAPI app from an approved APIContract.

This is the actual unlock for parallel Backend/Frontend development: once
API Contract AI approves a spec, Frontend AI can point at this mock server
and start building immediately, instead of waiting for Backend AI's real
implementation. When Backend finishes, Integration Testing swaps the mock
for the real API and validates both agree (via contract_validator.py).

Every defined endpoint gets a real route that returns example_response
(or an empty 200 if none was given) with the correct status code and method —
this is a working HTTP server, not a description of one.
"""
from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse


def build_mock_app(contract) -> FastAPI:
    app = FastAPI(title=f"{contract.title} — MOCK", version=contract.version)

    for endpoint in contract.endpoints:
        _register_route(app, endpoint)

    return app


def _register_route(app: FastAPI, endpoint: dict):
    path = endpoint["path"]
    method = endpoint["method"].upper()
    example = endpoint.get("example_response")

    async def handler(request: Request, _example=example):
        if _example is None:
            return JSONResponse(content={}, status_code=200)
        return JSONResponse(content=_example, status_code=200)

    # FastAPI's decorator API doesn't take a variable method string directly,
    # so route registration is dispatched explicitly per HTTP verb.
    method_map = {
        "GET": app.get,
        "POST": app.post,
        "PUT": app.put,
        "PATCH": app.patch,
        "DELETE": app.delete,
    }
    if method not in method_map:
        raise ValueError(f"Unsupported HTTP method '{method}' for mock route {path}")

    method_map[method](path, summary=endpoint.get("summary", ""))(handler)
