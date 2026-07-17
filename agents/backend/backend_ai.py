"""
Backend AI

Generates the real backend implementation (Laravel, per the platform's stack)
for one endpoint of an approved APIContract. This is the agent that eventually
replaces API Contract AI's mock server for that endpoint — Integration Testing
is what confirms the real implementation still honors the contract Frontend AI
was built against (contract_validator.validate_response()).

Provider is injected (constructor argument), not imported directly — this is
what makes BackendAI testable without hitting a real LLM. Production code
constructs BackendAI(repo_root) with no provider arg and gets a real
ClaudeProvider; tests inject a FakeProvider instead.
"""
from pathlib import Path

from providers.claude import ClaudeProvider
from core.memory.project_memory import ProjectMemory


class BackendAI:
    def __init__(self, repo_root, provider=None):
        self.repo_root = Path(repo_root)
        self._provider = provider  # lazily defaults to ClaudeProvider — see provider property
        self.system_prompt = (Path(__file__).parent / "system_prompt.md").read_text()

    @property
    def provider(self):
        if self._provider is None:
            self._provider = ClaudeProvider()
        return self._provider

    def build_endpoint(self, project: str, contract, path: str, method: str) -> dict:
        """
        Generates backend code for one endpoint from an approved contract.
        Writes the result to projects/<project>/artifacts/backend/<slug>.php,
        records the decision in Project Memory, and returns the generated
        code plus where it was written.
        """
        if not contract.approved:
            raise RuntimeError(
                f"Cannot build against an unapproved contract for '{project}'. "
                f"API Contract AI must approve the spec first."
            )

        endpoint = contract.get_endpoint(path, method)
        prompt = self._build_prompt(project, endpoint)
        code = self.provider.generate(prompt, system=self.system_prompt)

        file_path = self._write_code(project, endpoint, code)

        ProjectMemory(self.repo_root, project).add_decision(
            f"Backend AI implemented {endpoint['method']} {endpoint['path']} -> {file_path.relative_to(self.repo_root)}",
            source="backend-ai",
        )

        return {
            "endpoint": endpoint,
            "file_path": str(file_path),
            "code": code,
            "prompt": prompt,
        }

    def _build_prompt(self, project: str, endpoint: dict) -> str:
        lines = [
            f"Project: {project}",
            f"Endpoint: {endpoint['method']} {endpoint['path']}",
            f"Summary: {endpoint['summary']}",
        ]
        if endpoint.get("request_schema"):
            lines.append(f"Request schema: {endpoint['request_schema']}")
        if endpoint.get("response_schema"):
            lines.append(f"Response schema (must match exactly — Integration Testing validates this): {endpoint['response_schema']}")
        lines.append(
            "\nWrite the Laravel controller method implementing this endpoint. "
            "The response must validate against the response schema above."
        )
        return "\n".join(lines)

    def _write_code(self, project: str, endpoint: dict, code: str) -> Path:
        slug = endpoint["path"].strip("/").replace("/", "_") or "root"
        file_path = (
            self.repo_root / "projects" / project / "artifacts" / "backend"
            / f"{endpoint['method'].lower()}_{slug}.php"
        )
        file_path.parent.mkdir(parents=True, exist_ok=True)
        file_path.write_text(code)
        return file_path
