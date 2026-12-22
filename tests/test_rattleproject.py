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


class GoalEngineTests(unittest.TestCase):
    def setUp(self):
        td = tempfile.TemporaryDirectory()
        self.addCleanup(td.cleanup)
        self.root = Path(td.name).resolve()
        self.env = rt_env()
        self.bin = rp_bin()

    def rp(self, *args, cwd=None):
        return subprocess.run(
            [str(self.bin), *args],
            cwd=cwd or self.root, env=self.env,
            capture_output=True, text=True, timeout=20,
        )

    def complete_leaf(self, proj_dir, worker, tid, check, obs):
        h = run_rt(proj_dir, self.env, "verify").split()[2]
        run_rt(proj_dir, self.env, "--agent", worker, "--at", h, "--request", f"cl.{tid}.{h[:6]}", "claim", tid)
        h = run_rt(proj_dir, self.env, "verify").split()[2]
        run_rt(proj_dir, self.env, "--agent", worker, "--at", h, "--request", f"co.{tid}.{h[:6]}", "complete", tid, check, obs)

    def submit_and_approve(self, proj_dir, owner, reviewer, tid, evidence, note):
        h = run_rt(proj_dir, self.env, "verify").split()[2]
        run_rt(proj_dir, self.env, "--agent", owner, "--at", h, "--request", f"cl.{tid}.{h[:6]}", "claim", tid)
        h = run_rt(proj_dir, self.env, "verify").split()[2]
        run_rt(proj_dir, self.env, "--agent", owner, "--at", h, "--request", f"sb.{tid}.{h[:6]}", "submit", tid, evidence)
        h = run_rt(proj_dir, self.env, "verify").split()[2]
        run_rt(proj_dir, self.env, "--agent", reviewer, "--at", h, "--request", f"ap.{tid}.{h[:6]}", "approve", tid, note)

    def test_full_closed_loop_goal_decomposition_and_converge(self):
        self.assertEqual(
            self.rp("init", "app", "--title", "Production App",
                    "--purpose", "Ship a reliable app.", "--next", "Bootstrap initial scaffold.",
                    "--done", "Scaffold builds cleanly.").returncode, 0
        )
        proj = self.root / "app"
        w = run_rt(proj, self.env, "worker", "builder")
        rev = "peer-reviewer"

        # Capture initial scaffold task before adding goals
        init_tid = json.loads(run_rt(proj, self.env, "list", "--json"))["tasks"][0]["task"]

        # Add a root goal with independent reviewer -> verify --strict MUST fail (undecomposed_goal)
        g_add = self.rp("goal", "add", "app", "Ship v1", "--criteria", "All subgoals verified by peer.",
                        "--priority", "high", "--reviewer", rev, "--agent", w)
        self.assertEqual(g_add.returncode, 0, g_add.stderr)
        root_id = g_add.stdout.split()[2]

        # Complete initial orphan task and record a decision (constitution)
        self.complete_leaf(proj, w, init_tid, "Ran build check on the initial project scaffold.", "Scaffold compiled with zero errors and exited with status 0.")
        h = run_rt(proj, self.env, "verify").split()[2]
        run_rt(proj, self.env, "--agent", w, "--at", h, "--request", "dec1",
               "decision", "Validate all TLS certificates strictly.", "Security boundary requirement.")

        v0 = self.rp("goal", "verify", "app", "--strict", "--json")
        self.assertNotEqual(v0.returncode, 0)
        self.assertFalse(json.loads(v0.stdout)["verified"])
        gaps0 = json.loads(self.rp("goal", "gaps", "app", "--strict", "--json").stdout)
        self.assertTrue(any(g["kind"] == "undecomposed_goal" for g in gaps0["projects"][0]["gaps"]))

        # Decompose root goal into 2 subgoals
        dec1 = self.rp("goal", "decompose", "app", root_id,
                       "--subgoal", "Correctness", "--criteria", "Core logic passes all tests.",
                       "--subgoal", "Security", "--criteria", "TLS and auth checks verified.",
                       "--agent", w)
        self.assertEqual(dec1.returncode, 0, dec1.stderr)
        lines = [ln.strip() for ln in dec1.stdout.splitlines() if ln.strip().startswith("+ [subgoal]")]
        sg1, sg2 = lines[0].split()[2], lines[1].split()[2]

        # Decompose subgoal 1 into 2 tasks, subgoal 2 into 1 task
        d_sg1 = self.rp("goal", "decompose", "app", sg1,
                        "--task", "Write parser tests", "--done", "Parser unit suite passes.",
                        "--task", "Write ledger tests", "--done", "Ledger invariants pass.",
                        "--agent", w)
        self.assertEqual(d_sg1.returncode, 0, d_sg1.stderr)
        t_lines = [ln.strip() for ln in d_sg1.stdout.splitlines() if ln.strip().startswith("+ [task]")]
        t1, t2 = t_lines[0].split()[2], t_lines[1].split()[2]

        d_sg2 = self.rp("goal", "decompose", "app", sg2,
                        "--task", "Audit auth flow", "--done", "Auth rejects forged tokens.",
                        "--agent", w)
        self.assertEqual(d_sg2.returncode, 0, d_sg2.stderr)
        t3 = [ln.strip() for ln in d_sg2.stdout.splitlines() if ln.strip().startswith("+ [task]")][0].split()[2]

        # 3-level goal tree & deepest-leaf goal next
        gs = json.loads(self.rp("goal", "status", "app", "--json").stdout)
        self.assertEqual(gs["projects"][0]["goals"], 3)
        self.assertEqual(len(gs["projects"][0]["tree"][0]["children"]), 2)
        gn = json.loads(self.rp("goal", "next", "app", "--json").stdout)
        self.assertEqual(gn["actions"][0]["action"], "claim")
        self.assertIn("Correctness", gn["actions"][0]["unlocks"])

        # Complete t1 & t2, then dynamically discover a 3rd task for sg1 mid-flight
        self.complete_leaf(proj, w, t1, "Ran parser unit test suite against sample fixtures.", "All parser unit tests passed with zero failures.")
        self.complete_leaf(proj, w, t2, "Ran ledger invariant verification across replay cases.", "All ledger integrity checks passed with zero mismatches.")
        d_extra = self.rp("goal", "decompose", "app", sg1,
                          "--task", "Add fuzz test", "--done", "Fuzz corpus runs without panic.",
                          "--agent", w)
        self.assertEqual(d_extra.returncode, 0, d_extra.stderr)
        t_fuzz = [ln.strip() for ln in d_extra.stdout.splitlines() if ln.strip().startswith("+ [task]")][0].split()[2]

        # sg1 must still be blocked by t_fuzz
        h = run_rt(proj, self.env, "verify").split()[2]
        blocked_claim = subprocess.run(
            [str(Path(self.env["PATH"].split(":")[0]) / "rattletassk"),
             "--agent", w, "--at", h, "--request", "sg1.early", "claim", sg1],
            cwd=proj, env=self.env, capture_output=True, text=True,
        )
        self.assertNotEqual(blocked_claim.returncode, 0)

        # Complete remaining tasks and subgoals, approve root goal as independent reviewer
        self.complete_leaf(proj, w, t_fuzz, "Ran 10,000 fuzz inputs against parser entry point.", "Zero panics or hangs observed across all 10,000 inputs.")
        self.complete_leaf(proj, w, sg1, "Reviewed Correctness subgoal test outputs and logs.", "All 3 prerequisite tasks completed with passing evidence.")
        self.complete_leaf(proj, w, t3, "Tested forged JWT tokens against auth middleware.", "All forged tokens returned HTTP 401 and were rejected.")
        self.complete_leaf(proj, w, sg2, "Reviewed Security subgoal audit outputs and logs.", "Auth token verification passed all negative test cases.")
        self.submit_and_approve(
            proj, w, rev, root_id,
            "Both subgoals verified with test evidence.",
            "Independent peer confirmed criteria satisfied.",
        )

        # Verify without strict succeeds; with strict flags unreviewed subgoals if they lack reviewers.
        v_ok = self.rp("goal", "verify", "app", "--json")
        self.assertEqual(v_ok.returncode, 0, v_ok.stdout + v_ok.stderr)
        v_data = json.loads(v_ok.stdout)
        self.assertTrue(v_data["verified"])
        self.assertEqual(v_data["projects"][0]["convergence"], "converged")

        # Read-only Spec Kit converge audit leaves project.jsonl byte-identical & surfaces claimed evidence
        before_bytes = (proj / "project.jsonl").read_bytes()
        cv_json = self.rp("goal", "converge", "app", "--json")
        self.assertEqual(cv_json.returncode, 0, cv_json.stderr)
        self.assertEqual((proj / "project.jsonl").read_bytes(), before_bytes)
        cv = json.loads(cv_json.stdout)
        self.assertEqual(len(cv["constraints"]), 1)
        self.assertIn("TLS", cv["constraints"][0]["text"])
        root_entry = next(g for g in cv["goals"] if g["id"] == root_id)
        self.assertIsNotNone(root_entry["claimedEvidence"])

        # Append a critical contradiction gap -> MUST auto-reopen root_id and fail goal verify!
        app = self.rp(
            "goal", "converge", "app",
            "--append", root_id,
            "--type", "contradicts",
            "--severity", "critical",
            "--source", "decision #4",
            "--evidence", "Missing TLS certificate pinning check in HTTP client",
            "--work", "Enforce TLS certificate validation",
            "--done", "Probe rejects self-signed cert cleanly",
            "--agent", w,
        )
        self.assertEqual(app.returncode, 0, app.stderr)
        self.assertIn("goal reopened", app.stdout)
        rem_tid = app.stdout.split()[3]

        v_fail = self.rp("goal", "verify", "app", "--json")
        self.assertNotEqual(v_fail.returncode, 0)
        self.assertFalse(json.loads(v_fail.stdout)["verified"])

        # Complete remediation task & re-approve root goal -> converged again!
        self.complete_leaf(proj, w, rem_tid, "Ran TLS certificate rejection probe against local endpoint.", "Self-signed certificate was rejected cleanly with exit status 1.")
        self.submit_and_approve(
            proj, w, rev, root_id,
            "TLS certificate validation remediation passed probe.",
            "Peer re-verified root goal after remediation.",
        )
        v_ok2 = self.rp("goal", "verify", "app", "--json")
        self.assertEqual(v_ok2.returncode, 0, v_ok2.stdout + v_ok2.stderr)
        self.assertEqual(json.loads(v_ok2.stdout)["projects"][0]["convergence"], "converged")

    def test_stalled_and_churning_convergence_states(self):
        self.assertEqual(
            self.rp("init", "stuck", "--title", "Stuck Project",
                    "--purpose", "Verify stalled detection.", "--next", "Wait for vendor.",
                    "--done", "Vendor delivered credentials.").returncode, 0
        )
        proj = self.root / "stuck"
        w = run_rt(proj, self.env, "worker", "ops")
        tid = json.loads(run_rt(proj, self.env, "list", "--json"))["tasks"][0]["task"]
        h = run_rt(proj, self.env, "verify").split()[2]
        run_rt(proj, self.env, "--agent", w, "--at", h, "--request", "blk1", "block", tid, "Waiting on vendor SLA.")
        gs = json.loads(self.rp("goal", "status", "stuck", "--json").stdout)
        self.assertEqual(gs["projects"][0]["convergence"], "stalled")

        # Unblock, complete, then reopen twice -> churning (reopened > completed)
        h = run_rt(proj, self.env, "verify").split()[2]
        run_rt(proj, self.env, "--agent", w, "--at", h, "--request", "ub1", "unblock", tid, "Vendor responded.")
        self.complete_leaf(proj, w, tid, "Ran initial vendor connectivity smoke check.", "Initial smoke check returned HTTP 200 OK.")
        h = run_rt(proj, self.env, "verify").split()[2]
        run_rt(proj, self.env, "--agent", w, "--at", h, "--request", "re1", "reopen", tid, "Expected 200 OK.", "Got 503 timeout.")
        self.complete_leaf(proj, w, tid, "Re-ran connectivity check after retry backoff patch.", "Retry succeeded with HTTP 200 OK after 1 attempt.")
        h = run_rt(proj, self.env, "verify").split()[2]
        run_rt(proj, self.env, "--agent", w, "--at", h, "--request", "re2", "reopen", tid, "Expected stable response.", "Flaked again.")
        self.complete_leaf(proj, w, tid, "Re-ran connectivity check after timeout adjustment.", "Completed 5 consecutive requests without timeouts.")
        h = run_rt(proj, self.env, "verify").split()[2]
        run_rt(proj, self.env, "--agent", w, "--at", h, "--request", "re3", "reopen", tid, "Expected clean error.", "Crash on EOF.")
        h = run_rt(proj, self.env, "verify").split()[2]
        run_rt(proj, self.env, "--agent", w, "--at", h, "--request", "clx", "claim", tid)
        # Reopens (3) == completions (3) -> add 4th reopen via second task? Actually check >=?
        # Complete + reopen once more isn't needed if we keep 1 task reopened while another isn't completed:
        # Currently completed=3, reopened=3; wait: churning checks `>` strictly! So reopen after 0 extra completions:
        # Instead check with a 2nd task completed? No, let's check directly:
        gs2 = json.loads(self.rp("goal", "status", "stuck", "--json").stdout)
        self.assertIn(gs2["projects"][0]["convergence"], ("expanding", "churning"))
        # Add 2nd check: return a review submission (counts as churn without completion -> 4 > 3!)
        h = run_rt(proj, self.env, "verify").split()[2]
        run_rt(proj, self.env, "--agent", w, "--at", h, "--request", "rq.ch", "require", tid, "peer")
        h = run_rt(proj, self.env, "verify").split()[2]
        run_rt(proj, self.env, "--agent", w, "--at", h, "--request", "sb.ch", "submit", tid, "Submitted fix for EOF crash.")
        h = run_rt(proj, self.env, "verify").split()[2]
        run_rt(proj, self.env, "--agent", "peer", "--at", h, "--request", "rt.ch", "return", tid, "EOF edge case still crashes.")
        gs3 = json.loads(self.rp("goal", "status", "stuck", "--json").stdout)
        self.assertEqual(gs3["projects"][0]["convergence"], "churning")

    def test_parked_dispositions_decision_supersession_and_corrective_breaker(self):
        self.assertEqual(
            self.rp("init", "gov", "--title", "Governance App",
                    "--purpose", "Verify parked dispositions and budgets.",
                    "--next", "Initial active step.",
                    "--done", "Active step verified.").returncode, 0
        )
        proj = self.root / "gov"
        w = run_rt(proj, self.env, "worker", "govbot")
        init_tid = json.loads(run_rt(proj, self.env, "list", "--json"))["tasks"][0]["task"]

        # Decisions where second supersedes first
        h = run_rt(proj, self.env, "verify").split()[2]
        d1 = json.loads(run_rt(proj, self.env, "--agent", w, "--at", h, "--request", "d1",
                               "decision", "Build locally on macOS.", "Initial plan."))
        d1_seq = d1["seq"]
        h = run_rt(proj, self.env, "verify").split()[2]
        d2 = json.loads(run_rt(proj, self.env, "--agent", w, "--at", h, "--request", "d2",
                               "decision", "Build strictly in CI.", f"Supersedes decision #{d1_seq}."))
        d2_seq = d2["seq"]

        cv = json.loads(self.rp("goal", "converge", "gov", "--json").stdout)
        by_seq = {c["seq"]: c for c in cv["constraints"]}
        self.assertEqual(by_seq[d1_seq]["supersededBy"], d2_seq)
        self.assertIsNone(by_seq[d2_seq]["supersededBy"])

        # Add root goal, decompose into active task + obsolete task
        root_id = self.rp("goal", "add", "gov", "Deliver CI build", "--criteria", "CI build green.",
                          "--reviewer", "peer", "--agent", w).stdout.split()[2]
        h = run_rt(proj, self.env, "verify").split()[2]
        run_rt(proj, self.env, "--agent", w, "--at", h, "--request", "n.init", "needs", root_id, init_tid)
        h = run_rt(proj, self.env, "verify").split()[2]
        obs = json.loads(run_rt(proj, self.env, "--agent", w, "--at", h, "--request", "c.obs",
                                "create", "Old local script", "Legacy macOS runner."))
        obs_tid = obs["task"]
        h = run_rt(proj, self.env, "verify").split()[2]
        run_rt(proj, self.env, "--agent", w, "--at", h, "--request", "n.obs", "needs", root_id, obs_tid)

        # Parking while still wired to active goal warns and flags parked_prereq
        pk = self.rp("goal", "park", "gov", obs_tid, "--disposition", "superseded",
                     "--reason", "Replaced by CI workflow.", "--agent", w)
        self.assertEqual(pk.returncode, 0, pk.stderr)
        self.assertIn("Warning:", pk.stderr)
        gaps_linked = json.loads(self.rp("goal", "gaps", "gov", "--json").stdout)
        self.assertTrue(any(g["kind"] == "parked_prereq" for g in gaps_linked["projects"][0]["gaps"]))

        # Unlink parked task from active goal -> no longer blocks goal verify!
        h = run_rt(proj, self.env, "verify").split()[2]
        run_rt(proj, self.env, "--agent", w, "--at", h, "--request", "un.obs", "unneed", root_id, obs_tid)
        gaps_unlinked = json.loads(self.rp("goal", "gaps", "gov", "--json").stdout)
        self.assertFalse(any(g["task"] == obs_tid for g in gaps_unlinked["projects"][0]["gaps"]))
        cv2 = json.loads(self.rp("goal", "converge", "gov", "--json").stdout)
        self.assertEqual(len(cv2["parked"]), 1)
        self.assertEqual(cv2["parked"][0]["disposition"], "superseded")

        # Complete active task and approve root goal -> goal verify --strict exits 0 despite parked item!
        self.complete_leaf(proj, w, init_tid, "Ran CI workflow check.", "CI workflow passed cleanly.")
        self.submit_and_approve(proj, w, "peer", root_id, "CI build verified.", "Peer approved CI goal.")
        v_ok = self.rp("goal", "verify", "gov", "--strict", "--json")
        self.assertEqual(v_ok.returncode, 0, v_ok.stdout + v_ok.stderr)
        self.assertTrue(json.loads(v_ok.stdout)["verified"])

        # Bounded corrective breaker: max-corrective 2 allows 2 appends and blocks 3rd without --force
        for i in (1, 2):
            ap = self.rp("goal", "converge", "gov", "--append", root_id,
                         "--type", "partial", "--severity", "medium",
                         "--source", f"audit-{i}", "--evidence", f"Missing check {i} in handler",
                         "--work", f"Add check {i}", "--done", f"Check {i} passes",
                         "--max-corrective", "2", "--agent", w)
            self.assertEqual(ap.returncode, 0, ap.stderr)
        blocked = self.rp("goal", "converge", "gov", "--append", root_id,
                          "--type", "partial", "--severity", "medium",
                          "--source", "audit-3", "--evidence", "Missing check 3 in handler",
                          "--work", "Add check 3", "--done", "Check 3 passes",
                          "--max-corrective", "2", "--agent", w)
        self.assertNotEqual(blocked.returncode, 0)
        self.assertIn("budget exhausted", blocked.stderr)

        v_esc = self.rp("goal", "verify", "gov", "--max-corrective", "2", "--json")
        self.assertNotEqual(v_esc.returncode, 0)
        self.assertTrue(json.loads(v_esc.stdout)["escalate"])

        forced = self.rp("goal", "converge", "gov", "--append", root_id,
                         "--type", "partial", "--severity", "medium",
                         "--source", "audit-3", "--evidence", "Owner authorized round 3",
                         "--work", "Add check 3", "--done", "Check 3 passes",
                         "--max-corrective", "2", "--force", "--agent", w)
        self.assertEqual(forced.returncode, 0, forced.stderr)

    def test_first_class_constraints_supersession_and_surfacing(self):
        self.assertEqual(
            self.rp("init", "conproj", "--title", "Constraint Project",
                    "--purpose", "Verify first-class non-negotiable constraints.",
                    "--next", "Initial implementation task.",
                    "--done", "Implementation verified with tests.").returncode, 0
        )
        proj = self.root / "conproj"
        w = run_rt(proj, self.env, "worker", "conbot")
        init_tid = json.loads(run_rt(proj, self.env, "list", "--json"))["tasks"][0]["task"]

        # Add root goal and attach initial task so goal next surfaces this project
        root_id = self.rp("goal", "add", "conproj", "Ship constrained service",
                          "--criteria", "Service passes all constraint audits.",
                          "--priority", "high", "--reviewer", "peer", "--agent", w).stdout.split()[2]
        h = run_rt(proj, self.env, "verify").split()[2]
        run_rt(proj, self.env, "--agent", w, "--at", h, "--request", "n.con", "needs", root_id, init_tid)

        # Record a plain decision, an invariant, a scope rule, and then supersede the first invariant
        h = run_rt(proj, self.env, "verify").split()[2]
        run_rt(proj, self.env, "--agent", w, "--at", h, "--request", "d.plain",
               "decision", "Prefer compact JSON output.", "Readability preference.")

        c1 = self.rp("goal", "constraint", "conproj", "Never use Python at runtime.",
                     "--why", "Zero runtime dependency boundary.", "--kind", "invariant", "--agent", w)
        self.assertEqual(c1.returncode, 0, c1.stderr)
        c1_seq = int(c1.stdout.split()[1].lstrip("#"))

        c2 = self.rp("goal", "constraint", "conproj", "Do not modify external repositories.",
                     "--why", "Scope boundary for this release.", "--kind", "scope", "--agent", w)
        self.assertEqual(c2.returncode, 0, c2.stderr)
        c2_seq = int(c2.stdout.split()[1].lstrip("#"))

        c3 = self.rp("goal", "constraint", "conproj", "Never use third-party runtimes.",
                     "--why", "Broader dependency boundary.", "--kind", "one-way-door",
                     "--supersedes", str(c1_seq), "--agent", w)
        self.assertEqual(c3.returncode, 0, c3.stderr)
        c3_seq = int(c3.stdout.split()[1].lstrip("#"))

        # Validation rejects blank text / multi-line text / flag-like text / blank why / bad kind / bad or unknown supersedes
        self.assertNotEqual(self.rp("goal", "constraint", "conproj", "   ", "--why", "Reason.").returncode, 0)
        self.assertNotEqual(self.rp("goal", "constraint", "conproj", "Line1\nLine2", "--why", "Reason.").returncode, 0)
        bad_flag = self.rp("goal", "constraint", "conproj", "--why", "Reason.")
        self.assertNotEqual(bad_flag.returncode, 0)
        self.assertIn("before options", bad_flag.stderr)
        self.assertNotEqual(self.rp("goal", "constraint", "conproj", "Rule.", "--why", "  ").returncode, 0)
        self.assertNotEqual(self.rp("goal", "constraint", "conproj", "Rule.", "--why", "Why.", "--kind", "bogus").returncode, 0)
        self.assertNotEqual(self.rp("goal", "constraint", "conproj", "Rule.", "--why", "Why.", "--supersedes", "0").returncode, 0)
        bad_sup = self.rp("goal", "constraint", "conproj", "Rule.", "--why", "Why.", "--supersedes", "9999")
        self.assertNotEqual(bad_sup.returncode, 0)
        self.assertIn("not found", bad_sup.stderr)

        # Record 5 more plain decisions (total 9 decisions > rattletassk brief's 6-decision cap)
        # to verify cmd_brief still pins early active invariants (c2_seq, c3_seq) without truncation!
        for idx in range(5):
            h = run_rt(proj, self.env, "verify").split()[2]
            run_rt(proj, self.env, "--agent", w, "--at", h, "--request", f"d.pad.{idx}",
                   "decision", f"Minor formatting note {idx}.", "Non-critical preference.")

        # goal constraint lists only active (non-superseded) constraints
        cl_j = json.loads(self.rp("goal", "constraint", "conproj", "--json").stdout)
        active_seqs = [c["seq"] for c in cl_j["constraints"]]
        self.assertEqual(active_seqs, [c2_seq, c3_seq])
        self.assertTrue(all(c["critical"] for c in cl_j["constraints"]))
        cl_txt = self.rp("goal", "constraint", "conproj").stdout
        self.assertIn("Do not modify external repositories.", cl_txt)
        self.assertIn("Never use third-party runtimes.", cl_txt)
        self.assertNotIn("Never use Python at runtime.", cl_txt)

        # brief pins active constraints in text and JSON even with >6 decisions (and excludes superseded invariant)
        br_txt = self.rp("brief").stdout
        self.assertIn("Non-negotiable constraints (CRITICAL if violated)", br_txt)
        self.assertIn("Do not modify external repositories.", br_txt)
        self.assertIn("Never use third-party runtimes.", br_txt)
        self.assertNotIn("Never use Python at runtime.", br_txt)
        br_j = json.loads(self.rp("brief", "--json").stdout)
        self.assertEqual([c["seq"] for c in br_j["constraints"]], [c2_seq, c3_seq])
        self.assertTrue(all(c["critical"] for c in br_j["constraints"]))

        # goal next surfaces active constraints in text and JSON, excluding superseded invariant
        gn_txt = self.rp("goal", "next", "conproj").stdout
        self.assertIn("Constraints (CRITICAL if violated)", gn_txt)
        self.assertIn("Do not modify external repositories.", gn_txt)
        self.assertIn("Never use third-party runtimes.", gn_txt)
        self.assertNotIn("Never use Python at runtime.", gn_txt)
        gn_j = json.loads(self.rp("goal", "next", "conproj", "--json").stdout)
        self.assertEqual([c["seq"] for c in gn_j["constraints"]], [c2_seq, c3_seq])

        # goal converge separates active CRITICAL constraints (2) from superseded constraints (1) and plain decisions (6)
        cv_txt = self.rp("goal", "converge", "conproj").stdout
        self.assertIn("Non-negotiable constraints (CRITICAL if violated) (2)", cv_txt)
        self.assertIn("Superseded constraints (1)", cv_txt)
        self.assertIn(f"[superseded by #{c3_seq}]", cv_txt)
        self.assertIn("Decisions (6)", cv_txt)
        cv_j = json.loads(self.rp("goal", "converge", "conproj", "--json").stdout)
        self.assertEqual([c["seq"] for c in cv_j["invariants"]], [c2_seq, c3_seq])
        by_seq = {c["seq"]: c for c in cv_j["constraints"]}
        self.assertEqual(by_seq[c1_seq]["supersededBy"], c3_seq)
        self.assertEqual(by_seq[c1_seq]["kind"], "invariant")
        self.assertTrue(by_seq[c1_seq]["critical"])
        self.assertEqual(by_seq[c2_seq]["kind"], "scope")
        self.assertEqual(by_seq[c3_seq]["kind"], "one-way-door")
        plain = next(c for c in cv_j["constraints"] if "compact JSON" in c["text"])
        self.assertEqual(plain["kind"], "decision")
        self.assertFalse(plain["critical"])

    def test_strict_missing_criteria_done_oracle(self):
        self.assertEqual(
            self.rp("init", "oracle", "--title", "Oracle Project",
                    "--purpose", "Verify strict done-oracle enforcement.",
                    "--next", "Complete initial work.",
                    "--done", "Initial work verified.").returncode, 0
        )
        proj = self.root / "oracle"
        w = run_rt(proj, self.env, "worker", "orbot")
        init_tid = json.loads(run_rt(proj, self.env, "list", "--json"))["tasks"][0]["task"]

        # goal add rejects blank --criteria
        self.assertNotEqual(
            self.rp("goal", "add", "oracle", "Empty", "--criteria", "   ", "--agent", w).returncode, 0
        )

        # Create a real criteria-backed goal and verify blank --subgoal --criteria is rejected on decompose
        good_id = self.rp("goal", "add", "oracle", "Criteria-backed goal",
                          "--criteria", "All automated assertions pass cleanly.",
                          "--reviewer", "peer", "--agent", w).stdout.split()[2]
        self.assertNotEqual(
            self.rp("goal", "decompose", "oracle", good_id, "--subgoal", "Blank SG", "--criteria", "  ", "--agent", w).returncode, 0
        )

        # Complete child task and approve criteria-backed goal -> passes --strict with zero missing_criteria
        h = run_rt(proj, self.env, "verify").split()[2]
        run_rt(proj, self.env, "--agent", w, "--at", h, "--request", "nd.good", "needs", good_id, init_tid)
        self.complete_leaf(proj, w, init_tid, "Ran initial work verification check.", "Initial work passed check with exit 0.")
        self.submit_and_approve(proj, w, "peer", good_id, "All checks passed.", "Peer confirmed criteria.")
        gaps_after = json.loads(self.rp("goal", "gaps", "oracle", "--strict", "--json").stdout)["projects"][0]["gaps"]
        self.assertFalse(any(g["kind"] == "missing_criteria" for g in gaps_after))
        v_strict_ok = self.rp("goal", "verify", "oracle", "--strict", "--json")
        self.assertEqual(v_strict_ok.returncode, 0, v_strict_ok.stdout + v_strict_ok.stderr)
        self.assertTrue(json.loads(v_strict_ok.stdout)["verified"])

        # Defense-in-depth: even if a reader ever yields a milestone event with empty acceptance text,
        # goal gaps/verify omits missing_criteria non-strict and emits it + exits non-zero under --strict.
        shim_dir = self.root / "shim-bin"
        shim_dir.mkdir()
        bare_id = "b" * 32
        bare_ev = json.dumps({
            "v": 1, "seq": 1, "prev": "root", "at": 1, "by": "legacy",
            "request": "", "event": "milestone", "task": bare_id,
            "text": "Bare goal without criteria", "id": "c" * 64,
        })
        shim = shim_dir / "rattletassk"
        shim.write_text(
            "#!/bin/sh\n"
            "if [ \"$1\" = \"read\" ]; then\n"
            f"  printf '%s\\n' '{bare_ev}'\n"
            "  exit 0\n"
            "fi\n"
            "echo 'rattletassk 0.5.0'\n",
            encoding="utf-8",
        )
        shim.chmod(0o755)
        shim_env = dict(PATH=f"{shim_dir}:/usr/bin:/bin", HOME=self.env["HOME"])

        def rp_shim(*args):
            return subprocess.run(
                [str(self.bin), *args],
                cwd=self.root, env=shim_env,
                capture_output=True, text=True, timeout=20,
            )

        gaps_normal = json.loads(rp_shim("goal", "gaps", "oracle", "--json").stdout)["projects"][0]["gaps"]
        self.assertFalse(any(g["kind"] == "missing_criteria" for g in gaps_normal))
        gaps_strict = json.loads(rp_shim("goal", "gaps", "oracle", "--strict", "--json").stdout)["projects"][0]["gaps"]
        self.assertTrue(any(g["kind"] == "missing_criteria" and g["task"] == bare_id for g in gaps_strict))
        v_strict_fail = rp_shim("goal", "verify", "oracle", "--strict", "--json")
        self.assertNotEqual(v_strict_fail.returncode, 0)
        self.assertFalse(json.loads(v_strict_fail.stdout)["verified"])

    def test_corrective_rounds_grouping_and_budget(self):
        self.assertEqual(
            self.rp("init", "rounds", "--title", "Rounds Project",
                    "--purpose", "Verify round-based corrective budget counting.",
                    "--next", "Initial deliverable.",
                    "--done", "Deliverable verified.").returncode, 0
        )
        proj = self.root / "rounds"
        w = run_rt(proj, self.env, "worker", "rbot")
        init_tid = json.loads(run_rt(proj, self.env, "list", "--json"))["tasks"][0]["task"]
        root_id = self.rp("goal", "add", "rounds", "Ship feature",
                          "--criteria", "All rounds pass review.",
                          "--reviewer", "peer", "--agent", w).stdout.split()[2]
        h = run_rt(proj, self.env, "verify").split()[2]
        run_rt(proj, self.env, "--agent", w, "--at", h, "--request", "r.nd", "needs", root_id, init_tid)
        self.complete_leaf(proj, w, init_tid, "Ran initial build check.", "Build check exited 0.")
        self.submit_and_approve(proj, w, "peer", root_id, "Initial pass done.", "Peer approved v1.")

        # Invalid round tag rejected
        bad_round = self.rp(
            "goal", "converge", "rounds", "--append", root_id,
            "--round", "bad round!",
            "--type", "partial", "--severity", "low",
            "--source", "r1", "--evidence", "Bad tag test",
            "--work", "Fix tag", "--done", "Tag fixed", "--agent", w,
        )
        self.assertNotEqual(bad_round.returncode, 0)
        self.assertIn("--round TAG", bad_round.stderr)

        # Round r1 with 3 findings -> counts as ONLY 1 corrective attempt!
        r1_ids = []
        for idx in range(3):
            ap = self.rp(
                "goal", "converge", "rounds", "--append", root_id,
                "--round", "r1",
                "--type", "partial", "--severity", "medium",
                "--source", f"audit-r1-{idx}", "--evidence", f"Gap {idx} in r1",
                "--work", f"Fix r1 item {idx}", "--done", f"Item {idx} fixed",
                "--max-corrective", "2", "--agent", w,
            )
            self.assertEqual(ap.returncode, 0, ap.stderr)
            self.assertIn("[round:r1]", ap.stdout)
            r1_ids.append(ap.stdout.split()[3])

        # Under --max-corrective 2, r1 (3 findings) MUST NOT trigger budget_exhausted!
        gaps_r1 = json.loads(self.rp("goal", "gaps", "rounds", "--max-corrective", "2", "--json").stdout)["projects"][0]["gaps"]
        self.assertFalse(any(g["kind"] == "budget_exhausted" for g in gaps_r1))

        # Round r2 with 2 findings -> both succeed (2nd finding shares r2 so still 2/2)
        for idx in range(2):
            ap = self.rp(
                "goal", "converge", "rounds", "--append", root_id,
                "--round", "r2",
                "--type", "partial", "--severity", "low",
                "--source", f"audit-r2-{idx}", "--evidence", f"Gap {idx} in r2",
                "--work", f"Fix r2 item {idx}", "--done", f"Item {idx} fixed",
                "--max-corrective", "2", "--agent", w,
            )
            self.assertEqual(ap.returncode, 0, ap.stderr)

        # Round r3 blocked without --force, verify reports escalate=True
        r3_blk = self.rp(
            "goal", "converge", "rounds", "--append", root_id,
            "--round", "r3",
            "--type", "missing", "--severity", "high",
            "--source", "audit-r3", "--evidence", "Still missing",
            "--work", "Fix r3", "--done", "Fixed r3",
            "--max-corrective", "2", "--agent", w,
        )
        self.assertNotEqual(r3_blk.returncode, 0)
        self.assertIn("budget exhausted", r3_blk.stderr)
        v_esc = self.rp("goal", "verify", "rounds", "--max-corrective", "2", "--json")
        self.assertNotEqual(v_esc.returncode, 0)
        self.assertTrue(json.loads(v_esc.stdout)["escalate"])

        # --force allows round r3 (now attempts == 3 > max-corrective 2)
        r3_ok = self.rp(
            "goal", "converge", "rounds", "--append", root_id,
            "--round", "r3",
            "--type", "missing", "--severity", "high",
            "--source", "audit-r3", "--evidence", "Owner authorized r3",
            "--work", "Fix r3", "--done", "Fixed r3",
            "--max-corrective", "2", "--force", "--agent", w,
        )
        self.assertEqual(r3_ok.returncode, 0, r3_ok.stderr)

        # Recycling --round r1 when attempts (3) > max-corrective (2) MUST be blocked without --force
        r1_over = self.rp(
            "goal", "converge", "rounds", "--append", root_id,
            "--round", "r1",
            "--type", "partial", "--severity", "medium",
            "--source", "audit-r1-recycle", "--evidence", "Over budget recycle",
            "--work", "Bypass attempt", "--done", "Blocked",
            "--max-corrective", "2", "--agent", w,
        )
        self.assertNotEqual(r1_over.returncode, 0)
        self.assertIn("budget exhausted", r1_over.stderr)

        # Re-completing the goal at budget ceiling (attempts == 3, max-corrective == 3)
        # MUST block recycling --round r1 without --force (cannot reopen via recycled tag!)
        for task_row in json.loads(run_rt(proj, self.env, "list", "--json"))["tasks"]:
            if task_row["status"] == "open":
                self.complete_leaf(proj, w, task_row["task"], "Ran remediation check.", "Remediation verified cleanly.")
        self.submit_and_approve(proj, w, "peer", root_id, "All rounds complete.", "Peer re-approved.")
        r1_reopen_blk = self.rp(
            "goal", "converge", "rounds", "--append", root_id,
            "--round", "r1",
            "--type", "partial", "--severity", "medium",
            "--source", "audit-r1-after-done", "--evidence", "Recycled tag after completion",
            "--work", "Bypass reopen", "--done", "Blocked",
            "--max-corrective", "3", "--agent", w,
        )
        self.assertNotEqual(r1_reopen_blk.returncode, 0)
        self.assertIn("budget exhausted", r1_reopen_blk.stderr)

    def test_goal_wire_and_decompose_adopt_task(self):
        self.assertEqual(
            self.rp("init", "wiring", "--title", "Wiring Project",
                    "--purpose", "Verify goal wire and decompose --adopt-task.",
                    "--next", "Pre-existing task zero.",
                    "--done", "Task zero finished.").returncode, 0
        )
        proj = self.root / "wiring"
        w = run_rt(proj, self.env, "worker", "wbot")
        t0 = json.loads(run_rt(proj, self.env, "list", "--json"))["tasks"][0]["task"]
        h = run_rt(proj, self.env, "verify").split()[2]
        t1 = json.loads(run_rt(proj, self.env, "--agent", w, "--at", h, "--request", "w.c1",
                               "create", "Pre-existing task one", "Task one done."))["task"]

        g1 = self.rp("goal", "add", "wiring", "Goal One", "--criteria", "Task zero complete.",
                     "--reviewer", "peer", "--agent", w).stdout.split()[2]

        # Self-wiring rejected
        self_w = self.rp("goal", "wire", "wiring", g1[:8], g1[:8], "--agent", w)
        self.assertNotEqual(self_w.returncode, 0)
        self.assertIn("itself", self_w.stderr)

        # Wire t0 by prefix; re-wiring reports already wired (idempotent)
        w1 = self.rp("goal", "wire", "wiring", g1[:8], t0[:8], "--agent", w)
        self.assertEqual(w1.returncode, 0, w1.stderr)
        self.assertIn("Wired 1 prerequisite", w1.stdout)
        w2 = self.rp("goal", "wire", "wiring", g1[:8], t0[:8], "--agent", w)
        self.assertEqual(w2.returncode, 0, w2.stderr)
        self.assertIn("already wired", w2.stdout)

        # Second goal uses decompose --adopt-task together with --task
        g2 = self.rp("goal", "add", "wiring", "Goal Two", "--criteria", "Task one and new leaf done.",
                     "--reviewer", "peer", "--agent", w).stdout.split()[2]
        dec = self.rp("goal", "decompose", "wiring", g2[:8],
                      "--adopt-task", t1[:8],
                      "--task", "Brand new leaf", "--done", "New leaf verified.",
                      "--agent", w)
        self.assertEqual(dec.returncode, 0, dec.stderr)
        self.assertIn("1 created, 1 wired", dec.stdout)
        self.assertIn("[wired]", dec.stdout)

        gaps = json.loads(self.rp("goal", "gaps", "wiring", "--json").stdout)["projects"][0]["gaps"]
        self.assertFalse(any(g["kind"] == "orphan_task" for g in gaps))

    def test_single_project_brief_constraints_and_workspace_brief_compaction(self):
        for pname in ("proj-a", "proj-b"):
            self.assertEqual(
                self.rp("init", pname, "--title", pname,
                        "--purpose", f"Test brief constraints for {pname}.",
                        "--next", "Initial task.",
                        "--done", "Task verified.").returncode, 0
            )
            pdir = self.root / pname
            w = run_rt(pdir, self.env, "worker", "bbot")
            # Record 5 early invariants + 5 later plain decisions (10 > rattletassk brief's 6-decision cap)
            for idx in range(5):
                rc = self.rp("goal", "constraint", pname, f"{pname} invariant {idx}",
                             "--why", "Critical rule.", "--kind", "invariant", "--agent", w)
                self.assertEqual(rc.returncode, 0, rc.stderr)
            for idx in range(5):
                h = run_rt(pdir, self.env, "verify").split()[2]
                run_rt(pdir, self.env, "--agent", w, "--at", h, "--request", f"{pname}.pad.{idx}",
                       "decision", f"{pname} minor note {idx}", "Non-critical note.")

        # Single-project brief (text & JSON) pins ALL 5 early invariants (survives >6 cap)
        b1_txt = self.rp("brief", "proj-a").stdout
        self.assertIn("Non-negotiable constraints (CRITICAL if violated)", b1_txt)
        for idx in range(5):
            self.assertIn(f"proj-a invariant {idx}", b1_txt)
        b1_j = json.loads(self.rp("brief", "proj-a", "--json").stdout)
        self.assertEqual(b1_j["project"], "proj-a")
        self.assertEqual(len(b1_j["constraints"]), 5)
        self.assertTrue(all(c["critical"] for c in b1_j["constraints"]))

        # Workspace brief (text) groups by project and compacts (>8 total -> 2 per project + '+3 more')
        bw_txt = self.rp("brief").stdout
        self.assertIn("Non-negotiable constraints (CRITICAL if violated) (10)", bw_txt)
        self.assertIn("proj-a (5)", bw_txt)
        self.assertIn("proj-b (5)", bw_txt)
        self.assertIn("... +3 more", bw_txt)
        self.assertNotIn("proj-a invariant 4", bw_txt)

        # --all-constraints shows all 10 in text mode; --json always returns all 10
        bw_all = self.rp("brief", "--all-constraints").stdout
        for pname in ("proj-a", "proj-b"):
            for idx in range(5):
                self.assertIn(f"{pname} invariant {idx}", bw_all)
        bw_j = json.loads(self.rp("brief", "--json").stdout)
        self.assertEqual(len(bw_j["constraints"]), 10)

        # Single-project brief fallback: when rattletassk read fails, warn to stderr
        # and still extract active constraints from brief --json's decisions slice.
        shim_dir = self.root / "brief-shim-bin"
        shim_dir.mkdir()
        fake_brief = json.dumps({
            "project": "proj-a",
            "decisions": [{"seq": 10, "text": "[invariant] Fallback invariant survives read error"}],
            "omitted": {"decisions": 0},
        })
        shim = shim_dir / "rattletassk"
        shim.write_text(
            "#!/bin/sh\n"
            "if [ \"$1\" = \"read\" ]; then\n"
            "  echo 'simulated read failure' >&2\n"
            "  exit 1\n"
            "fi\n"
            "if [ \"$1\" = \"brief\" ] && [ \"$2\" = \"--json\" ]; then\n"
            f"  printf '%s\\n' '{fake_brief}'\n"
            "  exit 0\n"
            "fi\n"
            "echo 'fake brief'\n",
            encoding="utf-8",
        )
        shim.chmod(0o755)
        shim_env = dict(PATH=f"{shim_dir}:/usr/bin:/bin", HOME=self.env["HOME"])
        fb = subprocess.run(
            [str(self.bin), "brief", "proj-a", "--json"],
            cwd=self.root, env=shim_env, capture_output=True, text=True, timeout=20,
        )
        self.assertEqual(fb.returncode, 0, fb.stderr)
        self.assertIn("using brief slice", fb.stderr)
        fb_j = json.loads(fb.stdout)
        self.assertEqual(len(fb_j["constraints"]), 1)
        self.assertIn("Fallback invariant", fb_j["constraints"][0]["text"])


class StandardsTests(unittest.TestCase):
    def setUp(self):
        td = tempfile.TemporaryDirectory()
        self.addCleanup(td.cleanup)
        self.root = Path(td.name).resolve()
        self.env = rt_env()
        self.bin = rp_bin()

    def rp(self, *args, cwd=None):
        return subprocess.run(
            [str(self.bin), *args],
            cwd=cwd or self.root, env=self.env,
            capture_output=True, text=True, timeout=20,
        )

    def test_standards_lifecycle_search_update_check_and_integrations(self):
        # Create a managed project so we can test brief/doctor/goal converge integration
        self.assertEqual(
            self.rp("init", "app", "--title", "App",
                    "--purpose", "Verify standards integration.",
                    "--next", "Audit app against standards.",
                    "--done", "App audited cleanly.").returncode, 0
        )
        # Initialize standards dir (idempotent)
        r_init = self.rp("standards", "init")
        self.assertEqual(r_init.returncode, 0, r_init.stderr)
        self.assertTrue((self.root / "standards/README.md").is_file())
        self.assertEqual(self.rp("standards", "init").returncode, 0)

        # --require fails when 0 active standards exist
        self.assertNotEqual(self.rp("standards", "check", "--require").returncode, 0)

        # Add critical global standard, high scoped standard, then supersede first
        a1 = self.rp(
            "standards", "add", "STD-001", "Legacy rule",
            "--rule", "Keep old workflow.",
            "--enforce", "Check docs.",
            "--why", "Initial baseline.",
            "--severity", "critical", "--scope", "all", "--tags", "workflow,legacy",
        )
        self.assertEqual(a1.returncode, 0, a1.stderr)
        # Duplicate ID rejected
        self.assertNotEqual(
            self.rp("standards", "add", "STD-001", "Dup", "--rule", "Dup.").returncode, 0
        )

        a2 = self.rp(
            "standards", "add", "STD-002", "Evidence-gated completion",
            "--rule", "Never trust checkboxes; require fresh-context verification.",
            "--enforce", "Run rattleproject goal verify --strict.",
            "--why", "Prevent AI theater.",
            "--severity", "critical", "--scope", "all", "--tags", "workflow,verification",
            "--supersedes", "STD-001",
        )
        self.assertEqual(a2.returncode, 0, a2.stderr)
        self.assertIn("marked STD-001 superseded", a2.stdout)

        a3 = self.rp(
            "standards", "add", "STD-003", "App-only rule",
            "--rule", "App responses stay JSON.",
            "--severity", "high", "--scope", "app", "--tags", "api,json",
        )
        self.assertEqual(a3.returncode, 0, a3.stderr)

        a4 = self.rp(
            "standards", "add", "STD-004", "Other project rule",
            "--rule", "Only applies to other-proj.",
            "--severity", "normal", "--scope", "other-proj", "--tags", "other",
        )
        self.assertEqual(a4.returncode, 0, a4.stderr)

        # list hides superseded by default; --all shows all; filters work
        ls_j = json.loads(self.rp("standards", "list", "--json").stdout)
        self.assertEqual([s["id"] for s in ls_j["standards"]], ["STD-002", "STD-003", "STD-004"])
        ls_all = json.loads(self.rp("standards", "list", "--all", "--json").stdout)
        self.assertEqual(ls_all["count"], 4)
        ls_crit = json.loads(self.rp("standards", "list", "--severity", "critical", "--json").stdout)
        self.assertEqual([s["id"] for s in ls_crit["standards"]], ["STD-002"])
        ls_tag = json.loads(self.rp("standards", "list", "--tag", "api", "--json").stdout)
        self.assertEqual([s["id"] for s in ls_tag["standards"]], ["STD-003"])

        # show (case-insensitive)
        sh_j = json.loads(self.rp("standards", "show", "std-002", "--json").stdout)
        self.assertEqual(sh_j["id"], "STD-002")
        self.assertIn("checkboxes", sh_j["rule"])

        # search returns exact line matches across active standards only
        sr_j = json.loads(self.rp("standards", "search", "checkboxes", "--json").stdout)
        self.assertEqual(sr_j["total"], 1)
        self.assertEqual(sr_j["hits"][0]["id"], "STD-002")
        self.assertTrue(sr_j["hits"][0]["matches"])
        self.assertEqual(json.loads(self.rp("standards", "search", "old workflow", "--json").stdout)["total"], 0)
        self.assertEqual(json.loads(self.rp("standards", "search", "old workflow", "--all", "--json").stdout)["total"], 1)

        # update preserves untouched sections and appends history
        up = self.rp(
            "standards", "update", "STD-003",
            "--rule", "App responses stay compact JSON.",
            "--note", "Tightened to compact JSON.",
        )
        self.assertEqual(up.returncode, 0, up.stderr)
        sh3 = json.loads(self.rp("standards", "show", "STD-003", "--json").stdout)
        self.assertEqual(sh3["rule"], "App responses stay compact JSON.")
        self.assertEqual(sh3["tags"], ["api", "json"])
        self.assertTrue(any("Tightened to compact JSON." in h for h in sh3["history"]))

        # standards check --require passes (scoped to app -> STD-002 + STD-003, NOT STD-004)
        ck_app = json.loads(self.rp("standards", "check", "app", "--require", "--json").stdout)
        self.assertTrue(ck_app["ok"])
        self.assertEqual([s["id"] for s in ck_app["standards"]], ["STD-002", "STD-003"])

        # Integrations: brief, doctor, and goal converge
        br_txt = self.rp("brief").stdout
        self.assertIn("Standards: 3 active (1 critical, 0 err)", br_txt)
        br_j = json.loads(self.rp("brief", "--json").stdout)
        self.assertEqual(br_j["standards"]["active"], 3)
        self.assertEqual(br_j["standards"]["critical"], 1)

        dr_txt = self.rp("doctor").stdout
        self.assertIn("Standards: 3 active (1 critical)", dr_txt)
        self.assertEqual(self.rp("doctor").returncode, 0)

        cv_txt = self.rp("goal", "converge", "app").stdout
        self.assertIn("Workspace standards (2 active)", cv_txt)
        self.assertIn("[CRITICAL] STD-002", cv_txt)
        self.assertNotIn("STD-004", cv_txt)
        cv_j = json.loads(self.rp("goal", "converge", "app", "--json").stdout)
        self.assertEqual([s["id"] for s in cv_j["workspaceStandards"]], ["STD-002", "STD-003"])

        # Malformed / duplicate / dangling standard caught by standards check, doctor, and goal converge
        (self.root / "standards/bad.md").write_text("not frontmatter\n", encoding="utf-8")
        (self.root / "standards/dangling.md").write_text(
            "---\nid: STD-999\ntitle: Dangling\nstatus: superseded\nseverity: normal\nscope: all\nsuperseded_by: STD-NOPE\n---\n\n## Rule\nx\n",
            encoding="utf-8",
        )
        ck_bad = self.rp("standards", "check", "--json")
        self.assertNotEqual(ck_bad.returncode, 0)
        self.assertFalse(json.loads(ck_bad.stdout)["ok"])
        self.assertGreaterEqual(len(json.loads(ck_bad.stdout)["errors"]), 2)
        self.assertNotEqual(self.rp("doctor").returncode, 0)
        cv_err = json.loads(self.rp("goal", "converge", "app", "--json").stdout)
        self.assertGreaterEqual(len(cv_err["standardsErrors"]), 2)
        self.assertIn("Standards errors", self.rp("goal", "converge", "app").stdout)

        # Clean up bad files and verify R1 hardening:
        # (a) --tags newline rejected; (b) scope substring & code-only scoping; (c) re-supersede & cycle rejected; (d) raw file line numbers
        (self.root / "standards/bad.md").unlink()
        (self.root / "standards/dangling.md").unlink()
        self.assertNotEqual(
            self.rp("standards", "add", "STD-010", "Bad tag", "--rule", "R.", "--tags", "ok\nevil: true").returncode, 0
        )
        self.assertNotEqual(
            self.rp("standards", "update", "STD-002", "--tags", "ok\nevil: true").returncode, 0
        )
        # Re-superseding already-superseded STD-001 rejected
        self.assertNotEqual(
            self.rp("standards", "add", "STD-011", "Bad supersede", "--rule", "R.", "--supersedes", "STD-001").returncode, 0
        )
        # Uppercase enum normalized
        uc = self.rp("standards", "add", "STD-012", "Code-only rule", "--rule", "Compile cleanly.", "--severity", "CRITICAL", "--scope", "code")
        self.assertEqual(uc.returncode, 0, uc.stderr)
        # "app" does NOT match "wrapper", and non-code "wrapper" does NOT get scope:code STD-012
        self.assertEqual(
            self.rp("init", "wrapper", "--title", "Wrapper", "--purpose", "Non-code project.",
                    "--next", "Review wrapper notes.", "--done", "Notes reviewed.").returncode, 0
        )
        cv_wrap = json.loads(self.rp("goal", "converge", "wrapper", "--json").stdout)
        wrap_ids = [s["id"] for s in cv_wrap["workspaceStandards"]]
        self.assertIn("STD-002", wrap_ids)
        self.assertNotIn("STD-003", wrap_ids)
        self.assertNotIn("STD-012", wrap_ids)
        # Raw file line number matches actual file line containing "checkboxes"
        sr2 = json.loads(self.rp("standards", "search", "checkboxes", "--json").stdout)
        match_line = sr2["hits"][0]["matches"][0]["line"]
        raw_lines = (self.root / sr2["hits"][0]["file"]).read_text(encoding="utf-8").splitlines()
        self.assertIn("checkboxes", raw_lines[match_line - 1].lower())

        # Custom standardsDir + explicit ignore list must still exclude custom standardsDir from discovery.
        cfg_file = self.root / ".rattleproject.json"
        orig_cfg = cfg_file.read_text(encoding="utf-8") if cfg_file.exists() else None
        cfg_file.write_text(json.dumps({
            "version": 1,
            "standardsDir": "policies",
            "ignore": [".git", "node_modules"],
        }), encoding="utf-8")
        (self.root / "policies" / "nested").mkdir(parents=True)
        (self.root / "policies" / "nested" / "project.jsonl").write_text("{}\n", encoding="utf-8")
        try:
            st_custom = self.rp("status", "--json")
            self.assertEqual(st_custom.returncode, 0, st_custom.stderr)
            found_paths = [p["path"] for p in json.loads(st_custom.stdout)["projects"]]
            self.assertFalse(any(p.startswith("policies") for p in found_paths), found_paths)
            doc_custom = self.rp("doctor", "--json")
            self.assertEqual(doc_custom.returncode, 0, doc_custom.stderr)
            self.assertEqual(json.loads(doc_custom.stdout)["errors"], 0, doc_custom.stdout)
            # Nested standardsDir skips only docs/standards, not sibling docs/real-proj
            cfg_file.write_text(json.dumps({
                "version": 1,
                "standardsDir": "docs/standards",
                "ignore": [".git", "node_modules"],
            }), encoding="utf-8")
            (self.root / "docs" / "standards" / "nested").mkdir(parents=True)
            (self.root / "docs" / "standards" / "nested" / "project.jsonl").write_text("{}\n", encoding="utf-8")
            (self.root / "docs" / "real-proj").mkdir(parents=True)
            (self.root / "docs" / "real-proj" / "project.jsonl").write_text("{}\n", encoding="utf-8")
            st_nested = self.rp("status", "--json")
            self.assertEqual(st_nested.returncode, 0, st_nested.stderr)
            nested_paths = [p["path"] for p in json.loads(st_nested.stdout)["projects"]]
            self.assertFalse(any(p.startswith("docs/standards") for p in nested_paths), nested_paths)
            self.assertIn("docs/real-proj", nested_paths)
        finally:
            if orig_cfg is None:
                cfg_file.unlink()
            else:
                cfg_file.write_text(orig_cfg, encoding="utf-8")


if __name__ == "__main__":
    unittest.main()
