# Working in rattleproject

- **One-way dependency:** Keep `rattleproject → rattletassk`. Never edit `project.jsonl` directly and never couple `rattletassk`'s proved core back to `rattleproject`.
- **Rattle subset, zero dependencies:** Keep runtime code in `src/*.rt` (zero third-party crates, zero `#[cfg(...)]` attributes) with pure contracts in `src/rules.rt` (`#![dialect(Rattle)]`).
- **Task logs:** Keep project task logs in your workspace's `project.jsonl` (or point to one via `.rattleproject-link.json`); do not commit private task logs to this repository.
- **Testing:** Run `bash build.sh rust && python3 -I -B tests/test_rattleproject.py -v` before completing any change.
