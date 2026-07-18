# Dev Team — Independent AI Software Engineering Platform

> **Naming note:** "Dev Team" is a temporary/placeholder name until a domain is booked and a permanent name is chosen. Do not treat this name as final.

An independent, standalone AI software engineering platform. It is not part of any single client's codebase or brand.

**My Chitti's projects (My Chitti, MC Vendor Hub, MC Retail POS, School ERP, HMIS) are this platform's first client project group — not its identity.** Future unrelated projects (referred to as Project X, Y, Z until named) will be onboarded the same way, using `templates/project/_base/` or a new domain template, and will get their own CTO AI instance and identity — not automatically led by Jain (see below).

## Status: V3 — Architecture Locked

See `ARCHITECTURE.md` for the full agent roster, department structure, and roadmap (V3 / V3.5 / V4).

## Build Order (V3 Implementation)
1. ✅ **Orchestrator** (`core/orchestrator/`) — real implementation, not stubs. `orchestrator.py` wires together `task_router.py` (capability-based routing off `manifest.json`), `dependency_manager.py` (the parallel dependency rules), `approval_manager.py` (writes real pending-approval records to `projects/<project>/approvals/`), `conflict_resolver.py` (logs conflicts to `projects/<project>/logs/conflicts.jsonl`), and `state_manager.py` (persists task state to `projects/<project>/tasks/`). Covered by `core/orchestrator/tests/test_orchestrator.py` — 7 passing end-to-end tests. `dispatch()` honestly reports when a routed agent has no real implementation yet, rather than pretending to run it.
2. ✅ **Project Memory AI** (`core/memory/project_memory.py`) — real implementation. One instance per project (`orchestrator.memory("hmis")`), append-only JSONL storage per category (requirements, schema, api_contracts, decisions, meeting_notes) under `projects/<project>/memory/`, keyword search, and `summary()` for feeding compiled context into an agent's prompt. Wired into the Orchestrator: approval-gate triggers and conflict resolutions are automatically recorded as decisions — not just theoretically storable. Covered by `core/memory/tests/test_project_memory.py` (9 tests) plus 3 new integration tests in the Orchestrator suite (19 total, all passing).
3. ✅ **API Contract AI + Mock Server** (`core/api_contract/`) — real implementation, the actual parallel-development unlock. `api_contract.py` is the domain object (endpoints, JSON Schemas, approve/save/load, frozen once approved). `swagger_generator.py` emits real OpenAPI 3.0. `contract_validator.py` uses `jsonschema` to catch real payload drift between what Frontend AI was promised and what Backend AI's real implementation later returns. `mock_server.py` builds an actual runnable FastAPI app from the contract — Frontend AI can hit real HTTP routes before Backend AI writes a line of code. `Orchestrator.approve_api_contract()` ties approval to the dependency system: it satisfies both `api_contract_approved` (unblocks Backend AI) and `mock_server_ready` (the second flag Frontend AI needs) simultaneously. 31 tests total across all three core modules (Orchestrator, Project Memory, API Contract), including a test that explicitly proves approving one contract unblocks Backend AI *and* Frontend AI at the same moment — the scenario this whole architecture was designed around.
4. ✅ **Backend AI + Frontend AI** (`agents/backend/`, `agents/frontend/`) — real implementations, the first agents that actually call an LLM. Both take an approved `APIContract` and generate real code for one endpoint: `BackendAI.build_endpoint()` writes a Laravel controller method to `projects/<project>/artifacts/backend/`; `FrontendAI.build_component()` writes a React component to `projects/<project>/artifacts/frontend/`, built against the mock server's `example_response` rather than waiting on Backend AI. Both use constructor-injected `Provider` instances (`providers/provider.py` base class, `providers/claude.py` real Anthropic SDK implementation) — production code gets a real `ClaudeProvider`, tests inject a deterministic `FakeProvider` so the suite runs without network access or API keys. Both record their work into Project Memory automatically. 10 new tests, including one that builds backend and frontend code against the same contract independently — the actual parallel-development scenario, not just its precondition.

   **Two real bugs found and fixed along the way**, both in code from earlier steps: `task_router.load_registry()` never attached the `_source` field that stub-detection depended on, and the stub-detection heuristic itself assumed an agent's file was named after its folder (`backend/backend.py`) rather than checking what's actually there (`backend/backend_ai.py`) — silently broken for every flat single-agent folder since step 4. Both fixed; `_agent_has_real_implementation()` now correctly reports `backend-ai` as implemented and `database-architect-ai` as still a stub, verified by two new tests covering both cases.
5. ✅ **Git AI + Testing** (`agents/git/git_ai/`, `agents/testing/integration_test_ai/`) — real implementations, closing the loop from generated code to an open PR. `GitAI` runs real local `git` operations (branch, commit — verified against an actual temp git repo via `git log`/`git symbolic-ref`, not mocked) and hands off PR creation to an injected `PRClient` (`GitHubPRClient` for production, `FakePRClient` in tests — same pattern as `Provider`). `GitAI.commit_agent_output()` takes BackendAI/FrontendAI's output directly and produces branch → commit → PR in one call. `IntegrationTestAI` is honest about its current scope: this platform can't yet execute generated PHP/JSX, so it validates contract self-consistency (the example response actually matches its own schema) and confirms both sides produced an artifact — real, useful checks, clearly documented as a stepping stone to live request/response testing once generated code can actually run. `Orchestrator.run_integration_tests()` and `.commit_and_open_pr()` wire both into the dependency system properly.

   **A real, meaningful bug surfaced here**: the repo's own `.gitignore` blanket-ignored `projects/*/artifacts/*` — directly contradicting Git AI's entire purpose, which is committing exactly those files. Fixed at the source.

   **The full 8-step pipeline is now proven end-to-end in one test** (`test_full_pipeline_contract_to_pr`): contract approval → Backend AI and Frontend AI building in parallel against it → integration testing → Git AI opening a PR — all through the Orchestrator, each step correctly gated on the last, decisions durably recorded in Project Memory at every stage.

**All 8 build-order steps are now genuinely complete** — 55 tests passing across the whole repo, verified via the platform's own `run_all_tests.py` and `validate_manifests.py`, not just manual runs. What's left is breadth (more agent capabilities, more endpoints, real code execution for Integration Testing) rather than the core architecture, which is proven to work.

## Key Architectural Principles
- **Controlled parallelism, not full serial builds.** Once API Contract AI approves a spec, Backend and Frontend build in parallel against the mock server. See `ARCHITECTURE.md` → Dependency Sequencing.
- **Cloud abstraction facade.** All cloud actions go through `cloud/cloud.py` — never call a provider SDK directly from agent code. DigitalOcean today, other providers later without a rewrite.
- **Three separate "memory" concepts** — don't conflate them:
  - `core/memory/project_memory.py` — per-project dev context (requirements, schema, API contracts, decisions)
  - `core/memory/engineering_knowledge.py` — reusable, org-wide build standards
  - `agents/ai_engineer/conversation_memory.py` — conversation memory for customer-facing product agents (ASTRA, Sara, Sam, Lilly, Jeny, Zayan), backed by `core/common/memory_store.py`
- **Capability Registry.** Every agent publishes what it can do, its status, and queue depth so the Orchestrator assigns work by lookup, not by guessing. See `config/agents.yaml`.


## Self-Contained Agents
Every individual agent lives in its own folder with:
```
<agent_name>/
  <agent_name>.py      # implementation
  system_prompt.md     # versioned prompt
  tools.py              # functions/tools this agent can call
  config.yaml           # model, status, capabilities
  README.md             # what this agent does, points to ARCHITECTURE.md
```
Single-agent teams (Backend, Frontend, Mobile, Customer Feedback) use this pattern directly in their team folder.
Multi-agent teams (Testing, Compliance, Monitoring, Git, Integrations, Analytics, Documentation, Database, Design, AI Engineer, DevOps, Security) nest one such folder per individual agent inside the team folder — e.g. `agents/testing/unit_test_ai/`, `agents/testing/load_test_ai/`, etc.

## Project Templates
New customer projects are scaffolded from `templates/project/<type>/` rather than built from scratch:
```bash
cp -r templates/project/hmis projects/new_hospital
```
Then fill in the copied `config.json` and Project Memory AI takes over from there. See `templates/README.md`.


## Agent Manifests
Every agent folder includes a `manifest.json` — the Orchestrator's source of truth for that agent's id, model, tools, permissions, and dependencies (read dynamically by `task_router.py`, not hardcoded). `config/agents.yaml` is just a thin module-path index now; update `manifest.json` when an agent's capabilities change, not the yaml.

Example (`agents/backend/manifest.json`):
```json
{
  "id": "backend-ai",
  "name": "Backend AI",
  "version": "1.0.0",
  "role": "Backend Developer",
  "model": "claude-sonnet-5",
  "tools": ["git", "database", "filesystem"],
  "permissions": ["read_project", "write_backend"],
  "dependencies": ["api-contract-ai", "database-architect"]
}
```

Every agent also has a `tests/` folder — tests are written against what the agent's own `manifest.json` declares it can do.

## Directory Guide
| Path | Purpose |
|---|---|
| `core/` | Orchestrator, leadership agents, API contract system, memory, dashboard, shared utilities |
| `agents/` | All domain-specialist agents (backend, frontend, database, testing, security, compliance, etc.) |
| `providers/` | LLM provider adapters (Claude, OpenAI, Gemini, Ollama, OpenRouter) + usage/cost tracking |
| `cloud/` | Cloud abstraction facade + DigitalOcean adapter |
| `workflows/` | Reusable YAML workflow templates the Orchestrator instantiates |
| `prompts/` | Versioned prompt files per agent |
| `projects/` | Per-project isolated memory, tasks, logs, artifacts, approvals (HMIS, School ERP, Hotel PMS, Vendor Hub) |
| `database/` | Platform's own migrations/schema (not customer project databases) |
| `future/` | V3.5 and V4 items — do not build until V3 runs end-to-end |

## Setup
```bash
cp .env.example .env       # fill in API keys
pip install -r requirements.txt
docker-compose up -d
```

## Try It
```bash
python scripts/validate_manifests.py   # confirm the baseline is healthy
python scripts/run_all_tests.py         # 90 tests, should all pass
python scripts/demo.py --fake           # watch the full pipeline run, no API key needed
python scripts/demo.py                   # the real thing — needs CLAUDE_API_KEY in .env
```

## Admin UI
```bash
python admin/app.py
```
Then open http://localhost:8420 —
- **Overview / Tasks / Approvals** — live dashboard, real approve/reject
- **Projects** — create, edit, delete, import, export projects, all through the UI
- **Chat** — talk to a project's assigned CTO AI (Jain, for My Chitti projects) with
  full project memory as context; "Finalize & Request Approval" compiles the
  conversation into one spec document and opens a human approval request.
  This does **not** auto-generate code — see `admin/README.md` for the honest
  boundary on what happens after approval.
- **Agents** — the full capability registry with genuine implemented-vs-stub status
