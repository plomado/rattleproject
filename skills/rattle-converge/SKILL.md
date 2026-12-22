---
name: rattle-converge
description: Run a closed-loop goal-directed execution cycle with rattleproject + rattletassk (Spec Kit convergence audit, GSD Core bounded max-3 corrective planning, independent fresh-context verifier, evidence-gated goal verify --strict). Use when driving a project goal to verified completion.
user-invocable: true
---

# rattle-converge

Closed-loop, evidence-gated execution workflow over `rattleproject` + `rattletassk`. Never declare a goal done because checkboxes look green or a plan finished — completion requires passing `rattleproject goal verify <project> --strict` after a fresh-context independent audit finds **zero** gaps.

## The 6-step loop

### 1. Orient (read-only)
Run from anywhere inside the workspace:
```sh
rattleproject doctor
rattleproject standards list
rattleproject standards search "<topic>"
rattleproject goal status [SELECTOR]
rattleproject goal next [SELECTOR]
```
Check `workspaceStandards`, `activeClaims`, and `supersededBy` before touching anything. Never take over another worker's claim or act on a superseded decision/standard.

### 2. Minimal upfront seed (define & decompose)
Seed only what matters upfront — the root goal, an observable done oracle (`--criteria`), hard non-negotiables / one-way doors / scope boundaries, and an independent reviewer. Do **not** over-specify two-way doors or write heavy PRDs before building; build fast and discover additional tasks empirically via `goal decompose` and `goal converge --append`.
```sh
rattleproject goal constraint SELECTOR "Rule that must never be violated." --why "Why." --kind invariant|one-way-door|scope|constraint
rattleproject goal add SELECTOR "Goal title" --criteria "Observable proof." --priority high --reviewer independent-verifier
rattleproject goal decompose SELECTOR GOAL_ID \
  --subgoal "Subgoal 1" --criteria "Proof for subgoal 1." \
  --task "Concrete leaf task" --done "Check + observed result." \
  [--adopt-task EXISTING_TASK_ID]
rattleproject goal wire SELECTOR GOAL_ID TASK_ID [TASK_ID...]
```
Never execute an undecomposed goal (`undecomposed_goal`) or leave a goal without observable `--criteria` (`missing_criteria` under `--strict`). Keep hierarchies shallow (Goal → Subgoal → Leaf Task).

### 3. Bounded corrective plan check (max 3 rounds)
Before running a complex decomposition or corrective round, sanity-check the plan with a fresh-context read-only subagent against the project's decisions/constraints.
`rattleproject` enforces `--max-corrective 3` by default:
- When a goal hits **3** corrective iterations (reopens, returns, or convergence-appended tasks), `goal verify` reports `[ESCALATE]` and `goal converge --append` refuses a 4th round without `--force`.
- **Stop looping and escalate** to the user with what failed, what changed, and the smallest decision needed.

### 4. Execute the deepest actionable leaf
Use guarded `rattletassk` writes through `rattleproject run`:
```sh
head=$(rattleproject head SELECTOR)
worker=$(rattleproject run SELECTOR -- worker my-task)
rattleproject run SELECTOR -- --agent "$worker" --at "$head" --request "req-1" claim TASK_ID
# Perform the work and run a concrete check.
head=$(rattleproject head SELECTOR)
rattleproject run SELECTOR -- --agent "$worker" --at "$head" --request "req-2" complete TASK_ID \
  "Exact command or procedure run." "Observed output proving acceptance criteria."
```
- When a task or goal is genuinely superseded, obsolete, won't-do, or explicitly kept unverified, **do not delete or fake-complete it**. Park it cleanly and unlink it from active goals:
  ```sh
  rattleproject goal park SELECTOR ID --disposition superseded|obsolete|wont-do|explicitly-unverified --reason "Why."
  rattleproject run SELECTOR -- --agent "$worker" --at "$(rattleproject head SELECTOR)" --request "unneed-1" unneed ACTIVE_GOAL_ID ID
  ```
- Mid-flight discoveries extend the graph via `rattleproject goal decompose` — never overwrite past events.

### 5. Fresh-context independent convergence audit (Spec Kit pattern)
Generate the read-only intent & evidence audit packet:
```sh
rattleproject goal converge SELECTOR --json --strict
```
Spawn a **fresh-context read-only subagent** with ONLY the project path and that JSON packet. Instruct it to:
- **Disregard `done` status and claimed evidence as proof.**
- Check every active `invariants` entry and every `critical` entry in `workspaceStandards` from `goal converge --json` first — any violation is **`critical`** severity.
- Inspect actual files, tests, links, and command outputs against every non-superseded decision, goal criterion, and task.
- Verify no human-time artifacts were deleted and no unrequested destructive changes occurred.
- Return findings classified as `missing`, `partial`, `contradicts`, or `unrequested` (with `critical`/`high`/`medium`/`low` severity, source ref, and observed evidence), OR return `APPROVED (0 findings)`.

### 6. Append or verify (exit 0 gate)
- **If ANY finding exists:** append each without rewriting history (this automatically reopens a falsely completed goal and sets priority):
  ```sh
  rattleproject goal converge SELECTOR --append GOAL_ID \
    --round r1 \
    --type missing|partial|contradicts|unrequested \
    --severity critical|high|medium|low \
    --source "REF" --evidence "Observed gap" \
    --work "Remediation task title" --done "Observable proof"
  ```
  Return to Step 3 (within the max-3 corrective budget).
- **If 0 findings exist:** submit evidence on reviewed goals and record the independent reviewer's `approve`, then run:
  ```sh
  rattleproject goal verify SELECTOR --strict
  ```
  Only declare completion when this command exits **`0`** (`[VERIFIED] · N/N goals · 0 gap(s) · converged`).
