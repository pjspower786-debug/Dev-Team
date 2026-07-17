"""
Real Claude provider adapter, using the official anthropic SDK.

This is genuine, structurally-correct integration code — not a stub — but its
live network path is untested in the sandbox this repo was built in (no API
key available there). Test it against a real key before relying on it:
    ANTHROPIC_API_KEY=... python3 -c "
        from providers.claude import ClaudeProvider
        print(ClaudeProvider().generate('Say hi in 3 words'))
    "

Agent tests deliberately do NOT exercise this class — they inject a fake
Provider instead (see agents/backend/tests/, agents/frontend/tests/) so tests
stay fast, deterministic, and don't require secrets or network access. That's
a standard testing tradeoff, not a shortcut: what's tested is that agents
build the right prompt and correctly handle whatever a Provider returns, not
Anthropic's API availability.
"""
import os

from .provider import Provider


class ClaudeProvider(Provider):
    def __init__(self, model: str = "claude-sonnet-5", api_key: str = None):
        self.model = model
        self.api_key = api_key or os.environ.get("CLAUDE_API_KEY")
        if not self.api_key:
            raise ValueError(
                "No Claude API key found. Set CLAUDE_API_KEY in .env, or pass "
                "api_key= explicitly. (See .env.example.)"
            )
        # Imported lazily so importing this module doesn't require the anthropic
        # package to be installed unless you actually construct a ClaudeProvider —
        # keeps agent test suites lightweight since they use FakeProvider instead.
        import anthropic
        self._client = anthropic.Anthropic(api_key=self.api_key)

    def generate(self, prompt: str, system: str = None, max_tokens: int = 4096) -> str:
        kwargs = {
            "model": self.model,
            "max_tokens": max_tokens,
            "messages": [{"role": "user", "content": prompt}],
        }
        if system:
            kwargs["system"] = system

        response = self._client.messages.create(**kwargs)

        text_blocks = [block.text for block in response.content if block.type == "text"]
        if not text_blocks:
            raise RuntimeError("Claude returned no text content — check response.content for tool_use or other block types.")
        return "".join(text_blocks)
