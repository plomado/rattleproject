"""Adversarial regression tests for hardened ux/v1 profile in rattleproject.

NOTE: Positive tests validate schema, manifest binding, dependency ordering,
and Ed25519 signature receipt verification ONLY (structural_and_cryptographic_receipts_only).
They do NOT constitute real UX quality proof or human usability acceptance.
"""
import base64
import hashlib
import json
import os
from pathlib import Path
import shutil
import struct
import subprocess
import tempfile
import unittest
import zlib

REPO = Path(__file__).resolve().parents[1]
DEFAULT_BIN = REPO / "bin" / "rattleproject-rust"


def make_png(width=320, height=200, color=(40, 90, 180, 255)):
    """Generate a valid PNG meeting minimum size (>=1024 bytes) & dims (>=320x200)."""
    def chunk(tag, data):
        crc = zlib.crc32(tag + data) & 0xFFFFFFFF
        return struct.pack(">I", len(data)) + tag + data + struct.pack(">I", crc)

    # Add deterministic pattern bytes so compressed IDAT exceeds 1024 bytes cleanly.
    rows = []
    for y in range(height):
        row = bytearray([0])
        for x in range(width):
            r = (color[0] + x * 7 + y * 3) & 0xFF
            g = (color[1] + x * 5 + y * 11) & 0xFF
            b = (color[2] + x * 13 + y * 2) & 0xFF
            row.extend((r, g, b, color[3]))
        rows.append(bytes(row))
    raw = b"".join(rows)
    ihdr = struct.pack(">IIBBBBB", width, height, 8, 6, 0, 0, 0)
    png = (
        b"\x89PNG\r\n\x1a\n"
        + chunk(b"IHDR", ihdr)
        + chunk(b"IDAT", zlib.compress(raw))
        + chunk(b"IEND", b"")
    )
    if width >= 320 and height >= 200:
        assert len(png) >= 1024, len(png)
    return png


def sha256_file(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def rp_bin():
    env_bin = os.environ.get("RATTLEPROJECT")
    c = Path(env_bin) if env_bin else DEFAULT_BIN
    if not c.is_file():
        raise unittest.SkipTest(f"rattleproject binary not found at {c}")
    return c


def rt_env():
    rt_cli = shutil.which("rattletassk")
    if not rt_cli:
        raise unittest.SkipTest("rattletassk CLI not found on PATH")
    return dict(PATH=f"{Path(rt_cli).parent}:/opt/homebrew/bin:/usr/bin:/bin", HOME=str(Path.home()))


class HardenedUxProfileTests(unittest.TestCase):
    def setUp(self):
        td = tempfile.TemporaryDirectory()
        self.addCleanup(td.cleanup)
        self.root = Path(td.name).resolve()
        self.env = rt_env()
        self.bin = rp_bin()

    def rp(self, *args, cwd=None):
        return subprocess.run(
            [str(self.bin), *args], cwd=cwd or self.root, env=self.env,
            capture_output=True, text=True, timeout=20,
        )

    def rt(self, proj, *args, check=True):
        rt_cli = Path(self.env["PATH"].split(":")[0]) / "rattletassk"
        res = subprocess.run(
            [str(rt_cli), *args], cwd=proj, env=self.env,
            capture_output=True, text=True, timeout=20,
        )
        if check and res.returncode != 0:
            self.fail(f"rattletassk {args} failed ({res.returncode}): {res.stderr} {res.stdout}")
        return res

    def head(self, proj):
        return self.rt(proj, "verify").stdout.strip().split()[2]

    def make_keys(self, prefix="k"):
        kdir = self.root / f"keys-{prefix}"
        kdir.mkdir(exist_ok=True)
        human_key = kdir / "human.key"
        planner_key = kdir / "planner.key"
        self.rt(self.root, "keygen", str(human_key))
        self.rt(self.root, "keygen", str(planner_key))
        human_pk = self.rt(self.root, "pubkey", str(human_key)).stdout.strip()
        planner_pk = self.rt(self.root, "pubkey", str(planner_key)).stdout.strip()
        return str(human_key), human_pk, str(planner_key), planner_pk

    def register_authority(self, proj, hkey, hpk, pkey, ppk):
        h = self.head(proj)
        self.rt(proj, "--key", hkey, "--by", "owner-daniel", "--at", h, "--request", "auth.1",
                "authority", hpk, "owner-daniel")
        h = self.head(proj)
        self.rt(proj, "--key", hkey, "--by", "owner-daniel", "--at", h, "--request", "plan.1",
                "planner", "grant", ppk, "ind-reviewer")

    def init_project(self, name="exp", compact=False):
        args = ["init", name, "--title", "Generic Experience Lab",
                "--purpose", "Verify hardened ux/v1 structural and cryptographic receipts.",
                "--next", "Initial scaffold check.", "--done", "Scaffold verified cleanly."]
        if compact:
            args.append("--compact")
        res = self.rp(*args)
        self.assertEqual(res.returncode, 0, res.stderr)
        proj = self.root / name
        init_tid = json.loads(self.rt(proj, "list", "--json").stdout)["tasks"][0]["task"]
        return proj, init_tid

    def write_manifest_and_artifacts(self, proj, suffix="v1"):
        ev = proj / "evidence"
        ev.mkdir(exist_ok=True)
        bld = proj / "build"
        bld.mkdir(exist_ok=True)
        app_bin = bld / f"app-{suffix}.txt"
        app_bin.write_text(f"synthetic-build-payload-{suffix}\n", encoding="utf-8")
        man_path = ev / f"manifest-{suffix}.json"
        man_path.write_text(json.dumps({
            "files": [{"path": f"build/app-{suffix}.txt", "sha256": sha256_file(app_bin)}]
        }), encoding="utf-8")

        (ev / f"pre-design-{suffix}.md").write_text(
            f"# Pre-design {suffix}\nBenchmarked two real alternatives and failure recovery.\n", encoding="utf-8"
        )
        (ev / f"screen-{suffix}.png").write_bytes(make_png(320, 200, (40, 90, 180 if suffix == "v1" else 220, 255)))
        (ev / f"interactions-{suffix}.json").write_text(json.dumps({
            "steps": ["open-item", "disconnect-source-recover"],
            "completed": True,
            "dummyControlsFound": 0,
        }), encoding="utf-8")
        (ev / f"a11y-{suffix}.json").write_text(json.dumps({
            "checks": ["keyboard-tab-order", "contrast-check"],
            "passed": True,
        }), encoding="utf-8")
        rev_path = ev / f"review-{suffix}.json"
        rev_path.write_text(json.dumps({
            "uncoached": True,
            "visual": "pass",
            "usefulness": "pass",
            "design": "pass",
            "observations": ["navigation clear", "offline error reversible"],
        }), encoding="utf-8")
        verd_path = ev / f"verdict-{suffix}.md"
        verd_path.write_text(f"Synthetic human verdict fixture note {suffix}.\n", encoding="utf-8")
        cold_path = ev / f"cold-run-{suffix}.json"
        cold_path.write_text(json.dumps({
            "coldStart": True,
            "exitCode": 0,
            "steps": ["launch-clean-env-and-open"],
        }), encoding="utf-8")
        return {
            "app": app_bin,
            "manifest": f"evidence/manifest-{suffix}.json",
            "pre": f"evidence/pre-design-{suffix}.md",
            "shot": f"evidence/screen-{suffix}.png",
            "inter": f"evidence/interactions-{suffix}.json",
            "a11y": f"evidence/a11y-{suffix}.json",
            "rev": f"evidence/review-{suffix}.json",
            "rev_sha": sha256_file(rev_path),
            "verd": f"evidence/verdict-{suffix}.md",
            "cold": f"evidence/cold-run-{suffix}.json",
            "cold_sha": sha256_file(cold_path),
        }

    def setup_full_passing(self, name="exp", candidate="cand-a@r1", compact=False):
        proj, init_tid = self.init_project(name, compact=compact)
        hkey, hpk, pkey, ppk = self.make_keys(name)
        self.register_authority(proj, hkey, hpk, pkey, ppk)

        g_out = self.rp(
            "goal", "add", name, "Deliver generic experience",
            "--criteria", "All 6 ordered ux/v1 gates pass with signed receipts.",
            "--priority", "high", "--reviewer", "ind-reviewer", "--key", pkey, "--agent", "planner-1",
        )
        self.assertEqual(g_out.returncode, 0, g_out.stderr)
        goal_id = g_out.stdout.split()[2]
        w = self.rp("goal", "wire", name, goal_id, init_tid, "--key", pkey, "--agent", "planner-1")
        self.assertEqual(w.returncode, 0, w.stderr)

        arts = self.write_manifest_and_artifacts(proj, "v1")
        ap = self.rp(
            "goal", "profile", "apply", name, goal_id,
            "--profile", "ux/v1", "--candidate", candidate,
            "--manifest", arts["manifest"],
            "--reviewer", "ind-reviewer", "--user", "owner-daniel",
            "--key", pkey, "--agent", "planner-1",
        )
        self.assertEqual(ap.returncode, 0, ap.stderr)
        gates = {ln.strip().split(":", 1)[0].strip(): ln.strip().split(":", 1)[1].strip()
                 for ln in ap.stdout.splitlines()[1:]}

        # Complete ordinary init task as builder-1
        h = self.head(proj)
        self.rt(proj, "--agent", "builder-1", "--at", h, "--request", "cl.init", "claim", init_tid)
        h = self.head(proj)
        self.rt(proj, "--agent", "builder-1", "--at", h, "--request", "co.init", "complete", init_tid,
                "Checked scaffold layout.", "Scaffold ready for fixture.")

        # G1 -> G2 -> G3 -> G4 -> G5 -> G6 in strict order
        for cmd in [
            ("goal", "evidence", "pre-design", name, goal_id, "--candidate", candidate,
             "--references", "Host Finder,Cloud Drive", "--alternatives", "Sidebar tree,Column view",
             "--workflows", "Find and open,Recover offline", "--failure-states", "Offline,Corrupt",
             "--artifact", arts["pre"], "--agent", "builder-1"),
            ("goal", "evidence", "implementation", name, goal_id, "--candidate", candidate,
             "--screenshots", arts["shot"], "--interactions", arts["inter"],
             "--keyboard-a11y", arts["a11y"], "--agent", "builder-1"),
            ("goal", "evidence", "review", name, goal_id, "--candidate", candidate,
             "--artifact", arts["rev"], "--verdict", "pass",
             "--reviewer", "ind-reviewer", "--key", pkey, "--submit-by", "builder-1"),
            ("goal", "evidence", "acceptance", name, goal_id, "--candidate", candidate,
             "--verdict", "accept", "--review-sha256", arts["rev_sha"],
             "--rationale", "Accepted synthetic schema fixture after checking signed review.",
             "--artifact", arts["verd"], "--user", "owner-daniel", "--key", hkey, "--submit-by", "builder-1"),
            ("goal", "evidence", "cold-run", name, goal_id, "--candidate", candidate,
             "--artifact", arts["cold"], "--agent", "builder-1"),
            ("goal", "evidence", "shipment", name, goal_id, "--candidate", candidate,
             "--verdict", "acknowledge", "--cold-run-sha256", arts["cold_sha"],
             "--rationale", "Acknowledged synthetic fixture cold-run receipt for test only.",
             "--user", "owner-daniel", "--key", hkey, "--submit-by", "builder-1"),
        ]:
            r = self.rp(*cmd)
            self.assertEqual(r.returncode, 0, f"{cmd[:3]} failed: {r.stderr} {r.stdout}")

        h = self.head(proj)
        self.rt(proj, "--agent", "builder-1", "--at", h, "--request", "cl.g", "claim", goal_id)
        h = self.head(proj)
        self.rt(proj, "--agent", "builder-1", "--at", h, "--request", "sb.g", "submit", goal_id,
                "Submitted ordered ux/v1 gates for signed root approval.")
        h = self.head(proj)
        self.rt(proj, "--by", "ind-reviewer", "--key", pkey, "--at", h, "--request", "ap.g", "approve", goal_id,
                "Planner approved root goal after all 6 signed gates.")

        return proj, goal_id, gates, arts, (hkey, hpk, pkey, ppk)

    def gap_kinds(self, name, *extra, strict=True):
        args = ["goal", "gaps", name, "--json"]
        if strict:
            args.append("--strict")
        args.extend(extra)
        res = self.rp(*args)
        self.assertEqual(res.returncode, 0, res.stderr)
        data = json.loads(res.stdout)
        return {g["kind"] for g in data["projects"][0]["gaps"]}, data["projects"][0]["gaps"]

    def test_valid_signed_fixture_and_scope_note(self):
        proj, goal_id, _, _, (_, hpk, _, _) = self.setup_full_passing("valid")
        # NO-MASKING: omitting --trust-human MUST FAIL even when in-log Ed25519 keys are self-consistent!
        unpinned = self.rp("goal", "verify", "valid", "--strict", "--json")
        self.assertNotEqual(unpinned.returncode, 0)
        uj = json.loads(unpinned.stdout)
        self.assertFalse(uj["verified"])
        self.assertFalse(uj["subjectiveUxEvaluated"])
        self.assertEqual(uj["humanAuthorization"], "untrusted_no_anchor")
        u_kinds, _ = self.gap_kinds("valid")
        self.assertIn("ux_human_trust_unpinned", u_kinds)

        # Pinned via --trust-human passes structural + crypto receipt verification only.
        v = self.rp("goal", "verify", "valid", "--strict", "--trust-human", hpk, "--json")
        self.assertEqual(v.returncode, 0, v.stdout + v.stderr)
        vj = json.loads(v.stdout)
        self.assertTrue(vj["verified"])
        self.assertFalse(vj["subjectiveUxEvaluated"])
        self.assertEqual(vj["humanAuthorization"], "cryptographically_verified_against_pinned_key")
        self.assertEqual(vj["verificationScope"], "structural_and_cryptographic_receipts_only")
        # Untrusted / wrong --trust-human key fails closed!
        bad_tk = self.rp("goal", "verify", "valid", "--strict", "--trust-human", "a" * 64, "--json")
        self.assertNotEqual(bad_tk.returncode, 0)
        # Workspace config trustedHumanKey works and conflicting --trust-human fails closed.
        cfg_file = self.root / ".rattleproject.json"
        cfg_file.write_text(json.dumps({"version": 1, "trustedHumanKey": hpk}), encoding="utf-8")
        try:
            v_cfg = self.rp("goal", "verify", "valid", "--strict", "--json")
            self.assertEqual(v_cfg.returncode, 0, v_cfg.stdout + v_cfg.stderr)
            self.assertNotEqual(self.rp("goal", "verify", "valid", "--strict", "--trust-human", "b" * 64).returncode, 0)
        finally:
            cfg_file.unlink()

    def test_external_sig_revoked_planner_and_cross_role_keys(self):
        # Test external --sig PUBKEY:SIG on G6 shipment (no --key passed to rattleproject).
        proj, goal_id, gates, arts, (hkey, hpk, pkey, ppk) = self.setup_full_passing("extsig")
        show = json.loads(self.rp("goal", "profile", "show", "extsig", "--json").stdout)
        pseq = show["profiles"]["active"][0]["profileSeq"]
        # Reopen G6 and submit for re-approval using external offline signature.
        h = self.head(proj)
        self.rt(proj, "--by", "owner-daniel", "--at", h, "--request", "ext.re", "reopen", gates["shipment"], "Test external signature.")
        h = self.head(proj)
        self.rt(proj, "--agent", "builder-1", "--at", h, "--request", "ext.cl", "claim", gates["shipment"])
        h = self.head(proj)
        self.rt(proj, "--agent", "builder-1", "--at", h, "--request", "ext.sb", "submit", gates["shipment"], "Resubmitted for external signature.")
        ver = self.rt(proj, "verify").stdout.strip().split()
        next_seq = str(int(ver[1]) + 1)
        prev_head = ver[2]
        rationale = "Acknowledged shipment using offline external Ed25519 signature."
        body = (
            f"[ux-ship:ux/v1]\ngoal={goal_id}\ngate=shipment\ncandidate=cand-a@r1\n"
            f"manifest_sha256={sha256_file(proj / arts['manifest'])}\nprofile_seq={pseq}\n"
            f"verdict=acknowledge\ncold_run_sha256={arts['cold_sha']}\nrationale={rationale}"
        )
        sig_out = self.rt(proj, "--key", hkey, "sign", next_seq, prev_head, "approve", gates["shipment"], body).stdout.strip()
        ship_ext = self.rp(
            "goal", "evidence", "shipment", "extsig", goal_id,
            "--candidate", "cand-a@r1", "--verdict", "acknowledge",
            "--cold-run-sha256", arts["cold_sha"], "--rationale", rationale,
            "--user", "owner-daniel", "--sig", sig_out,
        )
        self.assertEqual(ship_ext.returncode, 0, ship_ext.stderr)
        # Re-submit & approve root goal after G6 reopened.
        h = self.head(proj)
        self.rt(proj, "--agent", "builder-1", "--at", h, "--request", "ext.gcl", "claim", goal_id)
        h = self.head(proj)
        self.rt(proj, "--agent", "builder-1", "--at", h, "--request", "ext.gsb", "submit", goal_id, "Resubmit root after external sig.")
        h = self.head(proj)
        self.rt(proj, "--by", "ind-reviewer", "--key", pkey, "--at", h, "--request", "ext.gap", "approve", goal_id, "Approved after external G6 sig.")
        v_ext = self.rp("goal", "verify", "extsig", "--strict", "--trust-human", hpk, "--json")
        self.assertEqual(v_ext.returncode, 0, v_ext.stdout + v_ext.stderr)

        # Revoked planner key fails closed with ux_review_unauthenticated!
        h = self.head(proj)
        self.rt(proj, "--key", hkey, "--by", "owner-daniel", "--at", h, "--request", "rev.pl",
                "planner", "revoke", ppk, "Planner key rotated after review.")
        kinds_rp, _ = self.gap_kinds("extsig", "--trust-human", hpk)
        self.assertIn("ux_review_unauthenticated", kinds_rp)
        self.assertNotEqual(self.rp("goal", "verify", "extsig", "--strict", "--trust-human", hpk).returncode, 0)

        # Planner signing human gate (G4) fails closed with ux_human_unauthenticated!
        proj2, g2, gates2, arts2, (hkey2, hpk2, pkey2, ppk2) = self.setup_full_passing("crossrole")
        h = self.head(proj2)
        self.rt(proj2, "--by", "owner-daniel", "--at", h, "--request", "cr.re4", "reopen", gates2["human-acceptance"], "Test planner signing human gate.")
        p2_bad = self.rp(
            "goal", "evidence", "acceptance", "crossrole", g2,
            "--candidate", "cand-a@r1", "--verdict", "accept",
            "--review-sha256", arts2["rev_sha"],
            "--rationale", "Planner attempting to sign human acceptance gate.",
            "--user", "owner-daniel", "--key", pkey2, "--submit-by", "builder-1",
        )
        self.assertEqual(p2_bad.returncode, 0, p2_bad.stderr)
        kinds_cr4, _ = self.gap_kinds("crossrole", "--trust-human", hpk2)
        self.assertIn("ux_human_unauthenticated", kinds_cr4)

        # Human signing reviewer gate (G3) fails closed with ux_review_unauthenticated!
        h = self.head(proj2)
        self.rt(proj2, "--by", "ind-reviewer", "--at", h, "--request", "cr.re3", "reopen", gates2["independent-review"], "Test human signing review gate.")
        p3_bad = self.rp(
            "goal", "evidence", "review", "crossrole", g2,
            "--candidate", "cand-a@r1", "--artifact", arts2["rev"],
            "--verdict", "pass", "--reviewer", "ind-reviewer",
            "--key", hkey2, "--submit-by", "builder-1",
        )
        self.assertEqual(p3_bad.returncode, 0, p3_bad.stderr)
        kinds_cr3, _ = self.gap_kinds("crossrole", "--trust-human", hpk2)
        self.assertIn("ux_review_unauthenticated", kinds_cr3)

    def test_nonstrict_cannot_bypass_required_or_corrupt_profile(self):
        proj, goal_id, _, arts, (_, hpk, _, _) = self.setup_full_passing("nonstrict")
        base = self.rp("goal", "verify", "nonstrict", "--trust-human", hpk, "--json")
        self.assertEqual(base.returncode, 0, base.stdout + base.stderr)
        bj = json.loads(base.stdout)
        self.assertFalse(bj["strict"])
        self.assertTrue(bj["verified"])
        self.assertEqual(bj["projects"][0]["gaps"], 0)
        self.assertEqual(self.rp("goal", "profile", "require", "nonstrict", "--profile", "ux/v1", "--agent", "planner-1").returncode, 0)
        self.assertEqual(self.rp("goal", "verify", "nonstrict", "--trust-human", hpk).returncode, 0)
        # Corrupt evidence file -> BOTH strict AND non-strict verify FAIL with exact gap!
        (proj / arts["shot"]).write_bytes(make_png(320, 200, (255, 0, 0, 255)))
        self.assertNotEqual(self.rp("goal", "verify", "nonstrict", "--strict", "--trust-human", hpk).returncode, 0)
        self.assertNotEqual(self.rp("goal", "verify", "nonstrict", "--trust-human", hpk).returncode, 0)
        self.assertNotEqual(self.rp("goal", "verify", "nonstrict", "--require-profile", "ux/v1", "--trust-human", hpk).returncode, 0)
        ns_kinds, ns_gaps = self.gap_kinds("nonstrict", "--trust-human", hpk, strict=False)
        self.assertEqual(ns_kinds, {"ux_artifact_invalid"})
        self.assertEqual(len(ns_gaps), 1)
        # Passing legacy project with pinned authority fails --require-profile without --strict with exact gap!
        om_proj, om_tid = self.init_project("omitted")
        ohkey, ohpk, opkey, oppk = self.make_keys("omitted")
        self.register_authority(om_proj, ohkey, ohpk, opkey, oppk)
        om_gid = self.rp("goal", "add", "omitted", "Legacy goal", "--criteria", "Done cleanly.",
                         "--reviewer", "ind-reviewer", "--key", opkey, "--agent", "planner-1").stdout.split()[2]
        self.assertEqual(self.rp("goal", "wire", "omitted", om_gid, om_tid, "--key", opkey, "--agent", "planner-1").returncode, 0)
        h = self.head(om_proj)
        self.rt(om_proj, "--agent", "builder-1", "--at", h, "--request", "om.cl", "claim", om_tid)
        h = self.head(om_proj)
        self.rt(om_proj, "--agent", "builder-1", "--at", h, "--request", "om.co", "complete", om_tid, "Scaffold checked.", "Ready.")
        h = self.head(om_proj)
        self.rt(om_proj, "--agent", "builder-1", "--at", h, "--request", "om.gcl", "claim", om_gid)
        h = self.head(om_proj)
        self.rt(om_proj, "--agent", "builder-1", "--at", h, "--request", "om.gsb", "submit", om_gid, "Submitted legacy goal.")
        h = self.head(om_proj)
        self.rt(om_proj, "--by", "ind-reviewer", "--key", opkey, "--at", h, "--request", "om.gap", "approve", om_gid, "Approved legacy goal.")
        self.assertEqual(self.rp("goal", "verify", "omitted", "--trust-human", ohpk).returncode, 0)
        self.assertNotEqual(self.rp("goal", "verify", "omitted", "--require-profile", "ux/v1", "--trust-human", ohpk).returncode, 0)
        kinds, om_gaps = self.gap_kinds("omitted", "--require-profile", "ux/v1", "--trust-human", ohpk, strict=False)
        self.assertEqual(kinds, {"ux_profile_omitted"})
        self.assertEqual(len(om_gaps), 1)

    def test_changed_build_bytes_same_label_fails(self):
        proj, _, _, arts, (_, hpk, _, _) = self.setup_full_passing("bound")
        self.assertEqual(self.rp("goal", "verify", "bound", "--strict", "--trust-human", hpk).returncode, 0)
        # Modify the bound build file without changing candidate label!
        arts["app"].write_text("tampered-build-bytes-same-label\n", encoding="utf-8")
        self.assertNotEqual(self.rp("goal", "verify", "bound", "--strict", "--trust-human", hpk).returncode, 0)
        kinds, gaps = self.gap_kinds("bound", "--trust-human", hpk)
        self.assertEqual(kinds, {"ux_candidate_modified"})
        self.assertEqual(len(gaps), 1)

    def test_stale_review_after_replacing_impl_same_candidate(self):
        proj, goal_id, gates, arts, (hkey, hpk, pkey, ppk) = self.setup_full_passing("stale")
        self.assertEqual(self.rp("goal", "verify", "stale", "--strict", "--trust-human", hpk).returncode, 0)
        # Replace G2 implementation on same candidate (fixed reopen->claim->complete!).
        new_shot = proj / "evidence/screen-v1b.png"
        new_shot.write_bytes(make_png(320, 200, (10, 200, 120, 255)))
        rep = self.rp(
            "goal", "evidence", "implementation", "stale", goal_id,
            "--candidate", "cand-a@r1",
            "--screenshots", "evidence/screen-v1b.png",
            "--interactions", arts["inter"],
            "--keyboard-a11y", arts["a11y"],
            "--agent", "builder-1",
        )
        self.assertEqual(rep.returncode, 0, rep.stderr)
        # Even if builder re-submits and reviewer re-approves ONLY root goal, strict MUST FAIL!
        kinds, _ = self.gap_kinds("stale", "--trust-human", hpk)
        self.assertTrue("ux_gate_incomplete" in kinds or "ux_stale_downstream_gate" in kinds, kinds)
        self.assertNotEqual(self.rp("goal", "verify", "stale", "--strict", "--trust-human", hpk).returncode, 0)

    def test_fake_2x2_png_and_dummy_json_rejected(self):
        proj, init_tid = self.init_project("fake")
        hkey, hpk, pkey, ppk = self.make_keys("fake")
        self.register_authority(proj, hkey, hpk, pkey, ppk)
        goal_id = self.rp(
            "goal", "add", "fake", "Fake test", "--criteria", "Reject fake evidence.",
            "--reviewer", "ind-reviewer", "--key", pkey, "--agent", "planner-1",
        ).stdout.split()[2]
        arts = self.write_manifest_and_artifacts(proj, "v1")
        self.assertEqual(self.rp(
            "goal", "profile", "apply", "fake", goal_id, "--profile", "ux/v1",
            "--candidate", "c@1", "--manifest", arts["manifest"],
            "--reviewer", "ind-reviewer", "--user", "owner-daniel", "--key", pkey, "--agent", "planner-1",
        ).returncode, 0)
        # 2x2 solid PNG rejected!
        tiny = proj / "evidence/tiny.png"
        tiny.write_bytes(make_png(2, 2))
        r_tiny = self.rp(
            "goal", "evidence", "implementation", "fake", goal_id, "--candidate", "c@1",
            "--screenshots", "evidence/tiny.png", "--interactions", arts["inter"],
            "--keyboard-a11y", arts["a11y"], "--agent", "builder-1",
        )
        self.assertNotEqual(r_tiny.returncode, 0)
        # Dummy interactions JSON rejected!
        bad_i = proj / "evidence/bad-int.json"
        bad_i.write_text(json.dumps({"steps": ["one"], "completed": True, "dummyControlsFound": 1}), encoding="utf-8")
        self.assertNotEqual(self.rp(
            "goal", "evidence", "implementation", "fake", goal_id, "--candidate", "c@1",
            "--screenshots", arts["shot"], "--interactions", "evidence/bad-int.json",
            "--keyboard-a11y", arts["a11y"], "--agent", "builder-1",
        ).returncode, 0)
        # Symlink, traversal, and shell metacharacters rejected without executing!
        sentinel = self.root / "sentinel"
        out_f = self.root / "outside.md"
        out_f.write_text("ext", encoding="utf-8")
        (proj / "evidence/sym.md").symlink_to(out_f)
        for bad_art in ("../outside.md", "evidence/sym.md", f"$(touch {sentinel}).md"):
            r_b = self.rp(
                "goal", "evidence", "pre-design", "fake", goal_id, "--candidate", "c@1",
                "--references", "RefA", "--alternatives", "Alt1,Alt2",
                "--workflows", "WF", "--failure-states", "Fail",
                "--artifact", bad_art, "--agent", "builder-1",
            )
            self.assertNotEqual(r_b.returncode, 0)
        self.assertFalse(sentinel.exists())

    def test_profile_rebind_amend_and_reordered_gates(self):
        proj, goal_id, gates, arts, (hkey, hpk, pkey, ppk) = self.setup_full_passing("rebind")
        self.assertEqual(self.rp("goal", "verify", "rebind", "--strict", "--trust-human", hpk).returncode, 0)
        # Re-applying profile refused by CLI!
        self.assertNotEqual(self.rp(
            "goal", "profile", "apply", "rebind", goal_id, "--profile", "ux/v1",
            "--candidate", "cand-a@r2", "--manifest", arts["manifest"],
            "--reviewer", "ind-reviewer", "--user", "owner-daniel", "--key", pkey, "--agent", "planner-1",
        ).returncode, 0)
        # Direct rebinding decision caught by replay with exact isolated gap!
        h = self.head(proj)
        fake_dec = (
            f"[profile:ux/v1] goal={goal_id} candidate=cand-a@r9 manifest=file:{arts['manifest']}#sha256:{sha256_file(proj/arts['manifest'])} "
            f"pre_design={gates['pre-design']} implementation={gates['implementation']} independent_review={gates['independent-review']} "
            f"human_acceptance={gates['human-acceptance']} cold_run={gates['cold-run']} shipment={gates['shipment']}"
        )
        self.rt(proj, "--agent", "planner-1", "--at", h, "--request", "reb.1", "decision", fake_dec, "Attempting silent rebind.")
        kinds, reb_gaps = self.gap_kinds("rebind", "--trust-human", hpk)
        self.assertEqual(kinds, {"ux_profile_rebound"})
        self.assertEqual(len(reb_gaps), 1)

        # Audited amendment on clean project requires downstream human re-acknowledgment!
        proj2, g2, _, arts2, (_, hpk2, pkey2, _) = self.setup_full_passing("amend")
        self.assertEqual(self.rp("goal", "verify", "amend", "--strict", "--trust-human", hpk2).returncode, 0)
        show = json.loads(self.rp("goal", "profile", "show", "amend", "--json").stdout)
        pseq = show["profiles"]["active"][0]["profileSeq"]
        arts2b = self.write_manifest_and_artifacts(proj2, "v2")
        am = self.rp(
            "goal", "profile", "amend", "amend", g2, "--supersedes", str(pseq),
            "--candidate", "cand-a@r2", "--manifest", arts2b["manifest"],
            "--reason", "Audited manifest amendment for v2 build.", "--agent", "planner-1",
        )
        self.assertEqual(am.returncode, 0, am.stderr)
        kinds_a, _ = self.gap_kinds("amend", "--trust-human", hpk2)
        self.assertEqual(kinds_a, {"ux_amendment_unacknowledged", "ux_stale_candidate"})

        # Unlinking ordering edge G3->G2 fails with ux_gate_order_invalid (no trust-unpinned masking)!
        proj3, g3, gates3, _, (_, hpk3, pkey3, _) = self.setup_full_passing("order")
        self.assertEqual(self.rp("goal", "verify", "order", "--strict", "--trust-human", hpk3).returncode, 0)
        h = self.head(proj3)
        self.rt(proj3, "--by", "planner-1", "--at", h, "--request", "re.g3", "reopen", gates3["independent-review"], "Reopen to tamper chain.")
        h = self.head(proj3)
        self.rt(proj3, "--by", "planner-1", "--key", pkey3, "--at", h, "--request", "un.g3", "unneed", gates3["independent-review"], gates3["implementation"])
        kinds_o, _ = self.gap_kinds("order", "--trust-human", hpk3)
        self.assertIn("ux_gate_order_invalid", kinds_o)
        self.assertNotIn("ux_human_trust_unpinned", kinds_o)

    def test_auth_separation_reviewer_built_task_and_same_roles(self):
        # Reviewer == User rejected!
        proj0, init0 = self.init_project("samerole")
        hkey0, hpk0, pkey0, ppk0 = self.make_keys("samerole")
        self.register_authority(proj0, hkey0, hpk0, pkey0, ppk0)
        g0_res = self.rp("goal", "add", "samerole", "Role check", "--criteria", "Distinct reviewer and human roles required.",
                         "--reviewer", "shared-role", "--key", pkey0, "--agent", "planner-1")
        self.assertEqual(g0_res.returncode, 0, g0_res.stderr + g0_res.stdout)
        g0 = g0_res.stdout.split()[2]
        a0 = self.write_manifest_and_artifacts(proj0, "v1")
        self.assertNotEqual(self.rp(
            "goal", "profile", "apply", "samerole", g0, "--profile", "ux/v1",
            "--candidate", "c@1", "--manifest", a0["manifest"],
            "--reviewer", "shared-role", "--user", "shared-role", "--key", pkey0, "--agent", "planner-1",
        ).returncode, 0)

        # Unsigned arbitrary --by on review/acceptance fails closed!
        proj1, init1 = self.init_project("unsigned")
        g1 = self.rp("goal", "add", "unsigned", "No auth", "--criteria", "Need real crypto auth.",
                     "--reviewer", "ind-reviewer", "--agent", "planner-1").stdout.split()[2]
        a1 = self.write_manifest_and_artifacts(proj1, "v1")
        self.assertEqual(self.rp(
            "goal", "profile", "apply", "unsigned", g1, "--profile", "ux/v1",
            "--candidate", "c@1", "--manifest", a1["manifest"],
            "--reviewer", "ind-reviewer", "--user", "owner-daniel", "--agent", "planner-1",
        ).returncode, 0)
        kinds_u, _ = self.gap_kinds("unsigned")
        self.assertIn("ux_human_unauthenticated", kinds_u)
        self.assertIn("ux_review_unauthenticated", kinds_u)

        # Reviewer participating in an ordinary app-building task fails independence!
        proj2, g2, gates2, _, (_, hpk2, _, _) = self.setup_full_passing("revbuilt")
        self.assertEqual(self.rp("goal", "verify", "revbuilt", "--strict", "--trust-human", hpk2).returncode, 0)
        h = self.head(proj2)
        ord_tid = json.loads(self.rt(proj2, "--agent", "planner-1", "--at", h, "--request", "ord.c", "create", "Ordinary app task", "App code built.").stdout)["task"]
        h = self.head(proj2)
        self.rt(proj2, "--agent", "ind-reviewer", "--at", h, "--request", "ord.cl", "claim", ord_tid)
        h = self.head(proj2)
        self.rt(proj2, "--agent", "ind-reviewer", "--at", h, "--request", "ord.co", "complete", ord_tid, "Edited app code.", "App code updated.")
        kinds_rb, _ = self.gap_kinds("revbuilt", "--trust-human", hpk2)
        self.assertEqual(kinds_rb, {"ux_review_not_independent"})

    def test_empty_workspace_standards_done_undecomposed_and_compact_ids(self):
        # Empty workspace fails goal verify!
        empty = self.root / "empty-ws"
        empty.mkdir()
        self.assertNotEqual(self.rp("--root", str(empty), "goal", "verify", "--all").returncode, 0)

        # Pinned passing standards baseline, then isolated standards_error and missing_standards gaps!
        proj_s, g_s, _, _, (_, hpk_s, _, _) = self.setup_full_passing("stdtest")
        self.assertEqual(self.rp(
            "standards", "add", "STD-001", "Verify observable evidence",
            "--rule", "Require concrete artifacts for every completed gate.",
            "--enforce", "Run rattleproject goal verify --strict --require-standards.",
            "--why", "Prevent unverified completions.", "--severity", "critical", "--scope", "all",
        ).returncode, 0)
        self.assertEqual(self.rp(
            "goal", "verify", "stdtest", "--strict", "--trust-human", hpk_s, "--require-standards",
        ).returncode, 0)
        (self.root / "standards/bad.md").write_text("not frontmatter\n", encoding="utf-8")
        self.assertNotEqual(self.rp("goal", "verify", "stdtest", "--strict", "--trust-human", hpk_s).returncode, 0)
        se_kinds, se_gaps = self.gap_kinds("stdtest", "--trust-human", hpk_s)
        self.assertEqual(se_kinds, {"standards_error"})
        self.assertEqual(len(se_gaps), 1)
        (self.root / "standards/bad.md").unlink()
        self.assertEqual(self.rp(
            "goal", "verify", "stdtest", "--strict", "--trust-human", hpk_s, "--require-standards",
        ).returncode, 0)
        self.assertEqual(self.rp(
            "standards", "update", "STD-001", "--status", "deprecated",
            "--note", "Isolate missing_standards check.",
        ).returncode, 0)
        self.assertEqual(self.rp("goal", "verify", "stdtest", "--strict", "--trust-human", hpk_s).returncode, 0)
        self.assertNotEqual(self.rp(
            "goal", "verify", "stdtest", "--strict", "--trust-human", hpk_s, "--require-standards",
        ).returncode, 0)
        ms_kinds, ms_gaps = self.gap_kinds("stdtest", "--trust-human", hpk_s, "--require-standards")
        self.assertEqual(ms_kinds, {"missing_standards"})
        self.assertEqual(len(ms_gaps), 1)

        # Done undecomposed milestone fails strict verify with undecomposed_goal!
        proj_u, _ = self.init_project("undecomp")
        gu = self.rp("goal", "add", "undecomp", "Bare done", "--criteria", "Criteria present.",
                     "--reviewer", "peer", "--agent", "b1").stdout.split()[2]
        h = self.head(proj_u)
        self.rt(proj_u, "--agent", "b1", "--at", h, "--request", "cu", "claim", gu)
        h = self.head(proj_u)
        self.rt(proj_u, "--agent", "b1", "--at", h, "--request", "su", "submit", gu, "Marked done without children.")
        h = self.head(proj_u)
        self.rt(proj_u, "--by", "peer", "--at", h, "--request", "au", "approve", gu, "Approved bare goal.")
        self.assertNotEqual(self.rp("goal", "verify", "undecomp", "--strict").returncode, 0)
        kinds_ud, _ = self.gap_kinds("undecomp")
        self.assertIn("undecomposed_goal", kinds_ud)

        # Compact v2 log works end-to-end AND resolves raw 22-char compact task IDs!
        proj_c, gc, _, _, (_, hpk_c, _, _) = self.setup_full_passing("compactp", compact=True)
        first_line = (proj_c / "project.jsonl").read_text(encoding="utf-8").splitlines()[0]
        self.assertTrue(first_line.startswith('{"v":2,'), first_line)
        compact_gid = base64.urlsafe_b64encode(bytes.fromhex(gc)).decode("ascii").rstrip("=")
        self.assertEqual(len(compact_gid), 22)
        show_c = self.rp("goal", "profile", "show", "compactp")
        self.assertEqual(show_c.returncode, 0, show_c.stderr)
        # Verify compact 22-char ID works in goal wire (idempotent check via existing child)
        raw_t0 = json.loads(self.rt(proj_c, "list", "--json").stdout)["tasks"][0]["task"]
        compact_t0 = base64.urlsafe_b64encode(bytes.fromhex(raw_t0)).decode("ascii").rstrip("=")
        wr = self.rp("goal", "wire", "compactp", compact_gid, compact_t0)
        self.assertEqual(wr.returncode, 0, wr.stderr)
        self.assertEqual(self.rp("goal", "verify", "compactp", "--strict", "--trust-human", hpk_c).returncode, 0)


if __name__ == "__main__":
    unittest.main()
