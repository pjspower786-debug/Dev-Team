"""
Base interface every LLM provider adapter implements, so agents (Backend AI,
Frontend AI, etc.) call provider.generate(...) without knowing or caring
whether it's Claude, GPT, Gemini, or a local Ollama model underneath.

Agents receive a Provider instance via constructor injection rather than
importing a concrete provider directly — this is also what makes agents
testable without hitting a real API (see FakeProvider pattern used in
agents/*/tests/, injected in place of ClaudeProvider).
"""
from abc import ABC, abstractmethod


class Provider(ABC):
    @abstractmethod
    def generate(self, prompt: str, system: str = None, max_tokens: int = 4096) -> str:
        """Returns the raw text completion for a prompt. Implementations own
        their own retry/error handling; callers get either a string or a
        raised exception, never a silent empty response."""
        raise NotImplementedError
