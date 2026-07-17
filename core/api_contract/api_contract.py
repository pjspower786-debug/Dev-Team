"""
API Contract AI

Defines the API spec before Backend AI or Frontend AI starts building, so both
build against the same contract instead of drifting apart. Once approved, this
is what unlocks the parallel workflow: Backend builds the real API, Frontend
builds against the mock server (mock_server.py) generated from the same contract.

An APIContract is the domain object: a project's list of endpoints, each with
a request/response JSON Schema. swagger_generator.py turns it into a proper
OpenAPI 3.0 document; contract_validator.py checks payloads against it;
mock_server.py serves it as a runnable FastAPI app.

Persisted to projects/<project>/artifacts/api_contract.json — the artifacts/
folder already existed in the locked V3 structure for exactly this kind of
generated, reviewable output.
"""
import json
import time
from pathlib import Path


class APIContract:
    def __init__(self, project: str, title: str = None, version: str = "1.0.0"):
        self.project = project
        self.title = title or f"{project} API"
        self.version = version
        self.endpoints = []
        self.approved = False
        self.approved_by = None
        self.approved_at = None

    def define_endpoint(
        self, path: str, method: str, summary: str,
        request_schema: dict = None, response_schema: dict = None,
        example_response: dict = None,
    ) -> dict:
        """
        request_schema / response_schema: JSON Schema dicts (see contract_validator.py).
        example_response: a concrete example matching response_schema — this is what
        mock_server.py returns when Frontend AI hits this endpoint before Backend
        AI has actually built it.
        """
        if self.approved:
            raise RuntimeError(
                f"Contract for '{self.project}' is already approved — endpoints are frozen. "
                f"Start a new contract version instead of mutating an approved one."
            )

        method = method.upper()
        entry = {
            "path": path,
            "method": method,
            "summary": summary,
            "request_schema": request_schema,
            "response_schema": response_schema,
            "example_response": example_response,
        }
        self.endpoints.append(entry)
        return entry

    def get_endpoint(self, path: str, method: str) -> dict:
        method = method.upper()
        for e in self.endpoints:
            if e["path"] == path and e["method"] == method:
                return e
        raise KeyError(f"No endpoint defined for {method} {path}")

    def approve(self, approved_by: str):
        if not self.endpoints:
            raise RuntimeError("Cannot approve a contract with zero endpoints defined.")
        self.approved = True
        self.approved_by = approved_by
        self.approved_at = time.time()

    def to_dict(self) -> dict:
        return {
            "project": self.project,
            "title": self.title,
            "version": self.version,
            "approved": self.approved,
            "approved_by": self.approved_by,
            "approved_at": self.approved_at,
            "endpoints": self.endpoints,
        }

    @classmethod
    def from_dict(cls, data: dict) -> "APIContract":
        contract = cls(data["project"], title=data.get("title"), version=data.get("version", "1.0.0"))
        contract.endpoints = data.get("endpoints", [])
        contract.approved = data.get("approved", False)
        contract.approved_by = data.get("approved_by")
        contract.approved_at = data.get("approved_at")
        return contract

    def _artifact_path(self, repo_root) -> Path:
        return Path(repo_root) / "projects" / self.project / "artifacts" / "api_contract.json"

    def save(self, repo_root) -> Path:
        path = self._artifact_path(repo_root)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(self.to_dict(), indent=2))
        return path

    @classmethod
    def load(cls, repo_root, project: str) -> "APIContract":
        path = Path(repo_root) / "projects" / project / "artifacts" / "api_contract.json"
        if not path.exists():
            raise FileNotFoundError(f"No API contract saved yet for project '{project}' at {path}")
        return cls.from_dict(json.loads(path.read_text()))
