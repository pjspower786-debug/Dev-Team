"""
Validates a request or response payload against an APIContract endpoint's
JSON Schema. This is what Integration Testing runs once Backend AI's real
implementation replaces the mock — confirming the real API actually honors
the contract Frontend AI was built against.
"""
from jsonschema import validate, ValidationError


def validate_request(contract, path: str, method: str, payload: dict) -> tuple[bool, str]:
    return _validate_against(contract, path, method, payload, "request_schema")


def validate_response(contract, path: str, method: str, payload: dict) -> tuple[bool, str]:
    return _validate_against(contract, path, method, payload, "response_schema")


def _validate_against(contract, path: str, method: str, payload: dict, schema_key: str) -> tuple[bool, str]:
    endpoint = contract.get_endpoint(path, method)
    schema = endpoint.get(schema_key)

    if schema is None:
        # No schema defined for this direction — nothing to validate against.
        # Not an error: some endpoints (e.g. GET with no body) legitimately have none.
        return True, ""

    try:
        validate(instance=payload, schema=schema)
        return True, ""
    except ValidationError as e:
        return False, e.message
