"""
Orchestrator/Coordinator AI

Entry point for all work. Every request is classified, checked against
dependency_manager's rules, routed via task_router's Capability Registry,
gated through approval_manager if needed, and tracked through state_manager
until completion.

This ties together the previously-separate pieces (task_router, dependency_manager,
approval_manager, conflict_resolver, state_manager) into one real flow. Agent
*execution* itself is intentionally out of scope here — dispatch() hands off to
the routed agent and reports whether that agent actually has a working
implementation yet, or is still a stub. Most are still stubs; that's expected
at this stage and dispatch() says so honestly rather than pretending to run them.
"""
from pathlib import Path

from .task_router import TaskRouter, NoCapableAgentError
from .dependency_manager import DependencyManager
from .approval_manager import ApprovalManager
from .conflict_resolver import ConflictResolver
from .state_manager import StateManager
from core.memory.project_memory import ProjectMemory
from agents.testing.integration_test_ai.integration_test_ai import IntegrationTestAI


class Orchestrator:
    def __init__(self, repo_root: str | Path):
        self.repo_root = Path(repo_root)
        self.task_router = TaskRouter(self.repo_root)
        self.dependency_manager = DependencyManager()
        self.approval_manager = ApprovalManager(self.repo_root)
        self.state_manager = StateManager(self.repo_root)
        self.registry = self.task_router.load_registry()
        self._memory_instances = {}
        self.conflict_resolver = ConflictResolver(self.repo_root, project_memory_factory=self.memory)

    def memory(self, project: str) -> ProjectMemory:
        """One ProjectMemory instance per project, cached — matches the 'one instance
        per project' design, not a shared memory across every project."""
        if project not in self._memory_instances:
            self._memory_instances[project] = ProjectMemory(self.repo_root, project)
        return self._memory_instances[project]

    def intake(self, project: str, task_id: str, task_type: str, required_capability: str, summary: str) -> dict:
        """
        Classifies and records a new request. Does not dispatch yet — that's a
        separate call, so a human/CTO AI can inspect state before work starts.

        task_type: used for dependency rules (e.g. "backend_ai", "frontend_ai")
                    and approval-gate matching (e.g. "db_migration").
        required_capability: what task_router matches against agent manifests
                    (e.g. "laravel", "rest_api").
        """
        completed = self.state_manager.completed_states(project)
        can_start = self.dependency_manager.can_start(task_type, completed)

        state = "not_started" if can_start else "blocked"
        record = self.state_manager.set_state(
            project, task_id, state,
            task_type=task_type,
            required_capability=required_capability,
            summary=summary,
        )

        if not can_start:
            from .dependency_manager import DEPENDENCY_RULES
            required = DEPENDENCY_RULES.get(task_type, [])
            record["blocked_reason"] = (
                f"Dependency rules for '{task_type}' require {required}, "
                f"but this project currently has: {sorted(completed) or 'nothing'}."
            )

        return record

    def dispatch(self, project: str, task_id: str) -> dict:
        """
        Routes the task to a capable agent and, if the task type requires
        approval, opens an approval request instead of proceeding.
        """
        task = self.state_manager.get_state(project, task_id)
        if task is None:
            raise ValueError(f"No task '{task_id}' found for project '{project}'. Call intake() first.")

        if task["state"] == "blocked":
            return {**task, "dispatch_result": "still blocked — dependencies not satisfied"}

        if self.approval_manager.requires_approval(task["task_type"]):
            approval = self.approval_manager.request_approval(
                project, task_id, task["task_type"], task["summary"]
            )
            self.state_manager.set_state(project, task_id, "in_review")
            self.memory(project).add_decision(
                f"Task '{task_id}' ({task['task_type']}) requires human approval before proceeding: {task['summary']}",
                source="orchestrator",
                task_id=task_id,
            )
            return {**task, "dispatch_result": "awaiting human approval", "approval": approval}

        try:
            agent_id = self.task_router.route(task["required_capability"], self.registry)
        except NoCapableAgentError as e:
            self.state_manager.set_state(project, task_id, "blocked", blocked_reason=str(e))
            return {**task, "dispatch_result": f"routing failed: {e}"}

        agent_manifest = self.registry[agent_id]
        implemented = self.agent_is_implemented(agent_manifest)

        if not implemented:
            self.state_manager.set_state(
                project, task_id, "blocked",
                routed_to=agent_id,
                blocked_reason=f"'{agent_id}' is routed correctly but has no working implementation yet (still a stub).",
            )
            return {
                **task,
                "dispatch_result": f"routed to '{agent_id}', but that agent isn't implemented yet",
                "routed_to": agent_id,
            }

        self.state_manager.set_state(project, task_id, "in_progress", routed_to=agent_id)
        return {**task, "dispatch_result": f"dispatched to '{agent_id}'", "routed_to": agent_id}

    def approve_api_contract(self, project: str, task_id: str, contract, approved_by: str):
        """
        Approves an APIContract, persists it, and marks both dependency flags
        that dependency_manager.can_start() checks: 'api_contract_approved'
        (unblocks Backend AI) and 'mock_server_ready' (the second, additional
        flag Frontend AI needs). Both are satisfied together deliberately —
        the mock server is generated automatically from the approved contract
        (see mock_server.py), there's no separate manual deployment step that
        would justify treating them as independently-timed events.
        """
        contract.approve(approved_by)
        saved_path = contract.save(self.repo_root)

        self.state_manager.set_state(
            project, task_id, "approved",
            satisfies_flag=["api_contract_approved", "mock_server_ready"],
            approved_by=approved_by,
            artifact=str(saved_path.relative_to(self.repo_root)),
        )

        self.memory(project).add_api_contract_ref(
            f"API contract v{contract.version} approved by {approved_by} "
            f"({len(contract.endpoints)} endpoints): {', '.join(e['path'] for e in contract.endpoints)}",
            source="api-contract-ai",
            task_id=task_id,
        )

        return contract

    def run_integration_tests(self, project: str, task_id: str, contract, path: str, method: str,
                               backend_file: str = None, frontend_file: str = None) -> dict:
        """
        Runs Integration Testing AI and, on pass, marks 'integration_testing_complete' —
        the flag dependency_manager.can_start() checks before Security Testing may begin.
        On failure, the task stays blocked with the failing checks recorded, rather than
        silently letting Security Testing start against unverified work.
        """
        from agents.testing.integration_test_ai.integration_test_ai import IntegrationTestAI

        report = IntegrationTestAI(self.repo_root).run(
            project, task_id, contract, path, method,
            backend_file=backend_file, frontend_file=frontend_file,
        )

        if report["passed"]:
            self.state_manager.set_state(
                project, task_id, "approved",
                satisfies_flag="integration_testing_complete",
                report_path=report["report_path"],
            )
        else:
            failed = [c["name"] for c in report["checks"] if not c["passed"]]
            self.state_manager.set_state(
                project, task_id, "blocked",
                blocked_reason=f"Integration tests failed: {', '.join(failed)}",
                report_path=report["report_path"],
            )

        return report

    def commit_and_open_pr(self, project: str, task_id: str, agent_result: dict, pr_title: str = None, git_ai=None) -> dict:
        """
        Hands an agent's generated output (BackendAI/FrontendAI's return dict)
        to Git AI: branch, commit, PR. Marks the task 'in_review' once the PR
        is open, since Code Review AI is what moves it forward from here.

        git_ai: optional injected GitAI instance (same pattern as Provider
        injection elsewhere) — production leaves this unset and gets a real
        GitAI wired to a real GitHubPRClient; tests inject one wired to a
        FakePRClient instead.
        """
        if git_ai is None:
            from agents.git.git_ai.git_ai import GitAI
            git_ai = GitAI(self.repo_root)

        result = git_ai.commit_agent_output(project, task_id, agent_result, pr_title=pr_title)

        self.state_manager.set_state(
            project, task_id, "in_review",
            branch=result["branch"], commit=result["commit"], pr_url=result["pr"]["url"],
        )
        return result

    def agent_is_implemented(self, manifest: dict) -> bool:
        """
        Honest check, not a guess: an agent counts as 'implemented' if any
        top-level .py file in its folder (main implementation + tools.py, but
        not tests/) contains more than just a docstring stub. Cheap heuristic —
        replace with a real capability probe once agents expose a health-check.

        Deliberately scans by folder contents rather than assuming a filename
        (e.g. guessing agent_dir.name + '.py') — that assumption silently broke
        for every flat single-agent folder, where the folder is named 'backend'
        but the file is 'backend_ai.py', not 'backend.py'. Falls back to
        manifest['engine'] for agents like Jain, whose actual implementation
        lives in a shared platform engine outside their own client-owned folder.
        """
        source = manifest.get("_source")
        candidate_files = []

        if source:
            agent_dir = (self.repo_root / source).parent
            candidate_files.extend(sorted(agent_dir.glob("*.py")))

        engine = manifest.get("engine")
        if engine:
            candidate_files.append(self.repo_root / Path(engine.replace(".", "/") + ".py"))

        for path in candidate_files:
            if not path.is_file():
                continue
            content = path.read_text()
            code_lines = [
                line for line in content.splitlines()
                if line.strip() and not line.strip().startswith('"""') and not line.strip().startswith("#")
            ]
            # A pure docstring stub is just the triple-quoted block; anything
            # with real class/def bodies beyond that has more non-comment lines.
            if len(code_lines) > 3:
                return True
        return False
