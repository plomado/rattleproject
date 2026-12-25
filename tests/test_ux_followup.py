"""Follow-up isolated negative-evidence, recovery, replay, and provenance tests.

SOURCE/CLI ENFORCEMENT vs TEST HELPERS:
- Source/CLI behavior under test: rattleproject-rust enforces ux/v1 receipt
  schemas, manifest/file SHA-256 bindings, dependency ordering, role/key separation
  via Rattletassk 0.5.0 Ed25519 signatures, pinned human trust anchors, standards
  errors, fail-closed load_error reporting on torn/untrusted logs, and explicit
  provenance/alias limit fields.
- Test helpers in this module (and HardenedUxProfileTests) synthesize ephemeral
  disposable Ed25519 keys via `rattletassk keygen` inside TemporaryDirectory(),
  synthetic PNG/JSON/manifest fixtures, and simulated corruption/tamper events.

These tests prove structural and cryptographic receipt enforcement ONLY.
No real human UX, acceptance, cold-run, or shipment gate is passed.
"""
import importlib.util
import json
from pathlib import Path
import shutil
import unittest

_PROFILE_TEST_PATH = Path(__file__).resolve().parent / "test_ux_profile.py"
_SPEC = importlib.util.spec_from_file_location("test_ux_profile", _PROFILE_TEST_PATH)
_TUX = importlib.util.module_from_spec(_SPEC)
_SPEC.loader.exec_module(_TUX)

make_png = _TUX.make_png
sha256_file = _TUX.sha256_file


class UxFollowupIsolationTests(unittest.TestCase):
    def setUp(self):
        _TUX.HardenedUxProfileTests.setUp(self)

    rp = _TUX.HardenedUxProfileTests.rp
    rt = _TUX.HardenedUxProfileTests.rt
    head = _TUX.HardenedUxProfileTests.head
    make_keys = _TUX.HardenedUxProfileTests.make_keys
    register_authority = _TUX.HardenedUxProfileTests.register_authority
    init_project = _TUX.HardenedUxProfileTests.init_project
    write_manifest_and_artifacts = _TUX.HardenedUxProfileTests.write_manifest_and_artifacts
    setup_full_passing = _TUX.HardenedUxProfileTests.setup_full_passing
    gap_kinds = _TUX.HardenedUxProfileTests.gap_kinds

    def _write_v1b_downstream_artifacts(self, proj):
        ev = proj / "evidence"
        shot = ev / "screen-v1b.png"
        shot.write_bytes(make_png(320, 200, (10, 200, 120, 255)))
        rev = ev / "review-v1b.json"
        rev.write_text(json.dumps({
            "uncoached": True,
            "visual": "pass",
            "usefulness": "pass",
            "design": "pass",
            "observations": ["updated screen layout checked", "recovery path remained clear"],
        }), encoding="utf-8")
        verd = ev / "verdict-v1b.md"
        verd.write_text("Synthetic human verdict fixture note for v1b downstream recovery.\n", encoding="utf-8")
        cold = ev / "cold-run-v1b.json"
        cold.write_text(json.dumps({
            "coldStart": True,
            "exitCode": 0,
            "steps": ["clean-env-launch-after-impl-update"],
        }), encoding="utf-8")
        return {
            "shot": "evidence/screen-v1b.png",
            "rev": "evidence/review-v1b.json",
            "rev_sha": sha256_file(rev),
            "verd": "evidence/verdict-v1b.md",
            "cold": "evidence/cold-run-v1b.json",
            "cold_sha": sha256_file(cold),
        }

    def test_01_nonstrict_pinned_baseline_then_artifact_tamper_exact_gap(self):
        proj, _, _, arts, (_, hpk, _, _) = self.setup_full_passing("nsbase")
        v0 = self.rp("goal", "verify", "nsbase", "--trust-human", hpk, "--json")
        self.assertEqual(v0.returncode, 0, v0.stdout + v0.stderr)
        v0j = json.loads(v0.stdout)
        self.assertFalse(v0j["strict"])
        self.assertTrue(v0j["verified"])
        self.assertEqual(v0j["projects"][0]["gaps"], 0)
        self.assertEqual(v0j["humanAuthorization"], "cryptographically_verified_against_pinned_key")
        self.assertFalse(v0j["executableProvenanceVerified"])
        self.assertFalse(v0j["subjectiveUxEvaluated"])

        req = self.rp("goal", "profile", "require", "nsbase", "--profile", "ux/v1", "--agent", "planner-1")
        self.assertEqual(req.returncode, 0, req.stderr)
        v1 = self.rp("goal", "verify", "nsbase", "--trust-human", hpk, "--json")
        self.assertEqual(v1.returncode, 0, v1.stdout + v1.stderr)
        self.assertEqual(json.loads(v1.stdout)["projects"][0]["gaps"], 0)

        # Tamper ONLY screenshot bytes on disk; non-strict verify must isolate ux_artifact_invalid.
        (proj / arts["shot"]).write_bytes(make_png(320, 200, (240, 20, 20, 255)))
        v_bad = self.rp("goal", "verify", "nsbase", "--trust-human", hpk, "--json")
        self.assertNotEqual(v_bad.returncode, 0)
        vbj = json.loads(v_bad.stdout)
        self.assertFalse(vbj["strict"])
        self.assertFalse(vbj["verified"])
        kinds, gaps = self.gap_kinds("nsbase", "--trust-human", hpk, strict=False)
        self.assertEqual(kinds, {"ux_artifact_invalid"})
        self.assertEqual(len(gaps), 1)

        # Separate legacy project with 1 done goal + 1 done task + pinned authority.
        leg_proj, leg_tid = self.init_project("legacy")
        lhkey, lhpk, lpkey, lppk = self.make_keys("legacy")
        self.register_authority(leg_proj, lhkey, lhpk, lpkey, lppk)
        leg_gid = self.rp(
            "goal", "add", "legacy", "Legacy goal", "--criteria", "Done cleanly.",
            "--reviewer", "ind-reviewer", "--key", lpkey, "--agent", "planner-1",
        ).stdout.split()[2]
        self.assertEqual(self.rp("goal", "wire", "legacy", leg_gid, leg_tid, "--key", lpkey, "--agent", "planner-1").returncode, 0)
        h = self.head(leg_proj)
        self.rt(leg_proj, "--agent", "builder-1", "--at", h, "--request", "lg.cl", "claim", leg_tid)
        h = self.head(leg_proj)
        self.rt(leg_proj, "--agent", "builder-1", "--at", h, "--request", "lg.co", "complete", leg_tid, "Scaffold checked.", "Scaffold ready.")
        h = self.head(leg_proj)
        self.rt(leg_proj, "--agent", "builder-1", "--at", h, "--request", "lg.gcl", "claim", leg_gid)
        h = self.head(leg_proj)
        self.rt(leg_proj, "--agent", "builder-1", "--at", h, "--request", "lg.gsb", "submit", leg_gid, "Submitted legacy goal.")
        h = self.head(leg_proj)
        self.rt(leg_proj, "--by", "ind-reviewer", "--key", lpkey, "--at", h, "--request", "lg.gap", "approve", leg_gid, "Approved legacy goal.")

        self.assertEqual(self.rp("goal", "verify", "legacy", "--trust-human", lhpk).returncode, 0)
        self.assertNotEqual(self.rp("goal", "verify", "legacy", "--require-profile", "ux/v1", "--trust-human", lhpk).returncode, 0)
        k_cli, g_cli = self.gap_kinds("legacy", "--require-profile", "ux/v1", "--trust-human", lhpk, strict=False)
        self.assertEqual(k_cli, {"ux_profile_omitted"})
        self.assertEqual(len(g_cli), 1)

        self.assertEqual(self.rp("goal", "profile", "require", "legacy", "--profile", "ux/v1", "--agent", "planner-1").returncode, 0)
        self.assertNotEqual(self.rp("goal", "verify", "legacy", "--trust-human", lhpk).returncode, 0)
        k_per, g_per = self.gap_kinds("legacy", "--trust-human", lhpk, strict=False)
        self.assertEqual(k_per, {"ux_profile_omitted"})
        self.assertEqual(len(g_per), 1)

    def test_02_standards_pinned_baseline_then_exact_standards_error_and_missing_standards(self):
        _, _, _, _, (_, hpk, _, _) = self.setup_full_passing("stdrun")
        add_std = self.rp(
            "standards", "add", "STD-001", "Verify observable evidence",
            "--rule", "Require concrete hashed artifacts for every completed gate.",
            "--enforce", "Run rattleproject goal verify --strict --require-standards.",
            "--why", "Prevent unverified completions.", "--severity", "critical", "--scope", "all",
        )
        self.assertEqual(add_std.returncode, 0, add_std.stderr)

        base = self.rp("goal", "verify", "stdrun", "--strict", "--trust-human", hpk, "--require-standards", "--json")
        self.assertEqual(base.returncode, 0, base.stdout + base.stderr)
        bj = json.loads(base.stdout)
        self.assertTrue(bj["verified"])
        self.assertEqual(bj["projects"][0]["gaps"], 0)

        bad_std = self.root / "standards" / "bad.md"
        bad_std.write_text("not frontmatter\n", encoding="utf-8")
        self.assertNotEqual(self.rp("goal", "verify", "stdrun", "--strict", "--trust-human", hpk).returncode, 0)
        se_kinds, se_gaps = self.gap_kinds("stdrun", "--trust-human", hpk)
        self.assertEqual(se_kinds, {"standards_error"})
        self.assertEqual(len(se_gaps), 1)

        bad_std.unlink()
        self.assertEqual(self.rp("goal", "verify", "stdrun", "--strict", "--trust-human", hpk, "--require-standards").returncode, 0)

        dep = self.rp("standards", "update", "STD-001", "--status", "deprecated",
                      "--note", "Isolate missing_standards check.")
        self.assertEqual(dep.returncode, 0, dep.stderr)
        self.assertEqual(self.rp("goal", "verify", "stdrun", "--strict", "--trust-human", hpk).returncode, 0)
        self.assertNotEqual(self.rp("goal", "verify", "stdrun", "--strict", "--trust-human", hpk, "--require-standards").returncode, 0)
        ms_kinds, ms_gaps = self.gap_kinds("stdrun", "--trust-human", hpk, "--require-standards")
        self.assertEqual(ms_kinds, {"missing_standards"})
        self.assertEqual(len(ms_gaps), 1)

    def test_03_upstream_impl_replacement_root_only_refusal_and_authorized_amendment_recovery(self):
        # Part A: Same-candidate G2 replacement -> root-only refusal -> authorized downstream recovery.
        proj, goal_id, gates, arts, (hkey, hpk, pkey, _) = self.setup_full_passing("recovimpl")
        self.assertEqual(self.rp("goal", "verify", "recovimpl", "--strict", "--trust-human", hpk).returncode, 0)

        v1b = self._write_v1b_downstream_artifacts(proj)
        rep = self.rp(
            "goal", "evidence", "implementation", "recovimpl", goal_id,
            "--candidate", "cand-a@r1", "--screenshots", v1b["shot"],
            "--interactions", arts["inter"], "--keyboard-a11y", arts["a11y"],
            "--agent", "builder-1",
        )
        self.assertEqual(rep.returncode, 0, rep.stderr)

        # Direct root-only claim and planner approve must both fail closed (cascaded unfinished G3..G6).
        h = self.head(proj)
        cl_root = self.rt(proj, "--agent", "builder-1", "--at", h, "--request", "r.cl", "claim", goal_id, check=False)
        self.assertNotEqual(cl_root.returncode, 0)
        ap_root = self.rt(proj, "--by", "ind-reviewer", "--key", pkey, "--at", h, "--request", "r.ap",
                          "approve", goal_id, "Attempted root-only approval.", check=False)
        self.assertNotEqual(ap_root.returncode, 0)

        self.assertNotEqual(self.rp("goal", "verify", "recovimpl", "--strict", "--trust-human", hpk).returncode, 0)
        k_inc, g_inc = self.gap_kinds("recovimpl", "--trust-human", hpk)
        self.assertIn("ux_gate_incomplete", k_inc)
        inc_ids = {g["task"] for g in g_inc if g["kind"] == "ux_gate_incomplete"}
        for name in ("independent-review", "human-acceptance", "cold-run", "shipment"):
            self.assertIn(gates[name], inc_ids)

        # Skipping G3 by calling G4 acceptance directly must fail closed.
        skip_g3 = self.rp(
            "goal", "evidence", "acceptance", "recovimpl", goal_id,
            "--candidate", "cand-a@r1", "--verdict", "accept",
            "--review-sha256", v1b["rev_sha"],
            "--rationale", "Attempting to skip G3 independent review gate.",
            "--artifact", v1b["verd"], "--user", "owner-daniel", "--key", hkey, "--submit-by", "builder-1",
        )
        self.assertNotEqual(skip_g3.returncode, 0)

        # Authorized downstream recovery: G3 -> G4 -> G5 -> G6 -> root.
        for cmd in [
            ("goal", "evidence", "review", "recovimpl", goal_id, "--candidate", "cand-a@r1",
             "--artifact", v1b["rev"], "--verdict", "pass", "--reviewer", "ind-reviewer",
             "--key", pkey, "--submit-by", "builder-1"),
            ("goal", "evidence", "acceptance", "recovimpl", goal_id, "--candidate", "cand-a@r1",
             "--verdict", "accept", "--review-sha256", v1b["rev_sha"],
             "--rationale", "Accepted updated v1b synthetic review receipt cleanly.",
             "--artifact", v1b["verd"], "--user", "owner-daniel", "--key", hkey, "--submit-by", "builder-1"),
            ("goal", "evidence", "cold-run", "recovimpl", goal_id, "--candidate", "cand-a@r1",
             "--artifact", v1b["cold"], "--agent", "builder-1"),
            ("goal", "evidence", "shipment", "recovimpl", goal_id, "--candidate", "cand-a@r1",
             "--verdict", "acknowledge", "--cold-run-sha256", v1b["cold_sha"],
             "--rationale", "Acknowledged updated v1b cold-run receipt for test only.",
             "--user", "owner-daniel", "--key", hkey, "--submit-by", "builder-1"),
        ]:
            r = self.rp(*cmd)
            self.assertEqual(r.returncode, 0, f"{cmd[:3]} failed: {r.stderr} {r.stdout}")
        h = self.head(proj)
        self.rt(proj, "--agent", "builder-1", "--at", h, "--request", "r.gcl", "claim", goal_id)
        h = self.head(proj)
        self.rt(proj, "--agent", "builder-1", "--at", h, "--request", "r.gsb", "submit", goal_id, "Resubmitted after G3..G6 recovery.")
        h = self.head(proj)
        self.rt(proj, "--by", "ind-reviewer", "--key", pkey, "--at", h, "--request", "r.gap", "approve", goal_id, "Approved after G3..G6 recovery.")

        v_ok = self.rp("goal", "verify", "recovimpl", "--strict", "--trust-human", hpk, "--json")
        self.assertEqual(v_ok.returncode, 0, v_ok.stdout + v_ok.stderr)
        vj = json.loads(v_ok.stdout)
        self.assertTrue(vj["verified"])
        self.assertEqual(vj["projects"][0]["gaps"], 0)

        # Part B: Audited goal profile amend -> root-only re-approval fails -> full amendment recovery.
        proj2, g2, _, _, (hkey2, hpk2, pkey2, _) = self.setup_full_passing("recovamend")
        self.assertEqual(self.rp("goal", "verify", "recovamend", "--strict", "--trust-human", hpk2).returncode, 0)
        orig_pseq = json.loads(self.rp("goal", "profile", "show", "recovamend", "--json").stdout)["profiles"]["active"][0]["profileSeq"]
        v2 = self.write_manifest_and_artifacts(proj2, "v2")

        # --key must be rejected cleanly on amend (never silently ignored).
        bad_key_flag = self.rp(
            "goal", "profile", "amend", "recovamend", g2, "--supersedes", str(orig_pseq),
            "--candidate", "cand-a@r2", "--manifest", v2["manifest"],
            "--reason", "Should reject ignored signing key.", "--key", pkey2, "--agent", "planner-1",
        )
        self.assertNotEqual(bad_key_flag.returncode, 0)

        am = self.rp(
            "goal", "profile", "amend", "recovamend", g2, "--supersedes", str(orig_pseq),
            "--candidate", "cand-a@r2", "--manifest", v2["manifest"],
            "--reason", "Audited manifest amendment for v2 build.", "--agent", "planner-1",
        )
        self.assertEqual(am.returncode, 0, am.stderr)

        # Root-only recovery succeeds at rattletassk layer (G1..G6 still marked done from v1)...
        h = self.head(proj2)
        self.rt(proj2, "--agent", "builder-1", "--at", h, "--request", "a.gcl", "claim", g2)
        h = self.head(proj2)
        self.rt(proj2, "--agent", "builder-1", "--at", h, "--request", "a.gsb", "submit", g2, "Attempted root-only re-approval after amend.")
        h = self.head(proj2)
        self.rt(proj2, "--by", "ind-reviewer", "--key", pkey2, "--at", h, "--request", "a.gap", "approve", g2, "Root-only approval after amend.")

        # ...yet BOTH strict AND non-strict verify must FAIL with exact amendment/stale gaps!
        for strict_flag in (True, False):
            args = ["goal", "verify", "recovamend", "--trust-human", hpk2, "--json"]
            if strict_flag:
                args.append("--strict")
            vr = self.rp(*args)
            self.assertNotEqual(vr.returncode, 0)
            self.assertFalse(json.loads(vr.stdout)["verified"])
            ak, _ = self.gap_kinds("recovamend", "--trust-human", hpk2, strict=strict_flag)
            self.assertEqual(ak, {"ux_amendment_unacknowledged", "ux_stale_candidate"})

        # Full authorized amendment recovery under cand-a@r2 & amended profile_seq.
        for cmd in [
            ("goal", "evidence", "pre-design", "recovamend", g2, "--candidate", "cand-a@r2",
             "--references", "Host Finder,Cloud Drive", "--alternatives", "Sidebar tree,Column view",
             "--workflows", "Find and open,Recover offline", "--failure-states", "Offline,Corrupt",
             "--artifact", v2["pre"], "--agent", "builder-1"),
            ("goal", "evidence", "implementation", "recovamend", g2, "--candidate", "cand-a@r2",
             "--screenshots", v2["shot"], "--interactions", v2["inter"],
             "--keyboard-a11y", v2["a11y"], "--agent", "builder-1"),
            ("goal", "evidence", "review", "recovamend", g2, "--candidate", "cand-a@r2",
             "--artifact", v2["rev"], "--verdict", "pass",
             "--reviewer", "ind-reviewer", "--key", pkey2, "--submit-by", "builder-1"),
            ("goal", "evidence", "acceptance", "recovamend", g2, "--candidate", "cand-a@r2",
             "--verdict", "accept", "--review-sha256", v2["rev_sha"],
             "--rationale", "Accepted amended v2 synthetic review receipt cleanly.",
             "--artifact", v2["verd"], "--user", "owner-daniel", "--key", hkey2, "--submit-by", "builder-1"),
            ("goal", "evidence", "cold-run", "recovamend", g2, "--candidate", "cand-a@r2",
             "--artifact", v2["cold"], "--agent", "builder-1"),
            ("goal", "evidence", "shipment", "recovamend", g2, "--candidate", "cand-a@r2",
             "--verdict", "acknowledge", "--cold-run-sha256", v2["cold_sha"],
             "--rationale", "Acknowledged amended v2 cold-run receipt for test only.",
             "--user", "owner-daniel", "--key", hkey2, "--submit-by", "builder-1"),
        ]:
            r = self.rp(*cmd)
            self.assertEqual(r.returncode, 0, f"{cmd[:3]} failed: {r.stderr} {r.stdout}")
        h = self.head(proj2)
        self.rt(proj2, "--agent", "builder-1", "--at", h, "--request", "a2.gcl", "claim", g2)
        h = self.head(proj2)
        self.rt(proj2, "--agent", "builder-1", "--at", h, "--request", "a2.gsb", "submit", g2, "Submitted after full v2 amendment recovery.")
        h = self.head(proj2)
        self.rt(proj2, "--by", "ind-reviewer", "--key", pkey2, "--at", h, "--request", "a2.gap", "approve", g2, "Approved after full v2 amendment recovery.")

        v_ok2 = self.rp("goal", "verify", "recovamend", "--strict", "--trust-human", hpk2, "--json")
        self.assertEqual(v_ok2.returncode, 0, v_ok2.stdout + v_ok2.stderr)
        v2j = json.loads(v_ok2.stdout)
        self.assertTrue(v2j["verified"])
        self.assertEqual(v2j["projects"][0]["gaps"], 0)
        active2 = json.loads(self.rp("goal", "profile", "show", "recovamend", "--json").stdout)["profiles"]["active"][0]
        self.assertTrue(active2["amended"])
        self.assertEqual(active2["candidate"], "cand-a@r2")
        self.assertGreater(active2["profileSeq"], orig_pseq)

    def test_04_scoped_replay_partial_append_recovery_and_idempotent_retry(self):
        proj, _, _, _, (_, hpk, _, _) = self.setup_full_passing("replay")
        orig_verify = self.rt(proj, "verify").stdout.strip()
        _, orig_count_s, orig_head = orig_verify.split()
        orig_count = int(orig_count_s)
        log_path = proj / "project.jsonl"
        orig_bytes = log_path.read_bytes()

        # Append unterminated JSONL fragment ending in truncated multi-byte UTF-8 (no LF).
        torn = b'{"v":1,"seq":99,"text":"caf\xc3'
        log_path.write_bytes(orig_bytes + torn)

        rt_v = self.rt(proj, "verify", check=False)
        self.assertNotEqual(rt_v.returncode, 0)
        self.assertIn("unfinished tail", rt_v.stderr + rt_v.stdout)
        self.assertIn(orig_head, rt_v.stderr + rt_v.stdout)

        gv = self.rp("goal", "verify", "replay", "--strict", "--trust-human", hpk, "--json")
        self.assertNotEqual(gv.returncode, 0)
        gvj = json.loads(gv.stdout)
        self.assertFalse(gvj["verified"])
        self.assertIn("unfinished tail", gvj["projects"][0]["error"])

        gg = self.rp("goal", "gaps", "replay", "--strict", "--trust-human", hpk, "--json")
        self.assertEqual(gg.returncode, 0, gg.stderr)
        ggj = json.loads(gg.stdout)
        self.assertEqual(ggj["total"], 1)
        self.assertEqual(ggj["projects"][0]["gaps"][0]["kind"], "load_error")

        # Corrupt complete line (with LF) must NOT be treated as a repairable torn tail.
        bad_dir = self.root / "badline"
        shutil.copytree(proj, bad_dir)
        (bad_dir / "project.jsonl").write_bytes(orig_bytes + b'{"v":1,"seq":99,"bad":true}\n')
        self.assertNotEqual(self.rt(bad_dir, "repair-tail", "--at", orig_head, check=False).returncode, 0)
        self.assertNotEqual(self.rp("goal", "verify", "badline", "--strict", "--trust-human", hpk).returncode, 0)

        # Repair torn tail and verify exact fragment preservation + clean recovery.
        rep = self.rt(proj, "repair-tail", "--at", orig_head)
        self.assertEqual(rep.returncode, 0)
        tails = list(proj.glob("project.jsonl.tail-*"))
        self.assertEqual(len(tails), 1)
        self.assertEqual(tails[0].read_bytes(), torn)
        self.assertEqual(self.rt(proj, "verify").stdout.strip(), orig_verify)
        gv_ok = self.rp("goal", "verify", "replay", "--strict", "--trust-human", hpk, "--json")
        self.assertEqual(gv_ok.returncode, 0, gv_ok.stdout + gv_ok.stderr)
        self.assertTrue(json.loads(gv_ok.stdout)["verified"])
        self.assertEqual(json.loads(gv_ok.stdout)["projects"][0]["gaps"], 0)

        # Idempotent --request key retry across an intervening event.
        h0 = self.head(proj)
        n1 = json.loads(self.rt(
            proj, "--agent", "builder-1", "--at", h0, "--request", "idem.note.1",
            "note", "First idempotent replay observation.",
        ).stdout)
        h1 = self.head(proj)
        self.rt(proj, "--agent", "builder-1", "--at", h1, "--request", "idem.note.2",
                "note", "Second intervening observation.")
        mid_count = int(self.rt(proj, "verify").stdout.strip().split()[1])
        self.assertEqual(mid_count, orig_count + 2)

        replay_n1 = self.rt(
            proj, "--agent", "builder-1", "--at", h0, "--request", "idem.note.1",
            "note", "First idempotent replay observation.",
        )
        n1_again = json.loads(replay_n1.stdout)
        self.assertEqual(n1_again["seq"], n1["seq"])
        self.assertEqual(n1_again["id"], n1["id"])
        self.assertEqual(int(self.rt(proj, "verify").stdout.strip().split()[1]), mid_count)

        # Reusing the same --request key for different text must be rejected.
        bad_reuse = self.rt(
            proj, "--agent", "builder-1", "--at", h0, "--request", "idem.note.1",
            "note", "Conflicting observation text.", check=False,
        )
        self.assertNotEqual(bad_reuse.returncode, 0)
        self.assertEqual(self.rp("goal", "verify", "replay", "--strict", "--trust-human", hpk).returncode, 0)

    def test_05_immutable_manifest_provenance_limits_and_builder_alias_trust_anchor(self):
        proj, goal_id, gates, arts, (hkey, hpk, pkey, _) = self.setup_full_passing("prov")

        # Verify explicit provenance and builder-alias limit fields on verify & profile show.
        vj = json.loads(self.rp("goal", "verify", "prov", "--strict", "--trust-human", hpk, "--json").stdout)
        self.assertTrue(vj["verified"])
        self.assertFalse(vj["executableProvenanceVerified"])
        self.assertFalse(vj["subjectiveUxEvaluated"])
        self.assertEqual(vj["verificationScope"], "structural_and_cryptographic_receipts_only")
        pj = json.loads(self.rp("goal", "profile", "show", "prov", "--json").stdout)["profiles"]
        self.assertFalse(pj["executableProvenanceVerified"])
        self.assertEqual(
            pj["builderAliasLimit"],
            "unsigned_builder_events_rely_on_key_custody_and_pinned_human_trust_anchor",
        )

        # Immutable manifest check: tampering app file AND rewriting manifest JSON still fails!
        orig_app = arts["app"].read_bytes()
        man_path = proj / arts["manifest"]
        orig_man = man_path.read_bytes()
        arts["app"].write_text("tampered-app-bytes\n", encoding="utf-8")
        k1, g1 = self.gap_kinds("prov", "--trust-human", hpk)
        self.assertEqual(k1, {"ux_candidate_modified"})
        self.assertEqual(len(g1), 1)
        man_path.write_text(json.dumps({
            "files": [{"path": "build/app-v1.txt", "sha256": sha256_file(arts["app"])}]
        }), encoding="utf-8")
        k2, g2 = self.gap_kinds("prov", "--trust-human", hpk)
        self.assertEqual(k2, {"ux_candidate_modified"})
        self.assertEqual(len(g2), 1)
        arts["app"].write_bytes(orig_app)
        man_path.write_bytes(orig_man)
        self.assertEqual(self.rp("goal", "verify", "prov", "--strict", "--trust-human", hpk).returncode, 0)

        # Manifest referencing traversal or symlink inside build/ is rejected by goal profile apply.
        sym_proj, _ = self.init_project("badman")
        shkey, shpk, spkey, sppk = self.make_keys("badman")
        self.register_authority(sym_proj, shkey, shpk, spkey, sppk)
        s_gid = self.rp(
            "goal", "add", "badman", "Bad manifest", "--criteria", "Reject unsafe manifests.",
            "--reviewer", "ind-reviewer", "--key", spkey, "--agent", "planner-1",
        ).stdout.split()[2]
        outside = self.root / "outside-build.txt"
        outside.write_text("outside", encoding="utf-8")
        (sym_proj / "build").mkdir(exist_ok=True)
        (sym_proj / "build" / "sym.txt").symlink_to(outside)
        (sym_proj / "evidence").mkdir(exist_ok=True)
        for idx, bad_path in enumerate(("../outside-build.txt", "build/sym.txt")):
            bm = sym_proj / "evidence" / f"bad-man-{idx}.json"
            bm.write_text(json.dumps({"files": [{"path": bad_path, "sha256": sha256_file(outside)}]}), encoding="utf-8")
            ap_bad = self.rp(
                "goal", "profile", "apply", "badman", s_gid, "--profile", "ux/v1",
                "--candidate", "c@1", "--manifest", f"evidence/bad-man-{idx}.json",
                "--reviewer", "ind-reviewer", "--user", "owner-daniel", "--key", spkey, "--agent", "planner-1",
            )
            self.assertNotEqual(ap_bad.returncode, 0)

        # Builder alias & protected trust-anchor checks on fresh passing projects so each gate
        # fails on signature verification itself (not on an unfinished upstream dependency).
        alias_proj, _, alias_gates, _, (_, ahpk_orig, _, _) = self.setup_full_passing("alias")
        h = self.head(alias_proj)
        self.rt(alias_proj, "--by", "ind-reviewer", "--at", h, "--request", "al.re3", "reopen",
                alias_gates["independent-review"], "Test unsigned alternate alias on G3.")
        h = self.head(alias_proj)
        self.rt(alias_proj, "--agent", "builder-alias-2", "--at", h, "--request", "al.cl.g3", "claim", alias_gates["independent-review"])
        h = self.head(alias_proj)
        self.rt(alias_proj, "--agent", "builder-alias-2", "--at", h, "--request", "al.sb.g3", "submit", alias_gates["independent-review"], "Submitted by alternate alias.")
        h = self.head(alias_proj)
        res3 = self.rt(alias_proj, "--by", "builder-alias-2", "--at", h, "--request", "al.ap.g3",
                       "approve", alias_gates["independent-review"], "Unsigned alias approval attempt on G3.", check=False)
        self.assertNotEqual(res3.returncode, 0)

        alias_proj4, _, alias_gates4, _, _ = self.setup_full_passing("aliasg4")
        h = self.head(alias_proj4)
        self.rt(alias_proj4, "--by", "owner-daniel", "--at", h, "--request", "al.re4", "reopen",
                alias_gates4["human-acceptance"], "Test unsigned alternate alias on G4.")
        h = self.head(alias_proj4)
        self.rt(alias_proj4, "--agent", "builder-alias-2", "--at", h, "--request", "al.cl.g4", "claim", alias_gates4["human-acceptance"])
        h = self.head(alias_proj4)
        self.rt(alias_proj4, "--agent", "builder-alias-2", "--at", h, "--request", "al.sb.g4", "submit", alias_gates4["human-acceptance"], "Submitted by alternate alias.")
        h = self.head(alias_proj4)
        res4 = self.rt(alias_proj4, "--by", "builder-alias-2", "--at", h, "--request", "al.ap.g4",
                       "approve", alias_gates4["human-acceptance"], "Unsigned alias approval attempt on G4.", check=False)
        self.assertNotEqual(res4.returncode, 0)

        # Rogue key attempting authority rotation must be rejected by rattletassk.
        _, _, rkey, rpk = self.make_keys("rogue")
        h = self.head(alias_proj)
        rot = self.rt(alias_proj, "--key", rkey, "--by", "rogue-user", "--at", h, "--request", "rog.1",
                      "authority", rpk, "rogue-user", check=False)
        self.assertNotEqual(rot.returncode, 0)

        # Full log replacement attack caught by protected trust anchor (--trust-human).
        _, _, _, _, (_, forged_hpk, _, _) = self.setup_full_passing("forged")
        self.assertEqual(self.rp("goal", "verify", "forged", "--strict", "--trust-human", forged_hpk).returncode, 0)
        fv = self.rp("goal", "verify", "forged", "--strict", "--trust-human", ahpk_orig, "--json")
        self.assertNotEqual(fv.returncode, 0)
        fvj = json.loads(fv.stdout)
        self.assertFalse(fvj["verified"])
        self.assertEqual(fvj["humanAuthorization"], "key_mismatch")
        fg = json.loads(self.rp("goal", "gaps", "forged", "--strict", "--trust-human", ahpk_orig, "--json").stdout)
        self.assertEqual(fg["total"], 1)
        self.assertEqual(fg["projects"][0]["gaps"][0]["kind"], "load_error")

        # Same-actor builder contamination fails with exact gap kind set {"ux_review_not_independent"} (G3 + root).
        rb_proj, _, _, _, (_, rbhpk, _, _) = self.setup_full_passing("revcontam")
        h = self.head(rb_proj)
        ord_tid = json.loads(self.rt(rb_proj, "--agent", "planner-1", "--at", h, "--request", "rc.c",
                                     "create", "Ordinary app task", "App code built.").stdout)["task"]
        h = self.head(rb_proj)
        self.rt(rb_proj, "--agent", "ind-reviewer", "--at", h, "--request", "rc.cl", "claim", ord_tid)
        h = self.head(rb_proj)
        self.rt(rb_proj, "--agent", "ind-reviewer", "--at", h, "--request", "rc.co", "complete", ord_tid, "Edited app code.", "App code updated.")
        rb_kinds, rb_gaps = self.gap_kinds("revcontam", "--trust-human", rbhpk)
        self.assertEqual(rb_kinds, {"ux_review_not_independent"})
        self.assertEqual(len(rb_gaps), 2)

        # Documented unsigned-builder-alias boundary (operational key-custody requirement):
        # An unseen unsigned alias completing an ordinary task does NOT trip builder_actors
        # because Rattletassk 0.5.0 does not sign ordinary claim/complete events.
        b_proj, _, _, _, (_, bhpk, _, _) = self.setup_full_passing("aliasbound")
        h = self.head(b_proj)
        ord2 = json.loads(self.rt(b_proj, "--agent", "planner-1", "--at", h, "--request", "ab.c",
                                  "create", "Second ordinary task", "Doc updated.").stdout)["task"]
        h = self.head(b_proj)
        self.rt(b_proj, "--agent", "shadow-builder-alias", "--at", h, "--request", "ab.cl", "claim", ord2)
        h = self.head(b_proj)
        self.rt(b_proj, "--agent", "shadow-builder-alias", "--at", h, "--request", "ab.co", "complete", ord2, "Updated doc.", "Doc saved.")
        self.assertEqual(self.rp("goal", "verify", "aliasbound", "--strict", "--trust-human", bhpk).returncode, 0)


if __name__ == "__main__":
    unittest.main()
