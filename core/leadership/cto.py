"""
CTO AI — the generic, reusable engine.

This is platform code (see IDENTITY.md): no client name, no fixed persona,
no scope baked in. A specific client's CTO AI (e.g. Jain, for My Chitti) is
this engine configured with that client's manifest, system_prompt.md, and
project scope — see clients/<name>/<agent>/ and load_cto_for_project() below.

Handles two things:
  1. chat() — a real conversation about a project's requirements/features,
     with project memory as context, each exchange durably recorded as a
     meeting_note so nothing said in chat is lost between sessions.
  2. compile_spec() — turns the accumulated conversation into one structured
     Markdown document and opens a human approval request. This does NOT
     automatically generate an API contract or trigger code generation —
     translating a freeform spec into structured endpoints for API Contract
     AI is still a human (or future agent) step. Overclaiming "approve and
     it builds itself" would be dishonest about what's actually implemented;
     see USER_MANUAL.md section 8 for the full real-vs-stub picture.
"""
import json
import time
from pathlib import Path

from providers.claude import ClaudeProvider
from core.memory.project_memory import ProjectMemory


class CTOEngine:
    def __init__(self, repo_root, name: str = "CTO AI", system_prompt: str = None, provider=None):
        self.repo_root = Path(repo_root)
        self.name = name
        self.system_prompt = system_prompt or "You are a CTO AI helping plan a software project."
        self._provider = provider

    @property
    def provider(self):
        if self._provider is None:
            self._provider = ClaudeProvider()
        return self._provider

    def chat(self, project: str, message: str, history_limit: int = 12) -> str:
        memory = ProjectMemory(self.repo_root, project)
        context = memory.summary(max_per_category=5)

        history = memory.get("meeting_notes")[-history_limit:]
        history_text = "\n".join(
            f"{'Founder' if h.get('role') == 'user' else self.name}: {h['content']}"
            for h in history
        )

        prompt = (
            f"Project context so far:\n{context}\n\n"
            f"Conversation so far:\n{history_text or '(nothing yet — this is the first message)'}\n\n"
            f"Founder: {message}\n\n{self.name}:"
        )

        reply = self.provider.generate(prompt, system=self.system_prompt)

        memory.add_meeting_note(message, source="founder", role="user")
        memory.add_meeting_note(reply, source=self.name.lower().replace(" ", "-"), role="assistant")

        return reply

    def compile_spec(self, project: str, task_id: str = None) -> dict:
        memory = ProjectMemory(self.repo_root, project)
        notes = memory.get("meeting_notes")

        if not notes:
            raise RuntimeError(f"No chat history to compile for project '{project}' — have a conversation first.")

        task_id = task_id or f"spec-{int(time.time())}"

        transcript = "\n".join(
            f"{'Founder' if n.get('role') == 'user' else self.name}: {n['content']}"
            for n in notes
        )

        compile_prompt = (
            "Compile the following planning conversation into one structured Markdown "
            "specification document. Include sections for: Overview, Features, UI/Screens, "
            "Data & Requirements, Open Questions/Decisions Needed, and Out of Scope. "
            "Be concrete and concise — this document is what gets reviewed for approval "
            "before implementation starts.\n\n"
            f"Conversation:\n{transcript}"
        )

        spec_content = self.provider.generate(
            compile_prompt,
            system=f"You are {self.name}, compiling a planning conversation into a clear spec document.",
        )

        spec_path = self.repo_root / "projects" / project / "artifacts" / "specs" / f"{task_id}.md"
        spec_path.parent.mkdir(parents=True, exist_ok=True)
        spec_path.write_text(spec_content)

        memory.add_requirement(
            f"Spec compiled from chat and submitted for approval: {spec_path.name}",
            source=self.name.lower().replace(" ", "-"),
            task_id=task_id,
        )

        return {
            "task_id": task_id,
            "spec_path": str(spec_path),
            "spec_content": spec_content,
        }


def load_cto_for_project(repo_root, project: str, provider=None) -> CTOEngine:
    """
    Reads the project's config.json 'cto_instance' field, finds that agent's
    manifest under clients/**/manifest.json, and returns a CTOEngine configured
    with that instance's real name and system prompt — e.g. 'jain-cto-ai' ->
    Jain, loaded from clients/my_chitti/cto_jain/.

    Falls back to a generic, unnamed 'CTO AI' if the project has no
    cto_instance set — this is intentional: a project without a named client
    owner shouldn't silently inherit Jain's identity.
    """
    repo_root = Path(repo_root)
    config_path = repo_root / "projects" / project / "config.json"
    cto_instance = None
    if config_path.is_file():
        cto_instance = json.loads(config_path.read_text()).get("cto_instance")

    if not cto_instance:
        return CTOEngine(repo_root, name="CTO AI", provider=provider)

    import glob
    for manifest_path in glob.glob(str(repo_root / "clients" / "**" / "manifest.json"), recursive=True):
        manifest = json.loads(Path(manifest_path).read_text())
        if manifest["id"] == cto_instance:
            agent_dir = Path(manifest_path).parent
            prompt_path = agent_dir / "system_prompt.md"
            system_prompt = prompt_path.read_text() if prompt_path.is_file() else None
            return CTOEngine(repo_root, name=manifest["name"], system_prompt=system_prompt, provider=provider)

    raise ValueError(f"Project '{project}' references cto_instance '{cto_instance}', but no matching manifest was found under clients/.")
