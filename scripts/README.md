# Scripts

Utility scripts that automate common development tasks against the manifest.json /
tests/ / templates/ conventions the rest of the repo follows. Keeps this automation
out of core/ so it doesn't clutter the Orchestrator's actual runtime logic.

| Script | What it does |
|---|---|
| `register_agents.py` | Scans every `manifest.json` under `agents/` and `core/` and builds the consolidated Capability Registry — the same thing `task_router.py` does at runtime, exposed as a standalone tool for debugging/CI (`--out registry.json` to write it to a file, `--check` to fail CI if any manifest is broken). |
| `validate_manifests.py` | Checks every manifest: required fields present, `id` is kebab-case and unique, and every `dependencies` entry actually resolves to a real agent id. Run this before committing a new/changed manifest — it catches typos in dependency names before the Orchestrator hits them at runtime. |
| `run_all_tests.py` | Discovers every agent's `tests/` folder (plus the top-level `tests/`) and runs pytest across all of them in one pass. `--agent <id>` to scope to one agent, `--list` to see what would run without running it. |
| `bootstrap_project.py` | Scaffolds a new customer project by copying a template from `templates/project/<type>/` into `projects/<name>/` and filling in `config.json` with the real name. `--list-types` to see available templates. Refuses to overwrite an existing project. |
| `demo.py` | Runs the full pipeline end to end against `projects/demo/`, printing what's happening at each step: approve a contract → Backend AI + Frontend AI generate real code → Integration Testing validates it → Git AI commits (and optionally opens a PR). Uses your real `CLAUDE_API_KEY` by default; `--fake` runs the whole thing with no API key needed (a fast way to see the shape of the pipeline, or to verify your setup before spending API credits). `--open-pr` additionally attempts a real GitHub PR if `GITHUB_TOKEN`/`GITHUB_REPO` are set. This is the script to run if you want to *watch* the platform work, not just read green test output. |

## Usage
```bash
python scripts/validate_manifests.py --ci        # CI gate — fails build on bad manifests
python scripts/register_agents.py --check         # same idea, for the registry as a whole
python scripts/run_all_tests.py                    # full test suite across every agent
python scripts/bootstrap_project.py new_hospital --type hmis
```

## Why these live outside `core/`
Everything here is a development-time tool, not something the running Orchestrator calls at
request-handling time. `task_router.py` has its own inline manifest-loading logic for runtime
use — these scripts exist for humans and CI, not for the live request path.
