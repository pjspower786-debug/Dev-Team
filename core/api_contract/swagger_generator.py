"""
Generates a proper OpenAPI 3.0 document from an APIContract's endpoint list.
This is what a real frontend tool (Swagger UI, Postman, an actual frontend
codegen step) would consume — not a custom internal format.
"""


def generate(contract) -> dict:
    """contract: an APIContract instance (see api_contract.py)."""
    spec = {
        "openapi": "3.0.3",
        "info": {
            "title": contract.title,
            "version": contract.version,
        },
        "paths": {},
    }

    for endpoint in contract.endpoints:
        path = endpoint["path"]
        method = endpoint["method"].lower()

        operation = {
            "summary": endpoint["summary"],
            "responses": {
                "200": {
                    "description": "Successful response",
                }
            },
        }

        if endpoint.get("response_schema"):
            operation["responses"]["200"]["content"] = {
                "application/json": {"schema": endpoint["response_schema"]}
            }

        if endpoint.get("request_schema"):
            operation["requestBody"] = {
                "required": True,
                "content": {
                    "application/json": {"schema": endpoint["request_schema"]}
                },
            }

        spec["paths"].setdefault(path, {})[method] = operation

    return spec
