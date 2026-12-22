# Working in rattleproject

- **One-way dependency:** Keep `rattleproject → rattletassk`. Never edit `project.jsonl` directly and never couple `rattletassk`'s proved core back to `rattleproject`.
- **Task logs:** Keep project task logs in your workspace's `project.jsonl` (or point to one via `.rattleproject-link.json`); do not commit private task logs to this repository.
- **Testing:** Run `python3 -I -B tests/test_rattleproject.py -v` before completing any change.
- **No external dependencies:** Keep `rattleproject` Python 3.9+ standard library only.
