# Platform Identity & Ownership Boundary

This document exists because it's easy to conflate "this platform" with "My
Chitti," or "the engine" with "a client's named agent" — both distinctions
matter as more unrelated projects get onboarded.

## What this platform is
An independent AI software engineering platform ("Dev Team" — placeholder name,
see README). It runs whatever project group is configured under `projects/`.
It has no inherent brand identity of its own.

## Ownership boundary: platform code vs. client-owned identity
- **`core/` and `agents/` are platform-owned.** They contain generic, reusable
  agent *engines* — e.g. `core/leadership/cto.py` is a CTO AI implementation
  with no name, no client, no scope baked in. Any client's CTO AI persona runs
  on this same engine.
- **`clients/<client_name>/` is client-owned.** It holds the *configuration*
  that turns a generic engine into a specific named instance for that
  client — manifest, system prompt, scope. This is the client's IP, kept
  physically separate from platform code so it's never ambiguous who owns
  what, including if this platform is ever shown to or used by another client.

## What "Jain" is
**Jain is My Chitti's property** — the CTO AI instance for the My Chitti
project group specifically, not a platform-wide leader. Its configuration
lives at `clients/my_chitti/cto_jain/`, not in `core/`.

Jain currently leads:
- `projects/hmis/`
- `projects/school_erp/`
- `projects/hotel_pms/`
- `projects/vendorhub/`

## What happens with future, unrelated projects (Project X, Y, Z)
A new client gets its own `clients/<client_name>/` directory and its own
named CTO AI instance, configured on top of the same generic
`core/leadership/cto.py` engine — never Jain, and never placed inside `core/`.
Each project's `config.json` declares which client-owned instance leads it via
the `cto_instance` field.
