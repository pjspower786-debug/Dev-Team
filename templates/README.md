# Project Templates

Every template is a sibling folder under `project/`, each independently copyable:

- **`project/_base/`** — generic template. Copy this when no domain-specific template fits.
- **`project/hmis/`** — Hospital Management Information System
- **`project/school/`** — School ERP
- **`project/hotel/`** — Hotel PMS
- **`project/vendorhub/`** — MC Vendor Hub-style vendor SaaS project

When a new customer project starts, the Orchestrator copies the matching template into `projects/<new_project_name>/`:

```bash
cp -r templates/project/hmis projects/new_hospital
# or, when nothing domain-specific fits:
cp -r templates/project/_base projects/new_custom_project
```

Then the copied `config.json` is filled in with the real project name and specifics, and Project Memory AI begins populating `memory/` from there.
