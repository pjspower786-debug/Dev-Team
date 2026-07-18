# Dev Team Platform — User Manual

*Placeholder name — see README.md naming note. This manual covers the platform as
of V3 (architecture locked) with the Orchestrator, Project Memory AI, API Contract
AI, Backend AI, Frontend AI, Git AI, and Integration Testing AI all implemented
and tested (55 tests passing). See ARCHITECTURE.md for the full agent roster and
roadmap (V3.5 / V4), and IDENTITY.md for the platform/client ownership boundary.*

---

## 1. What This Is, in One Paragraph

You describe an API endpoint. API Contract AI turns it into an approved,
versioned contract. Backend AI and Frontend AI then build against that same
contract *in parallel* — Frontend doesn't wait for Backend, it builds against
a mock server generated from the contract. Integration Testing AI checks both
sides actually agree with each other. Git AI commits the result and opens a
PR. Every decision along the way is permanently recorded in that project's
memory, so the next task doesn't start from zero. Nothing here is simulated —
it's real git operations, real (optional) LLM calls, real file output.

---

## 2. Setup

```bash
unzip dev-team.zip
cd dev-team
cp .env.example .env
```

Open `.env` and fill in:
- `CLAUDE_API_KEY` — required for Backend AI / Frontend AI to actually generate code
- `GITHUB_TOKEN` + `GITHUB_REPO` — optional, only needed if you want Git AI to open real PRs (local commits work without it)

```bash
pip install -r requirements.txt
python scripts/validate_manifests.py   # should print "✓ All manifests valid."
python scripts/run_all_tests.py         # should print "55 passed"
```

If either of those fails on your machine, something differs from the
environment this was built and tested in — treat that as a bug to fix, not
something to work around.

---

## 3. Seeing It Work

```bash
python scripts/demo.py --fake   # no API key needed, runs instantly
python scripts/demo.py           # real Claude calls, needs CLAUDE_API_KEY
```

This runs the entire pipeline against `projects/demo/` and prints every
generated file to your terminal. Do this before building anything real — it's
the fastest way to confirm your setup actually works end to end.

---

## 4. Using It On a Real Project

### 4.1 Starting a new project
```bash
python scripts/bootstrap_project.py new_hospital --type hmis
# or, if nothing domain-specific fits:
python scripts/bootstrap_project.py my_new_thing --type _base
```
This copies `templates/project/<type>/` into `projects/<name>/` and fills in
`config.json` with the real project name. Review that file afterward — set
`cto_instance` if a named CTO AI (like Jain) should lead it, adjust the stack
defaults if this project doesn't use Laravel/React/MySQL.

### 4.2 The core workflow — building one endpoint

This is the actual sequence you'll run for every real feature, whether by
hand (as below) or eventually through a higher-level script once you've built
one for your team's common cases:

```python
from core.orchestrator.orchestrator import Orchestrator
from core.api_contract.api_contract import APIContract
from agents.backend.backend_ai import BackendAI
from agents.frontend.frontend_ai import FrontendAI
from agents.git.git_ai.git_ai import GitAI

orch = Orchestrator("/path/to/dev-team")

# 1. Define and approve the contract BEFORE writing any code
contract = APIContract("new_hospital", title="Hospital API")
contract.define_endpoint(
    "/patients", "GET", "List all patients",
    response_schema={"type": "array", "items": {"type": "object"}},
    example_response=[{"id": 1, "name": "Jane Doe"}],
)
orch.approve_api_contract("new_hospital", "contract-v1", contract, approved_by="jain-cto-ai")

# 2. Backend and Frontend build in parallel — genuinely independent calls,
#    Frontend does not wait on Backend
backend = BackendAI(orch.repo_root)   # real ClaudeProvider by default
frontend = FrontendAI(orch.repo_root)
backend_result = backend.build_endpoint("new_hospital", contract, "/patients", "GET")
frontend_result = frontend.build_component("new_hospital", contract, "/patients", "GET")

# 3. Integration test before shipping
report = orch.run_integration_tests(
    "new_hospital", "integration-1", contract, "/patients", "GET",
    backend_file=backend_result["file_path"], frontend_file=frontend_result["file_path"],
)
assert report["passed"]

# 4. Git AI commits and opens the PR
pr = orch.commit_and_open_pr("new_hospital", "task-patients-list", backend_result)
print(pr["pr"]["url"])
```

### 4.3 What gets written where
| What | Where |
|---|---|
| The approved contract | `projects/<name>/artifacts/api_contract.json` |
| Backend AI's generated code | `projects/<name>/artifacts/backend/` |
| Frontend AI's generated code | `projects/<name>/artifacts/frontend/` |
| Integration test reports | `projects/<name>/artifacts/test_reports/` |
| Every decision, ever | `projects/<name>/memory/decisions.jsonl` (read via `orch.memory("<name>").summary()`) |
| Pending human approvals | `projects/<name>/approvals/` |
| Task state | `projects/<name>/tasks/` |

### 4.4 Checking on a project
```python
print(orch.memory("new_hospital").summary())              # full compiled context
print(orch.memory("new_hospital").search("patients"))       # keyword search across everything
print(orch.state_manager.list_tasks("new_hospital"))         # every task and its state
```

### 4.5 When something's blocked
`dispatch()` and `intake()` never silently skip a dependency. If a task comes
back `blocked`, the `blocked_reason` field tells you exactly what's missing:
```python
result = orch.intake("new_hospital", "task-x", "backend_ai", "billing", "Add billing")
if result["state"] == "blocked":
    print(result["blocked_reason"])
    # -> "Dependency rules for 'backend_ai' require ['api_contract_approved'],
    #     but this project currently has: nothing."
```
This means the fix is almost always "approve the contract first," not a bug.

### 4.6 When something needs human approval
Certain task types (`db_migration`, `security_change`, `payment_change`,
`major_release` — configurable in `config/app.yaml`) stop and wait for a
human, writing a pending record to `projects/<name>/approvals/<task_id>.json`:
```python
orch.approval_manager.approve("new_hospital", "migration-task-1", decided_by="founder")
# or
orch.approval_manager.reject("new_hospital", "migration-task-1", decided_by="founder", reason="not yet")
```

---

## 5. Reference: Scripts

| Script | Use it when |
|---|---|
| `scripts/demo.py` | You want to see the pipeline run, with or without a real API key |
| `scripts/validate_manifests.py` | Before committing any change to a `manifest.json` — catches broken dependency references, bad ids, missing fields |
| `scripts/register_agents.py` | You need the full Capability Registry as JSON (debugging routing, or feeding a future dashboard) |
| `scripts/run_all_tests.py` | Before and after any code change — run the whole suite, or `--agent <id>` to scope to one agent |
| `scripts/bootstrap_project.py` | Starting a new project |

Run `validate_manifests.py` and `run_all_tests.py` as a pair before trusting
any change — both are fast (a few seconds) and both catch real, different
classes of mistake.

---

## 6. For Future Updates: Extending the Platform

### 6.1 The contract every agent follows
Every implemented agent lives in its own self-contained folder:
```
agents/<team>/<agent_name>/
  <agent_name>.py     # implementation
  system_prompt.md     # what you'd feed an LLM-driven agent (skip if the agent is pure automation, like Git AI — document why instead)
  tools.py              # tool/integration definitions, or a client abstraction (see 6.3)
  config.yaml            # model, status
  manifest.json           # THE authoritative contract — see below
  README.md                # what this agent does
  tests/                    # real tests, not placeholders
```
Single-agent teams (Backend, Frontend, Mobile, Customer Feedback) put these
files flat in the team folder. Multi-agent teams (Testing, Compliance, etc.)
nest one such folder per agent inside the team folder.

### 6.2 manifest.json — get this right or routing silently breaks
```json
{
  "id": "your-agent-ai",
  "name": "Your Agent",
  "role": "Human-readable role",
  "version": "1.0.0",
  "model": "claude-sonnet-5",
  "tools": ["git", "database"],
  "capabilities": ["the_actual_skill_task_router_matches_against"],
  "permissions": [],
  "dependencies": ["other-agent-id-this-needs-to-run-first"]
}
```
**`tools` vs `capabilities` — these are not interchangeable.** `tools` means
literal system integrations (git, database, filesystem). `capabilities` is
what `task_router.py` actually routes against (e.g. `billing`, `laravel`,
`react`). An agent with the right `tools` but no `capabilities` will never get
routed to. This exact mistake happened during the original build — see
ARCHITECTURE.md's changelog for how it was caught and fixed.

After adding or changing a manifest: **always** run
`python scripts/validate_manifests.py`. It checks required fields, id
uniqueness, kebab-case formatting, and — critically — that every
`dependencies` entry actually resolves to a real agent id somewhere in
`agents/`, `core/`, or `clients/`. A typo here fails silently at runtime
otherwise.

### 6.3 The injection pattern — how every agent stays testable
Every agent that calls an external system (an LLM, GitHub, a database)
receives that dependency through its constructor, never imports a concrete
implementation directly:
```python
class YourAgent:
    def __init__(self, repo_root, provider=None):
        self._provider = provider  # None in production -> lazily builds a real client

    @property
    def provider(self):
        if self._provider is None:
            self._provider = RealProviderImplementation()
        return self._provider
```
This is why every test suite in this repo runs in under 3 seconds with zero
network access: tests inject a `Fake*` stand-in, production code doesn't pass
anything and gets the real thing. Follow this pattern for any new agent that
talks to something external — see `providers/provider.py` +
`providers/claude.py`, or `agents/git/git_ai/tools.py`'s `PRClient` /
`GitHubPRClient`, as the two reference examples.

### 6.4 Wiring a new agent into the Orchestrator
If your agent should participate in the dependency graph:
1. Add its task type to `core/orchestrator/dependency_manager.py`'s
   `DEPENDENCY_RULES` — what must be true before it can start.
2. If completing it should unblock something else, make sure whatever calls
   it sets `satisfies_flag` via `state_manager.set_state(..., satisfies_flag="your_flag")`
   — a single task can satisfy multiple flags by passing a list.
3. Write the integration the way `approve_api_contract()` or
   `run_integration_tests()` do in `core/orchestrator/orchestrator.py` — a
   thin method that calls your agent, updates state, and records to Project
   Memory. Don't put agent logic inside `orchestrator.py` itself; keep it a
   coordinator, not an implementation.

### 6.5 Before you trust any change
```bash
python scripts/validate_manifests.py
python scripts/run_all_tests.py
```
Every bug caught during this platform's own build was caught this way — a
previously-passing test failing loudly, not a silent wrong answer. Two
specific failure modes worth knowing about because they've each happened
before and are easy to reintroduce:
- **A manifest's `dependencies` references an id that doesn't exist** (typo,
  or the referenced agent's own id doesn't match what you expect) —
  `validate_manifests.py` catches this.
- **A method's `def` line gets silently dropped during a find-and-replace
  edit**, leaving its body as orphaned dead code that doesn't error until
  something tries to call it — `run_all_tests.py` catches this, but only if
  a test actually exercises that method. Write the test before you trust the
  code.

### 6.6 Ownership boundary — don't forget this one
`core/` and `agents/` are platform code — generic, reusable, no client
identity baked in. `clients/<name>/` is where a specific client's named agent
instances live (e.g. Jain). If you're building something for a specific
client rather than the platform generally, it almost certainly belongs in
`clients/`, not `core/` or `agents/`. See IDENTITY.md for the full reasoning.

---

## 7. Troubleshooting

| Symptom | Likely cause |
|---|---|
| `ValueError: No Claude API key found` | `CLAUDE_API_KEY` missing from `.env`, or you didn't `load_dotenv()` — `demo.py` does this for you; your own scripts need to too |
| `ValueError: No GitHub token found` | Only matters if you're calling `GitAI.pr_client` for real — local commits work without it |
| A task stays `blocked` forever | Check `blocked_reason` on the task record — almost always a genuinely unmet dependency, not a bug |
| `git add` fails with "ignored by .gitignore" | Check `.gitignore` isn't blanket-excluding `projects/*/artifacts/*` — this exact bug happened once already and was fixed; don't reintroduce it |
| A routed agent "isn't implemented yet" | `dispatch()` is being honest — check the agent's `.py` file, it's probably still a docstring stub. This is expected for most agents right now; only Orchestrator, Project Memory AI, API Contract AI, Backend AI, Frontend AI, Git AI, and Integration Testing AI are real so far |
| Manifest validation fails after adding a new agent | Almost always a `dependencies` typo, or `capabilities` vs `tools` confusion — see 6.2 |

---

## 8. What's Built vs. What's Still a Stub

**Real, tested, working:** Orchestrator (routing, dependency sequencing,
conflict logging, approval gate, state tracking), Project Memory AI, API
Contract AI (+ mock server + validation), Backend AI, Frontend AI, Git AI,
Integration Testing AI. 55 tests, all passing.

**Still docstring stubs, not yet built:** everything else in `agents/` —
Database Architect, Mobile, Security, DevOps, Compliance (all 8), Monitoring,
Code Review, Release Manager, Feature Flag, Analytics, Documentation,
Localization, Customer Feedback, and every Testing agent except Integration
Testing.

**Deliberately not started at all:** everything in `future/` (Agent Registry,
Workflow Library, Prompt Library, Cloud Manager/Migration, Trust & Safety,
Customer Support, Payment Fraud) — staged for V3.5/V4, not V3. See
ARCHITECTURE.md's roadmap section for what unlocks each.

Don't assume something works because a folder exists for it — check this
list, or run `python scripts/register_agents.py` and look for agents with a
populated `capabilities` field as a rough proxy (not perfect, but a fast
signal).
