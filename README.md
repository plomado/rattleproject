# rattleproject

A zero-dependency Python 3.9+ multi-project workspace CLI layered cleanly on top of [rattletassk](https://github.com/plomado/rattletassk).

```
rattleproject   (workspace layer: folders, templates, links, status/next/verify --all, run)
      │
      ▼  calls (one-way)
rattletassk     (core engine: single project.jsonl, flock, hash chain, formal proofs)
```

`rattleproject` never edits `project.jsonl` directly and keeps `rattletassk`'s standalone, zero-Python core untouched.

## Installation

Requires Python 3.9+ and [rattletassk](https://github.com/plomado/rattletassk) on `PATH`.

```sh
git clone https://github.com/plomado/rattleproject.git
cd rattleproject
# Invoke ./rattleproject directly, or symlink/copy it onto your PATH:
ln -s "$(pwd)/rattleproject" ~/.local/bin/rattleproject
```

## Quick start (zero config)

Run inside any directory tree with `rattletassk` on `PATH`:

```sh
rattleproject init my-project --title 'My project' \
  --purpose 'Track work cleanly across sessions.' \
  --next 'Inspect the existing repo.' \
  --done 'All findings are logged with evidence.'

rattleproject adopt existing-folder --purpose '...' --next '...' --done '...'
rattleproject link external-pointer /path/to/repo-with-project-jsonl
rattleproject status
rattleproject next
rattleproject verify --all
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

Use `rattleproject link PATH TARGET_DIR` to manage an external repository's authoritative `project.jsonl` from a workspace without duplicating the log:

```json
{
  "version": 1,
  "target": "/abs/path/to/repo"
}
```

`status`, `next`, `verify [--all]`, and `run` operate on the linked target directory transparently.

## Commands

| Command | Purpose |
| --- | --- |
| `init [PATH] [flags]` | Create a new project folder with verified `project.jsonl` and `README.md` (rolls back partial directory on failure) |
| `adopt PATH [flags]` | Initialize `project.jsonl` in an existing folder without modifying `README.md` |
| `link PATH TARGET_DIR [--preview]` | Link a folder to an external `project.jsonl` directory (no duplication) |
| `verify [PATH \| --all]` | Verify one project or every discovered local and linked project |
| `status [--json]` | Read-only overview of all projects and task counts |
| `next [--json]` | Read-only aggregation of eligible next tasks across all managed projects |
| `run PROJECT -- <args...>` | `chdir` + `os.execvp` straight into `rattletassk` for a project (zero I/O wrapping) |

## Tests

```sh
python3 -I -B tests/test_rattleproject.py -v
```

## License

Licensed under the [MIT License](LICENSE).
