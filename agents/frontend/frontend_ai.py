"""
Frontend AI

Generates a React/Next.js component for one endpoint of an approved
APIContract, built against API Contract AI's mock server (core/api_contract/mock_server.py)
rather than waiting for Backend AI's real implementation — this is the actual
parallel-development unlock in practice, not just in the dependency graph.

Provider is injected, same pattern as BackendAI — real ClaudeProvider in
production, a fake in tests.
"""
from pathlib import Path

from providers.claude import ClaudeProvider
from core.memory.project_memory import ProjectMemory


class FrontendAI:
    def __init__(self, repo_root, provider=None):
        self.repo_root = Path(repo_root)
        self._provider = provider
        self.system_prompt = (Path(__file__).parent / "system_prompt.md").read_text()

    @property
    def provider(self):
        if self._provider is None:
            self._provider = ClaudeProvider()
        return self._provider

    def build_component(self, project: str, contract, path: str, method: str) -> dict:
        """
        Generates a React component for one endpoint, built against the mock
        server's example_response — not against Backend AI's real (possibly
        not-yet-written) implementation. Writes to
        projects/<project>/artifacts/frontend/<Slug>.jsx.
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
            f"Frontend AI implemented a component for {endpoint['method']} {endpoint['path']} "
            f"(built against mock server) -> {file_path.relative_to(self.repo_root)}",
            source="frontend-ai",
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
            "\nThis endpoint's real backend may not exist yet — build against "
            "the mock server, which returns this example response:",
            str(endpoint.get("example_response", "(no example provided — infer a reasonable shape from the response_schema)")),
        ]
        if endpoint.get("request_schema"):
            lines.append(f"\nRequest schema (for any form/inputs this component sends): {endpoint['request_schema']}")
        lines.append(
            "\nWrite a React functional component that calls this endpoint and "
            "renders the result. Point requests at the mock server during development."
        )
        return "\n".join(lines)

    def _write_code(self, project: str, endpoint: dict, code: str) -> Path:
        slug = endpoint["path"].strip("/").replace("/", "_") or "Root"
        component_name = "".join(part.capitalize() for part in slug.split("_"))
        file_path = (
            self.repo_root / "projects" / project / "artifacts" / "frontend"
            / f"{component_name}.jsx"
        )
        file_path.parent.mkdir(parents=True, exist_ok=True)
        file_path.write_text(code)
        return file_path
