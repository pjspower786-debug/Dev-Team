"""Loads and instantiates reusable workflow templates from /workflows (e.g. new_feature.yaml, bug_fix.yaml)."""


class WorkflowEngine:
    def load(self, workflow_name: str) -> dict:
        raise NotImplementedError

    def instantiate(self, workflow_name: str, context: dict):
        raise NotImplementedError
