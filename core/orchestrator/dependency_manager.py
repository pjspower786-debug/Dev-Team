"""
Enforces the V3 dependency rules (controlled parallelism, not full serial):

Database AI          -> after: requirements approved
API Contract AI       -> after: database schema approved
Backend AI            -> after: API contract approved
Frontend AI            -> after: API contract approved + mock server ready (parallel with Backend AI)
Integration Testing   -> after: Backend AI AND Frontend AI complete
Security Testing      -> after: Integration Testing complete
Code Review            -> after: Security Testing complete
Release Manager AI    -> after: Code Review complete AND Human Approval Gate sign-off
"""

DEPENDENCY_RULES = {
    "database_ai": ["requirements_approved"],
    "api_contract_ai": ["database_schema_approved"],
    "backend_ai": ["api_contract_approved"],
    "frontend_ai": ["api_contract_approved", "mock_server_ready"],
    "integration_testing": ["backend_ai_complete", "frontend_ai_complete"],
    "security_testing": ["integration_testing_complete"],
    "code_review": ["security_testing_complete"],
    "release_manager_ai": ["code_review_complete", "human_approval_granted"],
}


class DependencyManager:
    def can_start(self, task_name: str, completed_states: set) -> bool:
        required = DEPENDENCY_RULES.get(task_name, [])
        return all(r in completed_states for r in required)
