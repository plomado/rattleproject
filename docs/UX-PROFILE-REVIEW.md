# UX profile v1: review candidate and hard boundaries

**Status: source review branch only; not a production release, live enrollment, or subjective UX verdict.**

This candidate adds ordered UX evidence gates and signed verdict receipts to Rattle Projects atop pinned Rattletassk 0.5.0. The existing core is unchanged. Its verification scope is explicitly `structural_and_cryptographic_receipts_only`; `subjectiveUxEvaluated` remains false.

## Evidence for this snapshot

- Base rattleproject: `f473a342d7983aee24eb778b9151c5fdb1fe8ffd`; pinned rattletassk: `351a79cd04f46f8ff29912c48f6cb59e1b1a29da`.
- Independently observed macOS binary SHA-256 `ae2f2ef04e2ffbfa697e437854d4f0a5db6263d8bbbba7909b02e9c1d70891de`.
- Independently reran 15 legacy tests and 9 adversarial tests, all passing on disposable fixtures. This proves the checks exercised, not the usability of an application or actual human approval.
- Fresh independent **source review: pass for review branch only**. No Linux proof, production deployment or real human acceptance has been established.

## Boundaries and outstanding work

1. A manifest verifies the exact bytes of **listed** files. It does not establish completeness of the build or which executable actually ran. Require independently enumerated build/output provenance before a real gate verdict.
2. Synthetic PNG dimensions, JSON schema and receipt hashes do not prove real browser interactions, accessibility, cold-run or shipment. Run actual workflows and independent human review. Synthetic fixture labels and keys are not real identities.
3. Signed events establish authorized role/key possession, not an independent person's identity or authorship. Keep the trusted human public key out of builder-controlled mutable configuration; verify with an independently obtained `--trust-human` and explicit `--require-profile ux/v1`. Never create an actual user's key or infer consent. Core unsigned decisions/reopen events can poison or invalidate state; a changed declaration requires fresh appropriately signed evidence. External head tracking remains necessary to establish continuity.
4. Standards currently verify presence and structure, not compliance or the exact version of an underlying product standard.
5. Add more precise negative tests: pinned-trust passing baseline followed by non-strict artifact corruption and standards mutation with exact failure codes; explicitly retry root-only approval after upstream replacement; full signed amendment recovery/replay cycle; partial-write recovery through the series of guarded appends. Assess planner/builder alias attacks and trust-anchor custody.
6. Keep the real project's independent review, actual human acceptance, cold-run and shipment blocked until each purpose-specific verdict exists. A review branch, code execution or a passing suite does not itself satisfy any of those gates.

This document is deliberately candid about verification limits. It is not a verdict, signed approval, release record, or security assurance.
