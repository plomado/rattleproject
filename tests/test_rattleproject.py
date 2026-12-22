"""Isolated regression and integration tests for rattleproject.

Run with: python3 -I -B tests/test_rattleproject.py -v
"""
import importlib.machinery
import importlib.util
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

REPO = Path(__file__).resolve().parents[1]
BIN = REPO / "rattleproject"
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


def load_mod():
    loader = importlib.machinery.SourceFileLoader("rattleproject", str(BIN))
    spec = importlib.util.spec_from_loader(loader.name, loader)
    mod = importlib.util.module_from_spec(spec)
    loader.exec_module(mod)
    return mod


def rt_env():
    rt_bin = shutil.which("rattletassk") or str(Path.home() / ".local/bin/rattletassk")
    if not Path(rt_bin).exists():
        raise unittest.SkipTest("rattletassk CLI not found")
    return dict(PATH=f"{Path(rt_bin).parent}:/opt/homebrew/bin:/usr/bin:/bin", HOME=str(Path.home()))


class ZeroConfigTests(unittest.TestCase):
    def setUp(self):
        td = tempfile.TemporaryDirectory()
        self.addCleanup(td.cleanup)
        self.root = Path(td.name).resolve()
        self.env = rt_env()
        self.rt_bin = Path(self.env["PATH"].split(":")[0]) / "rattletassk"

    def rp(self, *args, input_text=None, cwd=None):
        return subprocess.run(
            [sys.executable, "-B", str(BIN), *args],
            cwd=cwd or self.root, env=self.env, input=input_text,
            capture_output=True, text=True, timeout=20,
        )

    def test_help_and_bad_paths(self):
        hp = self.rp("--help")
        self.assertEqual(hp.returncode, 0)
        self.assertIn("rattleproject", hp.stdout)
        for bad in ("../escape", "/abs/path", "a/../../b", ""):
            res = self.rp("init", bad, "--title", "Bad", "--purpose", "Test",
                          "--next", "Check bad path.", "--done", "Rejected cleanly.")
            self.assertNotEqual(res.returncode, 0, bad)
            self.assertIn("Error:", res.stderr)

    def test_init_rollback_verify_status_next_and_run(self):
        # Rollback on terse --done
        bad = self.rp("init", "alpha", "--title", "Alpha", "--purpose", "Test rollback.",
                      "--next", "Try terse done.", "--done", "Done.")
        self.assertNotEqual(bad.returncode, 0)
        self.assertIn("needs_detail", bad.stderr)
        self.assertFalse((self.root / "alpha").exists())

        # Valid init
        ok = self.rp("init", "apps/alpha", "--title", "Alpha", "--purpose", "Track Alpha work.",
                     "--next", "Verify Alpha builds.", "--done", "Alpha verifies with OK 3.")
        self.assertEqual(ok.returncode, 0, ok.stderr)
        alpha = self.root / "apps/alpha"
        self.assertEqual(sorted(p.name for p in alpha.iterdir()), ["README.md", "project.jsonl"])

        # Verify single & --all
        self.assertEqual(self.rp("verify", "apps/alpha").returncode, 0)
        self.assertEqual(self.rp("--verify", "--all").returncode, 0)

        # Status & Next (text + JSON)
        st = self.rp("status", "--json")
        self.assertEqual(st.returncode, 0, st.stderr)
        sdata = json.loads(st.stdout)
        self.assertEqual(len(sdata["projects"]), 1)
        self.assertTrue(sdata["projects"][0]["verified"])
        self.assertFalse(sdata["projects"][0]["linked"])

        nt = self.rp("next", "--json")
        self.assertEqual(nt.returncode, 0, nt.stderr)
        self.assertEqual(json.loads(nt.stdout)["total"], 1)

        # run exec passthrough
        rn = self.rp("run", "alpha", "--", "verify")
        self.assertEqual(rn.returncode, 0, rn.stderr)
        self.assertTrue(rn.stdout.startswith("OK 3 "), rn.stdout)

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

    def test_link_external_project_read_only_and_corrupt_catch(self):
        with tempfile.TemporaryDirectory() as ext_td:
            ext = Path(ext_td).resolve() / "ext-repo"
            ext.mkdir()
            subprocess.run([str(self.rt_bin), "init", "External"], cwd=ext, env=self.env,
                           capture_output=True, text=True, check=True)
            subprocess.run([str(self.rt_bin), "create", "Ship external feature"], cwd=ext, env=self.env,
                           capture_output=True, text=True, check=True)
            orig_bytes = (ext / "project.jsonl").read_bytes()

            ptr = self.root / "ext-pointer"
            ptr.mkdir()
            (ptr / "README.md").write_text("# External Pointer\n", encoding="utf-8")

            pv = self.rp("link", "ext-pointer", str(ext), "--preview")
            self.assertEqual(pv.returncode, 0, pv.stderr)
            self.assertFalse((ptr / ".rattleproject-link.json").exists())

            lk = self.rp("link", "ext-pointer", str(ext))
            self.assertEqual(lk.returncode, 0, lk.stderr)
            self.assertTrue((ptr / ".rattleproject-link.json").is_file())
            self.assertFalse((ptr / "project.jsonl").exists())

            # verify, status, next, run all operate through the link without modifying target
            self.assertEqual(self.rp("verify", "ext-pointer").returncode, 0)
            self.assertEqual(self.rp("verify", "--all").returncode, 0)
            st = json.loads(self.rp("status", "--json").stdout)
            row = next(r for r in st["projects"] if r["path"] == "ext-pointer")
            self.assertTrue(row["linked"] and row["verified"] and row["events"] == 2)
            nt = json.loads(self.rp("next", "--json").stdout)
            self.assertEqual(nt["total"], 1)
            rn = self.rp("run", "ext-pointer", "--", "verify")
            self.assertEqual(rn.returncode, 0, rn.stderr)
            self.assertTrue(rn.stdout.startswith("OK 2 "))
            self.assertEqual((ext / "project.jsonl").read_bytes(), orig_bytes)

            # Ambiguous directory containing both project.jsonl and link fails
            (ptr / "project.jsonl").write_text("bad\n", encoding="utf-8")
            self.assertNotEqual(self.rp("verify", "ext-pointer").returncode, 0)
            (ptr / "project.jsonl").unlink()

            # Corrupt target caught by verify --all
            (ext / "project.jsonl").write_text("corrupt\n", encoding="utf-8")
            self.assertNotEqual(self.rp("verify", "--all").returncode, 0)


class GroupedConfigTests(unittest.TestCase):
    def setUp(self):
        td = tempfile.TemporaryDirectory()
        self.addCleanup(td.cleanup)
        self.root = Path(td.name).resolve()
        self.env = rt_env()
        for g in GROUPS:
            (self.root / g).mkdir()
        (self.root / ".rattleproject.json").write_text(json.dumps({
            "version": 1,
            "groups": list(GROUPS),
            "datedFolders": True,
            "readmeTemplate": "README-template.md",
        }), encoding="utf-8")
        (self.root / "README-template.md").write_text(GROUPED_TEMPLATE, encoding="utf-8")

    def rp(self, *args, input_text=None):
        return subprocess.run(
            [sys.executable, "-B", str(BIN), *args],
            cwd=self.root, env=self.env, input=input_text,
            capture_output=True, text=True, timeout=20,
        )

    def test_grouped_init_wizard_and_status(self):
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
        self.assertEqual(
            self.rp("verify", "work-beta/2026-12-22-wiz-proj").returncode, 0
        )

        # README-only dated folder shows up in grouped status
        plain = self.root / "work-gamma/2026-12-22-plain"
        plain.mkdir()
        (plain / "README.md").write_text("# Plain\n", encoding="utf-8")
        st = self.rp("status")
        self.assertEqual(st.returncode, 0, st.stderr)
        self.assertIn("2 projects (1 managed)", st.stdout)

    def test_cross_group_flock_race(self):
        worker = """
import importlib.machinery, importlib.util, os, sys
loader = importlib.machinery.SourceFileLoader('rp', sys.argv[1])
spec = importlib.util.spec_from_loader(loader.name, loader)
mod = importlib.util.module_from_spec(spec)
loader.exec_module(mod)
mod.check_cli = lambda: 'rattletassk 0.5.0'
mod.init_log = lambda values: 'a' * 32
orig_mkdir = os.mkdir
def pause(leaf, *args, **kwargs):
    print('ready', flush=True)
    assert sys.stdin.readline().strip() == 'go'
    return orig_mkdir(leaf, *args, **kwargs)
if sys.argv[3] == 'pause':
    os.mkdir = pause
try:
    mod.main(['init', '--group', sys.argv[2], '--name', 'race', '--date', '2026-12-22',
              '--title', 'Race', '--purpose', 'Lock check', '--next', 'Run', '--done', 'Winner exists'])
except ValueError as exc:
    sys.exit(str(exc))
"""
        opts = dict(cwd=self.root, env=dict(PATH="", HOME=str(self.root), TMPDIR=str(self.root)),
                    text=True, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        cmd = [sys.executable, "-I", "-S", "-B", "-c", worker, str(BIN)]
        with subprocess.Popen(cmd + ["work-gamma", "pause"], stdin=subprocess.PIPE, **opts) as p:
            try:
                self.assertEqual(p.stdout.readline().strip(), "ready")
                loser = subprocess.run(cmd + ["work-beta", "run"], timeout=10, **opts)
                self.assertNotEqual(loser.returncode, 0)
                self.assertIn("Another rattleproject init", loser.stderr)
            finally:
                _, errors = p.communicate("go\n", timeout=10)
        self.assertEqual(p.returncode, 0, errors)
        retry = subprocess.run(cmd + ["work-beta", "run"], timeout=10, **opts)
        self.assertNotEqual(retry.returncode, 0)
        self.assertIn("already exists", retry.stderr)


if __name__ == "__main__":
    unittest.main()
