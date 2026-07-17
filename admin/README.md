# Admin UI

The first pieces of the V4 control layer: a live Dashboard, the Approval Gate
UI (approve/reject pending approvals with one click instead of hand-editing
JSON files), basic task visibility, and the agent registry with real
implemented-vs-stub status. Deliberately not the full 18-volume SaaS
vision — no orgs, billing, wallet, or multi-tenancy. See ARCHITECTURE.md's
roadmap for what's intentionally excluded and why.

## Run it

**Windows (PowerShell):**
```powershell
cd dev-team
python admin\app.py
```

**macOS / Linux:**
```bash
cd dev-team
python3 admin/app.py
```

Then open **http://localhost:8420** in a browser. No build step, no npm — the
frontend is plain HTML/CSS/JS served directly by the same Python process.

Uses whatever's already in `requirements.txt` (`fastapi`, `uvicorn`) — if you
already ran `pip install -r requirements.txt` per the main README, you have
everything you need.

## What it shows

- **Overview** — task counts by state, recent activity, for the selected project
- **Approvals** — anything waiting on a human (db migrations, security changes,
  payment changes, major releases per `config/app.yaml`), with real
  Approve/Reject buttons wired to `approval_manager.approve()`/`.reject()`
- **Tasks** — every task ever recorded for the project, with live status
- **Agents** — the full capability registry, with a genuine implemented/stub
  indicator (not a guess — it's `Orchestrator.agent_is_implemented()`, the
  same check `dispatch()` uses)
- **Memory** — the compiled Project Memory summary, the same thing an agent
  would be fed as context

## What it is NOT

- Not a way to trigger new work (build an endpoint, run tests) — that's still
  done through Python, per USER_MANUAL.md section 4.2. This UI is for
  *watching and approving*, not *directing*, for now.
- Not multi-user — there's no login, because there's one operator (you). Do
  not expose this on a public network as-is.
- Not real-time — it polls on tab switch and after actions, not via
  websockets. Fine for a solo operator checking in; would need work before
  it's a "leave it open all day and watch things happen live" tool.

## How it's built

`admin/app.py` is a thin FastAPI layer over `core/dashboard/dashboard.py`
(pure data-gathering, no HTTP dependency) and the same `core/orchestrator/`
classes (`StateManager`, `ApprovalManager`, `TaskRouter`, `ProjectMemory`) the
Orchestrator itself uses — this is a view on existing data, not a second
system that could drift out of sync with what the Orchestrator sees.
