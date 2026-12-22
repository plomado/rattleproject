# rattleproject

A zero-dependency **Rattle** multi-project workspace CLI layered cleanly one-way on top of [rattletassk](https://github.com/plomado/rattletassk).

```
rattleproject   (workspace layer in Rattle: folders, links, parallel brief/next/find/verify/doctor, run)
      │
      ▼  calls (one-way)
rattletassk     (core engine: single project.jsonl, flock, hash chain, formal proofs)
```

`rattleproject` never edits `project.jsonl` directly and keeps `rattletassk`'s standalone core untouched. It compiles cleanly with `rustc --edition 2024` and ships proved pure contracts in [src/rules.rt](src/rules.rt).

## Build

Requires [rattletassk](https://github.com/plomado/rattletassk) on `PATH` and either `rattle-run` (Linux x86-64-v3 proved build) or `rustc` 1.89+ (common subset build, works on macOS and Linux):

```sh
git clone https://github.com/plomado/rattleproject.git
cd rattleproject
bash build.sh rust     # builds bin/rattleproject-rust
# or, on Linux x86-64-v3 with Rattle installed:
bash build.sh rattle   # builds proved bin/rattleproject
```

Symlink or copy the binary onto your `PATH` as `rattleproject`.

## Quick start (zero config)

Run from any workspace root (or any nested subdirectory — `rattleproject` walks upward to find `.rattleproject.json` automatically):

```sh
rattleproject init my-project --title 'My project' \
  --purpose 'Track work cleanly across sessions.' \
  --next 'Inspect the existing repo.' \
  --done 'All findings are logged with evidence.'

rattleproject adopt existing-folder --purpose '...' --next '...' --done '...'
rattleproject link external-pointer /path/to/repo-with-project-jsonl --relative
rattleproject brief
rattleproject next
rattleproject status
rattleproject blocked
rattleproject find "keyword"
rattleproject verify --all
rattleproject doctor
rattleproject run my-project -- brief
```

## Optional workspace config (`.rattleproject.json`)

Place `.rattleproject.json` in a workspace root to enable grouped/dated folders and a custom README template:

```json
{
  "version": 1,
  "groups": [
    "apps",
    "docs",
    "ops"
  ],
  "datedFolders": true,
  "readmeTemplate": "README-template.md"
}
```

## Linked external projects (`.rattleproject-link.json`)

Use `rattleproject link PATH TARGET_DIR [--relative]` to manage an external repository's authoritative `project.jsonl` from a workspace without duplicating the log:

```json
{
  "version": 1,
  "target": "/abs/path/to/repo"
}
```

`status`, `next`, `brief`, `blocked`, `reviews`, `find`, `verify [--all]`, `doctor`, and `run` operate on the linked target directory transparently. `rattleproject unlink PATH` removes only the pointer file.

## Commands

Global options (before command): `--root DIR`, `-V`/`--version`, `-h`/`--help`.

| Command | Purpose |
| --- | --- |
| `init [PATH] [flags]` | Create a new project folder with verified `project.jsonl` and `README.md` (rolls back on failure; cross-group `flock`) |
| `adopt PATH [flags]` | Initialize `project.jsonl` in an existing folder without modifying `README.md` |
| `link PATH TARGET_DIR [--preview] [--relative]` | Link a folder to an external `project.jsonl` directory (no duplication) |
| `unlink PATH` | Remove `.rattleproject-link.json` without touching the target repo |
| `verify [SELECTOR \| --all]` | Verify one project or every discovered local and linked project (parallel) |
| `status [--json] [--managed] [--group GROUP]` | Read-only overview of all projects and task counts (parallel) |
| `next [--json] [--priority high\|normal\|low] [--project SELECTOR] [--all]` | Priority-ranked aggregation of eligible tasks across all managed projects |
| `brief [SELECTOR] [--json] [--all-constraints]` | Workspace-wide AI briefing (grouped constraints — compacted above 8 unless `--all-constraints` — health, reviews, claims, holds, top eligible, latest decisions) or single-project brief with untruncated pinned constraints |
| `blocked [--json] [--project SELECTOR]` | All held or dependency-blocked tasks across projects |
| `reviews [--json]` | All pending reviews across projects |
| `find QUERY [--json] [--project SELECTOR]` | Search event text across all managed projects (parallel) |
| `doctor [--json]` | Check `rattletassk` CLI, config, links, README task IDs, and log integrity |
| `path SELECTOR` | Print the resolved target directory for a local or linked project |
| `head SELECTOR` | Verify and print just the 64-char hex head for guarded `rattletassk --at` writes |
| `goal status\|gaps\|verify\|next\|add\|decompose\|wire\|constraint\|park\|converge` | Closed-loop hierarchical goals, first-class non-negotiable constraints (`invariant`/`one-way-door`/`scope`/`constraint`), `goal wire` / `--adopt-task` prerequisite wiring, gap discovery (including strict `missing_criteria` done-oracle enforcement), parked dispositions, round-based bounded corrective breaker (`--round TAG`, `--max-corrective 3`), Spec Kit-style convergence audit/append, and evidence-gated verification (exit 0 only when verified) |
| `standards init\|list\|show\|search\|add\|update\|check` | Consultable, searchable, enforceable, updatable workspace standards under `<root>/standards/` (validated in `doctor`, summarized in `brief`, injected into `goal converge`) |
| `run PROJECT [--] <args...>` | `chdir` + `exec` straight into `rattletassk` for a project (zero I/O wrapping) |

## Source layout

- `src/rules.rt` — `#![dialect(Rattle)]` proved `#[total]` contracts (link/adopt guards, leap-year calendar validation, priority/action ranking, goal verification, convergence classification, strict criteria gap check)
- `src/goal.rt` — Closed-loop Goal → Subgoal → Task DAG replay, first-class constraint management, gap discovery (`missing_criteria` under `--strict`), convergence telemetry, and `goal add`/`decompose`/`wire`/`constraint` composers
- `src/standards.rt` — Workspace standards Markdown parser, search, update/supersession, and validation (`standards init|list|show|search|add|update|check`)
- `src/json.rt` — Zero-dependency strict JSON parser & pretty serializer
- `src/config.rt` — Config, link resolution, parent-dir discovery, safe paths, selectors
- `src/render.rt` — Fence-aware README template rendering & task-ID validation
- `src/rt.rt` — One-way `rattletassk` boundary, `exec` passthrough, atomic file publishing
- `src/main.rt` — CLI dispatch and parallel read-only fan-out via `std::thread::scope`
- `skills/rattle-converge/SKILL.md` — Reusable closed-loop agent workflow (orient → decompose → bounded plan check → execute → fresh-context converge → strict verify)

## Tests

```sh
bash build.sh rust
python3 -I -B tests/test_rattleproject.py -v
```

## License

Licensed under the [MIT License](LICENSE).
