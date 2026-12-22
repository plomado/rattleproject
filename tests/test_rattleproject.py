"""Isolated regression and integration tests for the native Rattle rattleproject CLI.

Run with: python3 -I -B tests/test_rattleproject.py -v
"""
import json
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest

REPO = Path(__file__).resolve().parents[1]
DEFAULT_BIN = REPO / "bin" / "rattleproject-rust"
GROUPS = (
    "work-alpha",
    "work-beta",
    "work-gamma",
)
GROUPED_TEMPLATE = """# {Project title}

**{Status} · Updated YYYY-MM-DD**

**Purpose** — {What outcome does this project serve, and for whom?}

## Current result

{Give the latest finding or version.}

## Next actions

1. {First concrete step and how to check its outcome.}

{Rattletassk log link and first task ID, or link the existing tracker.}

## Decisions and evidence

- **YYYY-MM-DD** — {Decision or observation.}

## Completion criteria

- [ ] {Observable outcome that fulfills the purpose.}

## Handoff

{Where to resume, what to preserve and what to verify before continuing.}
"""


def rp_bin():
    env_bin = os.environ.get("RATTLEPROJECT")
    candidate = Path(env_bin) if env_bin else DEFAULT_BIN
    if not candidate.is_file():
        raise unittest.SkipTest(f"rattleproject binary not found at {candidate}; run bash build.sh rust")
    return candidate


def rt_env():
    rt_cli = shutil.which("rattletassk") or str(Path.home() / ".local/bin/rattletassk")
    if not Path(rt_cli).exists():
        raise unittest.SkipTest("rattletassk CLI not found")
    return dict(PATH=f"{Path(rt_cli).parent}:/opt/homebrew/bin:/usr/bin:/bin", HOME=str(Path.home()))


def run_rt(cwd, env, *args):
    res = subprocess.run(
        [str(Path(env["PATH"].split(":")[0]) / "rattletassk"), *args],
        cwd=cwd, env=env, capture_output=True, text=True, check=True, timeout=20,
    )
    return res.stdout.strip()


class ZeroConfigTests(unittest.TestCase):
    def setUp(self):
        td = tempfile.TemporaryDirectory()
        self.addCleanup(td.cleanup)
        self.root = Path(td.name).resolve()
        self.env = rt_env()
        self.bin = rp_bin()

    def rp(self, *args, input_text=None, cwd=None):
        return subprocess.run(
            [str(self.bin), *args],
            cwd=cwd or self.root, env=self.env, input=input_text,
            capture_output=True, text=True, timeout=20,
        )

    def test_version_help_and_bad_inputs(self):
        ver = self.rp("--version")
        self.assertEqual(ver.returncode, 0)
        self.assertTrue(ver.stdout.strip().startswith("rattleproject "))

        hp = self.rp("--help")
        self.assertEqual(hp.returncode, 0)
        for cmd in ("init", "adopt", "link", "unlink", "verify", "status", "next", "brief", "blocked", "reviews", "find", "doctor", "run"):
            self.assertIn(cmd, hp.stdout)

        for bad in ("../escape", "/abs/path", "a/../../b", ""):
            res = self.rp("init", bad, "--title", "Bad", "--purpose", "Test bad path.",
                          "--next", "Check bad path.", "--done", "Rejected cleanly.")
            self.assertNotEqual(res.returncode, 0, bad)
            self.assertIn("Error:", res.stderr)

        for bad_date in ("2026-02-29", "2100-02-29", "2026-04-31", "0000-01-01"):
            res = self.rp("init", "bad-date", "--date", bad_date, "--title", "Bad",
                          "--purpose", "Test calendar validation.", "--next", "Reject bad date.",
                          "--done", "Bad date refused.")
            self.assertNotEqual(res.returncode, 0, bad_date)
            self.assertIn("calendar date", res.stderr)

        # Valid leap day succeeds
        ok = self.rp("init", "leap", "--date", "2028-02-29", "--title", "Leap",
                     "--purpose", "Test leap year.", "--next", "Verify leap date.",
                     "--done", "Leap project verifies with OK 3.")
        self.assertEqual(ok.returncode, 0, ok.stderr)
        self.assertIn("2028-02-29", (self.root / "leap/README.md").read_text(encoding="utf-8"))

        # Duplicate flag rejected
        dup = self.rp("init", "dup", "--title", "A", "--title", "B",
                      "--purpose", "Test dup.", "--next", "Check dup.", "--done", "Rejected.")
        self.assertNotEqual(dup.returncode, 0)
        self.assertIn("Duplicate --title", dup.stderr)

    def test_init_rollback_verify_status_next_brief_find_doctor_and_run(self):
        # Rollback on terse --done
        bad = self.rp("init", "alpha", "--title", "Alpha", "--purpose", "Test rollback.",
                      "--next", "Try terse done.", "--done", "Done.")
        self.assertNotEqual(bad.returncode, 0)
        self.assertIn("needs_detail", bad.stderr)
        self.assertFalse((self.root / "alpha").exists())

        # Create two projects, raise priority on beta, test cross-project ranking
        ok_a = self.rp("init", "apps/alpha", "--title", "Alpha", "--purpose", "Track Alpha work.",
                       "--next", "Verify Alpha builds.", "--done", "Alpha verifies with OK 3.")
        self.assertEqual(ok_a.returncode, 0, ok_a.stderr)
        alpha = self.root / "apps/alpha"
        self.assertEqual(sorted(p.name for p in alpha.iterdir()), ["README.md", "project.jsonl"])

        ok_b = self.rp("init", "ops/beta", "--title", "Beta", "--purpose", "Track Beta deploy.",
                       "--next", "Ship urgent Beta patch.", "--done", "Beta patch deployed and verified.")
        self.assertEqual(ok_b.returncode, 0, ok_b.stderr)
        beta = self.root / "ops/beta"

        # Raise beta task priority to high, add a handoff note, record a decision, and add a blocked task + review task
        b_tasks = json.loads(run_rt(beta, self.env, "list", "--json"))["tasks"]
        b_tid = b_tasks[0]["task"]
        worker = run_rt(beta, self.env, "worker", "tester")
        head = run_rt(beta, self.env, "verify").split()[2]
        run_rt(beta, self.env, "--agent", worker, "--at", head, "--request", "p1", "priority", b_tid, "high")
        head = run_rt(beta, self.env, "verify").split()[2]
        run_rt(beta, self.env, "--agent", worker, "--at", head, "--request", "cb1", "claim", b_tid)
        head = run_rt(beta, self.env, "verify").split()[2]
        run_rt(beta, self.env, "--agent", worker, "--at", head, "--request", "h1",
               "handoff", b_tid, "Check TLS smoke test before closing.")
        head = run_rt(beta, self.env, "verify").split()[2]
        run_rt(beta, self.env, "--agent", worker, "--at", head, "--request", "d1",
               "decision", "Keep deployments automated.", "Manual steps introduce drift.")
        head = run_rt(beta, self.env, "verify").split()[2]
        c2 = json.loads(run_rt(beta, self.env, "--agent", worker, "--at", head, "--request", "c2",
                               "create", "Rotate staging certs", "New certs verified over TLS."))
        held_tid = c2["task"]
        head = run_rt(beta, self.env, "verify").split()[2]
        run_rt(beta, self.env, "--agent", worker, "--at", head, "--request", "b1",
               "block", held_tid, "Waiting on DNS window.")
        head = run_rt(beta, self.env, "verify").split()[2]
        c3 = json.loads(run_rt(beta, self.env, "--agent", worker, "--at", head, "--request", "c3",
                               "create", "Audit rollback checklist", "Checklist reviewed by peer."))
        rev_tid = c3["task"]
        head = run_rt(beta, self.env, "verify").split()[2]
        run_rt(beta, self.env, "--agent", worker, "--at", head, "--request", "rq1", "require", rev_tid, "peer")
        head = run_rt(beta, self.env, "verify").split()[2]
        run_rt(beta, self.env, "--agent", worker, "--at", head, "--request", "cl1", "claim", rev_tid)
        head = run_rt(beta, self.env, "verify").split()[2]
        run_rt(beta, self.env, "--agent", worker, "--at", head, "--request", "sb1",
               "submit", rev_tid, "Verified rollback steps in staging sandbox.")

        # Verify single (fuzzy selector) & --all
        self.assertEqual(self.rp("verify", "alpha").returncode, 0)
        self.assertEqual(self.rp("--verify", "--all").returncode, 0)

        # path and head helpers
        p_out = self.rp("path", "beta")
        self.assertEqual(p_out.returncode, 0, p_out.stderr)
        self.assertEqual(Path(p_out.stdout.strip()).resolve(), beta.resolve())
        h_out = self.rp("head", "beta")
        self.assertEqual(h_out.returncode, 0, h_out.stderr)
        self.assertEqual(len(h_out.stdout.strip()), 64)
        self.assertEqual(h_out.stdout.strip(), run_rt(beta, self.env, "verify").split()[2])

        # Status JSON
        st = json.loads(self.rp("status", "--json").stdout)
        self.assertEqual(len(st["projects"]), 2)
        self.assertTrue(all(p["verified"] and not p["linked"] for p in st["projects"]))

        # Global next ranks high-priority beta task BEFORE normal alpha task and surfaces handoff
        nt_txt = self.rp("next")
        self.assertIn("Check TLS smoke test before closing.", nt_txt.stdout)
        nt = json.loads(self.rp("next", "--json").stdout)
        self.assertEqual(nt["total"], 2)
        self.assertEqual(nt["ranked"][0]["project"], "ops/beta")
        self.assertEqual(nt["ranked"][0]["priority"], "high")
        self.assertIn("Check TLS smoke test before closing.", nt["ranked"][0]["handoff"])
        self.assertEqual(nt["ranked"][1]["project"], "apps/alpha")

        # --priority and --project and --all filters
        hi = json.loads(self.rp("next", "--json", "--priority", "high").stdout)
        self.assertEqual(hi["total"], 1)
        all_t = json.loads(self.rp("next", "--json", "--all").stdout)
        self.assertEqual(all_t["total"], 4)

        # Workspace brief (text + enriched JSON)
        br = self.rp("brief")
        self.assertEqual(br.returncode, 0, br.stderr)
        self.assertIn("Queue: 1 review · 0 claimed · 1 blocked · 2 eligible", br.stdout)
        self.assertIn("Waiting on DNS window.", br.stdout)
        self.assertIn("Keep deployments automated.", br.stdout)
        self.assertIn("Check TLS smoke test before closing.", br.stdout)
        br_j = json.loads(self.rp("brief", "--json").stdout)
        self.assertEqual(br_j["reviews"], 1)
        self.assertEqual(br_j["blocked"], 1)
        self.assertEqual(br_j["eligible"], 2)
        self.assertEqual(len(br_j["pendingReviews"]), 1)
        self.assertEqual(br_j["pendingReviews"][0]["reviewer"], "peer")
        self.assertEqual(len(br_j["blockedTasks"]), 1)
        self.assertEqual(len(br_j["latestDecisions"]), 1)
        self.assertIn("Check TLS smoke test before closing.", br_j["topNext"][0]["handoff"])
        self.assertTrue(all("goal" in w and "milestones" in w for w in br_j["workspace"]))

        # Single-project brief passthrough
        b_one = json.loads(self.rp("brief", "beta", "--json").stdout)
        self.assertEqual(b_one["project"], "Beta")

        # Blocked & reviews
        blk = json.loads(self.rp("blocked", "--json").stdout)
        self.assertEqual(blk["total"], 1)
        self.assertEqual(blk["tasks"][0]["hold"], "Waiting on DNS window.")
        rev = json.loads(self.rp("reviews", "--json").stdout)
        self.assertEqual(rev["total"], 1)
        self.assertEqual(rev["tasks"][0]["reviewer"], "peer")

        # Cross-project find
        fd = json.loads(self.rp("find", "automated", "--json").stdout)
        self.assertEqual(fd["total"], 1)
        self.assertEqual(fd["matches"][0]["project"], "ops/beta")

        # Doctor passes cleanly
        dr = self.rp("doctor")
        self.assertEqual(dr.returncode, 0, dr.stderr)
        self.assertIn("0 error(s)", dr.stdout)

        # run passthrough with and without --
        rn1 = self.rp("run", "alpha", "--", "verify")
        self.assertEqual(rn1.returncode, 0, rn1.stderr)
        self.assertTrue(rn1.stdout.startswith("OK 3 "))
        rn2 = self.rp("run", "alpha", "verify")
        self.assertEqual(rn2.returncode, 0, rn2.stderr)
        self.assertTrue(rn2.stdout.startswith("OK 3 "))

        # Ambiguous selector rejected
        self.rp("init", "other/alpha", "--title", "Alpha2", "--purpose", "Second alpha.",
                "--next", "Check ambiguity.", "--done", "Ambiguous run fails cleanly.")
        amb = self.rp("run", "alpha", "--", "verify")
        self.assertNotEqual(amb.returncode, 0)
        self.assertIn("Ambiguous", amb.stderr)

    def test_adopt_preserves_readme_and_rolls_back(self):
        proj = self.root / "legacy-note"
        proj.mkdir()
        orig = "# Legacy Note\n\nKeep me untouched.\n"
        (proj / "README.md").write_text(orig, encoding="utf-8")

        pv = self.rp("adopt", "legacy-note", "--preview",
                     "--purpose", "Adopt note.", "--next", "Audit note.",
                     "--done", "Log verifies with README unchanged.")
        self.assertEqual(pv.returncode, 0, pv.stderr)
        self.assertIn("Title: Legacy Note", pv.stderr)
        self.assertFalse((proj / "project.jsonl").exists())

        bad = self.rp("adopt", "legacy-note", "--purpose", "Adopt note.",
                      "--next", "Audit note.", "--done", "Done.")
        self.assertNotEqual(bad.returncode, 0)
        self.assertTrue(proj.is_dir())
        self.assertFalse((proj / "project.jsonl").exists())
        self.assertEqual((proj / "README.md").read_text(encoding="utf-8"), orig)

        ok = self.rp("adopt", "legacy-note", "--purpose", "Adopt note.",
                     "--next", "Audit note.", "--done", "Log verifies with README unchanged.")
        self.assertEqual(ok.returncode, 0, ok.stderr)
        self.assertEqual((proj / "README.md").read_text(encoding="utf-8"), orig)
        self.assertTrue((proj / "project.jsonl").is_file())

        dup = self.rp("adopt", "legacy-note", "--title", "Dup",
                      "--purpose", "Fail.", "--next", "Fail.", "--done", "Refused.")
        self.assertNotEqual(dup.returncode, 0)
        self.assertIn("already exists", dup.stderr)

    def test_link_relative_unlink_and_doctor_catches_corruption(self):
        with tempfile.TemporaryDirectory() as ext_td:
            ext = Path(ext_td).resolve() / "ext-repo"
            ext.mkdir()
            run_rt(ext, self.env, "init", "External")
            run_rt(ext, self.env, "create", "Ship external feature")
            orig_bytes = (ext / "project.jsonl").read_bytes()

            ptr = self.root / "ext-pointer"
            ptr.mkdir()
            (ptr / "README.md").write_text("# External Pointer\n", encoding="utf-8")

            pv = self.rp("link", "ext-pointer", str(ext), "--preview")
            self.assertEqual(pv.returncode, 0, pv.stderr)
            self.assertFalse((ptr / ".rattleproject-link.json").exists())

            lk = self.rp("link", "ext-pointer", str(ext), "--relative")
            self.assertEqual(lk.returncode, 0, lk.stderr)
            link_data = json.loads((ptr / ".rattleproject-link.json").read_text(encoding="utf-8"))
            self.assertFalse(Path(link_data["target"]).is_absolute())
            self.assertFalse((ptr / "project.jsonl").exists())

            # Read-only operations through the link leave target untouched
            self.assertEqual(self.rp("verify", "ext-pointer").returncode, 0)
            self.assertEqual(self.rp("verify", "--all").returncode, 0)
            st = json.loads(self.rp("status", "--json").stdout)
            row = next(r for r in st["projects"] if r["path"] == "ext-pointer")
            self.assertTrue(row["linked"] and row["verified"] and row["events"] == 2)
            self.assertEqual(json.loads(self.rp("next", "--json").stdout)["total"], 1)
            rn = self.rp("run", "ext-pointer", "--", "verify")
            self.assertEqual(rn.returncode, 0, rn.stderr)
            self.assertTrue(rn.stdout.startswith("OK 2 "))
            self.assertEqual((ext / "project.jsonl").read_bytes(), orig_bytes)

            # Ambiguous directory containing both project.jsonl and link fails verify & doctor
            (ptr / "project.jsonl").write_text("bad\n", encoding="utf-8")
            self.assertNotEqual(self.rp("verify", "ext-pointer").returncode, 0)
            self.assertNotEqual(self.rp("doctor").returncode, 0)
            (ptr / "project.jsonl").unlink()

            # Corrupt target caught by verify --all & doctor
            (ext / "project.jsonl").write_text("corrupt\n", encoding="utf-8")
            self.assertNotEqual(self.rp("verify", "--all").returncode, 0)
            dr = self.rp("doctor", "--json")
            self.assertNotEqual(dr.returncode, 0)
            self.assertEqual(json.loads(dr.stdout)["errors"], 1)

            # Unlink cleanly removes pointer without deleting target
            ul = self.rp("unlink", "ext-pointer")
            self.assertEqual(ul.returncode, 0, ul.stderr)
            self.assertFalse((ptr / ".rattleproject-link.json").exists())
            self.assertTrue((ext / "project.jsonl").is_file())


class GroupedConfigTests(unittest.TestCase):
    def setUp(self):
        td = tempfile.TemporaryDirectory()
        self.addCleanup(td.cleanup)
        self.root = Path(td.name).resolve()
        self.env = rt_env()
        self.bin = rp_bin()
        for g in GROUPS:
            (self.root / g).mkdir()
        (self.root / ".rattleproject.json").write_text(json.dumps({
            "version": 1,
            "groups": list(GROUPS),
            "datedFolders": True,
            "readmeTemplate": "README-template.md",
        }), encoding="utf-8")
        (self.root / "README-template.md").write_text(GROUPED_TEMPLATE, encoding="utf-8")

    def rp(self, *args, input_text=None, cwd=None):
        return subprocess.run(
            [str(self.bin), *args],
            cwd=cwd or self.root, env=self.env, input=input_text,
            capture_output=True, text=True, timeout=20,
        )

    def test_grouped_init_wizard_parent_discovery_and_root_override(self):
        lines = [
            "2", "wiz-proj", "2026-12-22", "Wizard Project",
            "Verify grouped mode.", "", "", "Check grouped output.",
            "Grouped project passes rattleproject verify with OK 3.", "",
        ]
        no = self.rp("--interactive", input_text="\n".join(lines + ["n"]) + "\n")
        self.assertEqual(no.returncode, 0, no.stderr)
        self.assertIn("Cancelled", no.stderr)
        self.assertFalse((self.root / "work-beta/2026-12-22-wiz-proj").exists())

        yes = self.rp("--interactive", input_text="\n".join(lines + ["y"]) + "\n")
        self.assertEqual(yes.returncode, 0, yes.stderr)
        nested = self.root / "work-beta/2026-12-22-wiz-proj"
        self.assertEqual(self.rp("verify", "work-beta/2026-12-22-wiz-proj").returncode, 0)

        # Running from inside a nested project directory auto-discovers workspace root
        st_nested = self.rp("status", "--managed", cwd=nested)
        self.assertEqual(st_nested.returncode, 0, st_nested.stderr)
        self.assertIn("work-beta/2026-12-22-wiz-proj", st_nested.stdout)

        # --root overrides cwd from anywhere
        st_root = self.rp("--root", str(self.root), "status", "--managed", cwd="/tmp")
        self.assertEqual(st_root.returncode, 0, st_root.stderr)
        self.assertIn("work-beta/2026-12-22-wiz-proj", st_root.stdout)

        # README-only dated folder shows up in grouped status
        plain = self.root / "work-gamma/2026-12-22-plain"
        plain.mkdir()
        (plain / "README.md").write_text("# Plain\n", encoding="utf-8")
        st = self.rp("status")
        self.assertEqual(st.returncode, 0, st.stderr)
        self.assertIn("2 projects (1 managed)", st.stdout)

    def test_concurrent_cross_group_init_race(self):
        # Launch two real native rattleproject processes racing on the same dated slug in two groups.
        p1 = subprocess.Popen(
            [
                str(self.bin), "init", "--group", "work-beta", "--name", "race",
                "--date", "2026-12-22", "--title", "Race B", "--purpose", "Lock test B.",
                "--next", "Verify winner B.", "--done", "Exactly one group wins the slug.",
            ],
            cwd=self.root, env=self.env, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True,
        )
        p2 = subprocess.Popen(
            [
                str(self.bin), "init", "--group", "work-gamma", "--name", "race",
                "--date", "2026-12-22", "--title", "Race G", "--purpose", "Lock test G.",
                "--next", "Verify winner G.", "--done", "Exactly one group wins the slug.",
            ],
            cwd=self.root, env=self.env, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True,
        )
        o1, e1 = p1.communicate(timeout=20)
        o2, e2 = p2.communicate(timeout=20)
        codes = sorted([p1.returncode, p2.returncode])
        self.assertEqual(codes[0], 0, f"Both failed: {e1} | {e2}")
        self.assertNotEqual(codes[1], 0, f"Both succeeded: {o1} | {o2}")
        winners = [g for g in ("work-beta", "work-gamma") if (self.root / g / "2026-12-22-race").exists()]
        self.assertEqual(len(winners), 1)
        self.assertEqual(self.rp("verify", "--all").returncode, 0)


if __name__ == "__main__":
    unittest.main()
