import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile
import tomllib
import unittest
import zipfile
from types import SimpleNamespace
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "scripts"))
import fill_handoff
import toolkit


def bash_path(path):
    # Git Bash on Windows accepts forward slashes with a drive letter.
    return str(path).replace(os.sep, "/").replace("\\", "/")


class ToolkitTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(prefix="ahill-toolkit-")
        self.addCleanup(self.temp.cleanup)
        self.base = Path(self.temp.name)

    def test_install_is_portable_and_repeatable(self):
        target, skills = self.base / "도구 with spaces", self.base / "skills"
        first = toolkit.install(target, skills, "full")
        self.assertGreater(first["changed"], 10)
        second = toolkit.install(target, skills, "full")
        self.assertEqual(second["changed"], 0)
        text = (skills / "ahill-work-memory/SKILL.md").read_text(encoding="utf-8")
        # Windows runners may expose TEMP through an 8.3 alias (RUNNER~1).
        # Installation intentionally writes the resolved, equivalent long path.
        self.assertIn(target.resolve().as_posix(), text)
        self.assertNotIn("{{TOOLKIT_ROOT}}", text)
        self.assertFalse((target / "private").exists())

    def test_dry_run_has_no_side_effects(self):
        target, skills = self.base / "target", self.base / "skills"
        self.assertTrue(toolkit.install(target, skills, "full", True)["dry_run"])
        self.assertFalse(target.exists())
        self.assertFalse(skills.exists())

    def test_installed_cli_uses_its_custom_directory_for_doctor_and_registration(self):
        target = self.base / "custom installation"
        toolkit.install(target, self.base / "skills", "adobe")
        toolkit.atomic_write(target / "adobe/premiere/node_modules/premiere-pro-mcp/package.json", '{"version":"1.14.5"}')
        env = dict(os.environ, CODEX_HOME=str(self.base / "other-codex"))
        def run(*args):
            result = subprocess.run([sys.executable, str(target / "toolkit.py"), *args],
                                    env=env, capture_output=True, text=True, encoding="utf-8")
            self.assertEqual(result.returncode, 0, result.stderr)
            return json.loads(result.stdout)
        checks = {row["component"]: row["status"] for row in run("doctor")["checks"]}
        self.assertEqual(checks["toolkit"], "found")
        self.assertTrue(run("mcp", "premiere", "--dry-run")["dry_run"])
        override = {row["component"]: row["status"] for row in run("doctor", "--target", str(self.base / "absent"))["checks"]}
        self.assertEqual(override["toolkit"], "missing")
        self.assertFalse((self.base / "other-codex").exists())

    def test_source_checkout_does_not_trust_a_foreign_installation_marker(self):
        source = self.base / "source"
        source.mkdir()
        toolkit.atomic_write(source / "installation.json", toolkit.encode({"product": "different-product", "target": str(source)}))
        with patch.object(toolkit, "ROOT", source), patch.dict(os.environ, {"CODEX_HOME": str(self.base / "codex")}):
            self.assertEqual(toolkit.default_target(), self.base / "codex/tooling/ahill-toolkit")

    def test_user_skill_conflict_prevents_entire_install(self):
        skills = self.base / "skills"
        existing = skills / "ahill-work-memory/SKILL.md"
        toolkit.atomic_write(existing, "user's own skill")
        target = self.base / "target"
        with self.assertRaisesRegex(ValueError, "User-edited"):
            toolkit.install(target, skills, "core")
        self.assertFalse(target.exists())
        self.assertEqual(existing.read_text(), "user's own skill")

    def test_install_refuses_unmanaged_directory(self):
        target = self.base / "target"
        toolkit.atomic_write(target / "important.txt", "keep")
        with self.assertRaisesRegex(ValueError, "empty directory"):
            toolkit.install(target, self.base / "skills", "core")

    def test_interrupted_install_resumes_without_deleting_files(self):
        target, skills = self.base / "target", self.base / "skills"
        original_write = toolkit.atomic_write
        calls = 0
        def interrupted(path, data):
            nonlocal calls
            calls += 1
            if calls == 4:
                raise OSError("simulated write interruption")
            original_write(path, data)
        with patch.object(toolkit, "atomic_write", side_effect=interrupted):
            with self.assertRaises(OSError):
                toolkit.install(target, skills, "full")
        self.assertEqual(json.loads((target / "installation.json").read_text())["state"], "installing")
        toolkit.install(target, skills, "full")
        self.assertEqual(json.loads((target / "installation.json").read_text())["state"], "complete")
        self.assertEqual(toolkit.install(target, skills, "full")["changed"], 0)

    def test_interrupted_install_still_preserves_user_edits(self):
        target, skills = self.base / "target", self.base / "skills"
        original_write = toolkit.atomic_write
        calls = 0
        def interrupted(path, data):
            nonlocal calls
            calls += 1
            if calls == 4:
                raise OSError("simulated interruption")
            original_write(path, data)
        with patch.object(toolkit, "atomic_write", side_effect=interrupted):
            with self.assertRaises(OSError):
                toolkit.install(target, skills, "full")
        first = next(p for p in target.rglob("*") if p.is_file() and p.name != "installation.json")
        first.write_bytes(b"user edit after interruption")
        with self.assertRaisesRegex(ValueError, "User-edited"):
            toolkit.install(target, skills, "full")
        self.assertEqual(first.read_bytes(), b"user edit after interruption")

    def test_reinstall_preserves_user_edits_and_previous_profiles(self):
        target, skills = self.base / "target", self.base / "skills"
        toolkit.install(target, skills, "adobe")
        result = toolkit.install(target, skills, "research")
        self.assertIn("ahill-adobe-editing", result["skills"])
        edited = skills / "ahill-work-memory/SKILL.md"
        toolkit.atomic_write(edited, "local edits")
        with self.assertRaisesRegex(ValueError, "User-edited"):
            toolkit.install(target, skills, "core")

    def test_toml_merge_preserves_bytes_and_backs_up(self):
        config = self.base / "config.toml"
        original = b'\xef\xbb\xbf# user comment\r\nmodel = "user-choice"\r\n[mcp_servers.existing]\r\ncommand = "keep"\r\n'
        config.write_bytes(original)
        entry = {"command": "node", "args": [str(self.base / 'space "quote"' / "entry.mjs")],
                 "env": {"SETTINGS_FILE": str(self.base / "private.json")}}
        result = toolkit.merge_mcp(config, "ahill_test", entry)
        self.assertEqual(Path(result["backup"]).read_bytes(), original)
        self.assertTrue(config.read_bytes().startswith(original))
        parsed = tomllib.loads(config.read_text(encoding="utf-8-sig"))
        self.assertEqual(parsed["model"], "user-choice")
        self.assertEqual(parsed["mcp_servers"]["ahill_test"], entry)
        self.assertFalse(toolkit.merge_mcp(config, "ahill_test", entry)["changed"])

    def test_toml_conflict_is_non_destructive(self):
        config = self.base / "config.toml"
        original = '[mcp_servers.ahill_test]\ncommand = "keep"\n'
        config.write_text(original)
        with self.assertRaisesRegex(ValueError, "different settings"):
            toolkit.merge_mcp(config, "ahill_test", {"command": "replace"})
        self.assertEqual(config.read_text(), original)
        self.assertEqual(len(list(self.base.iterdir())), 1)

    def test_invalid_toml_never_gets_modified(self):
        config = self.base / "config.toml"
        config.write_text("[broken")
        with self.assertRaises(tomllib.TOMLDecodeError):
            toolkit.merge_mcp(config, "ahill_test", {"command": "node"})
        self.assertEqual(config.read_text(), "[broken")

    def test_config_dry_run_creates_nothing(self):
        config = self.base / "missing/config.toml"
        toolkit.merge_mcp(config, "ahill_test", {"command": "node"}, True)
        self.assertFalse(config.parent.exists())

    def test_mcp_registration_generates_private_settings_and_keeps_token_out_of_config(self):
        target = self.base / "runtime"
        toolkit.atomic_write(target / "adobe/premiere/launcher.mjs", "// fixture")
        toolkit.atomic_write(target / "adobe/premiere/node_modules/premiere-pro-mcp/package.json",
                             '{"version":"1.14.5"}')
        args = SimpleNamespace(target=target, kind="premiere", port=17788,
                               config=self.base / "codex/config.toml", dry_run=True)
        with patch.object(toolkit.shutil, "which", return_value="node"):
            toolkit.register_mcp(args)
            self.assertFalse((target / "private").exists())
            self.assertFalse(args.config.exists())
            args.dry_run = False
            toolkit.register_mcp(args)
            settings = (target / "private/premiere.json").read_text()
            token = json.loads(settings)["token"]
            self.assertEqual(len(token), 64)
            self.assertNotIn(token, args.config.read_text())
            self.assertFalse(toolkit.register_mcp(args)["changed"])
            self.assertEqual((target / "private/premiere.json").read_text(), settings)

    def test_distributed_patch_payloads_match_their_checksums(self):
        for kind in ("premiere", "photoshop"):
            bundle = ROOT / "adobe/patches" / kind
            data = json.loads((bundle / "patch.json").read_text())
            for entry in data["files"]:
                payload = (bundle / "files" / entry["path"]).read_bytes()
                self.assertEqual(toolkit.sha(payload), entry["after_sha256"], entry["path"])

    def test_invalid_private_settings_are_rejected_before_registration(self):
        target = self.base / "runtime"
        toolkit.atomic_write(target / "adobe/premiere/launcher.mjs", "// fixture")
        toolkit.atomic_write(target / "adobe/premiere/node_modules/premiere-pro-mcp/package.json", '{"version":"1.14.5"}')
        settings = target / "private/premiere.json"
        config = self.base / "config.toml"
        args = SimpleNamespace(target=target, kind="premiere", port=7788, config=config, dry_run=False)
        bad = [{"port":7788,"token":"z"*32}, {"port":7788,"token":"z"*64},
               {"port":7788,"token":"A"*64}, {"port":7788,"token":None},
               {"port":True,"token":"a"*64}, {"port":7788.0,"token":"a"*64}, []]
        for values in bad:
            original = toolkit.encode(values)
            toolkit.atomic_write(settings, original)
            with patch.object(toolkit.shutil, "which", return_value="node"):
                with self.assertRaises(ValueError):
                    toolkit.register_mcp(args)
            self.assertFalse(config.exists())
            self.assertEqual(settings.read_text(), original)

    def bundle(self):
        bundle = self.base / "bundle"
        toolkit.atomic_write(bundle / "files/main.js", b"new")
        toolkit.atomic_write(bundle / "files/lib/new.js", b"additional")
        data = {"files": [
            {"path": "main.js", "before_sha256": toolkit.sha(b"old"), "after_sha256": toolkit.sha(b"new")},
            {"path": "lib/new.js", "before_sha256": None, "after_sha256": toolkit.sha(b"additional")},
        ]}
        toolkit.atomic_write(bundle / "patch.json", toolkit.encode(data))
        return bundle

    def test_patch_is_hash_checked_repeatable_and_backed_up(self):
        bundle, dest = self.bundle(), self.base / "plugin"
        toolkit.atomic_write(dest / "main.js", b"old")
        result = toolkit.apply_patch_bundle(bundle, dest)
        self.assertEqual((dest / "main.js").read_bytes(), b"new")
        self.assertEqual((Path(result["backup"]) / "main.js").read_bytes(), b"old")
        self.assertEqual(toolkit.apply_patch_bundle(bundle, dest)["changed"], 0)

    def test_wrong_patch_version_does_not_partially_modify(self):
        bundle, dest = self.bundle(), self.base / "plugin"
        toolkit.atomic_write(dest / "main.js", b"old")
        toolkit.atomic_write(dest / "lib/new.js", b"user version")
        with self.assertRaisesRegex(ValueError, "Wrong version"):
            toolkit.apply_patch_bundle(bundle, dest)
        self.assertEqual((dest / "main.js").read_bytes(), b"old")
        self.assertFalse(list(dest.glob(".ahill-backup-*")))

    def test_patch_dry_run_does_not_write(self):
        bundle, dest = self.bundle(), self.base / "plugin"
        toolkit.atomic_write(dest / "main.js", b"old")
        toolkit.apply_patch_bundle(bundle, dest, True)
        self.assertEqual((dest / "main.js").read_bytes(), b"old")
        self.assertFalse((dest / "lib").exists())

    def test_path_traversal_is_rejected(self):
        for path in ("../escape", "/escape", "C:/escape", "sub/../../escape", "sub\\escape"):
            with self.assertRaises(ValueError):
                toolkit.safe_child(self.base, path)

    def test_project_scaffold_preserves_nonempty_folders(self):
        dest = self.base / "project"
        toolkit.new_project(dest)
        self.assertTrue((dest / "06_premiere").is_dir())
        self.assertIsNone(json.loads((dest / "handoff.json").read_text())["width"])
        with self.assertRaisesRegex(ValueError, "empty"):
            toolkit.new_project(dest)

    def test_release_allowlist_excludes_generated_and_private_data(self):
        self.assertEqual(toolkit.release_issues(), [])
        output = self.base / "release.zip"
        toolkit.make_release(output)
        with zipfile.ZipFile(output) as archive:
            names = archive.namelist()
            self.assertEqual(len(names), len(toolkit.public_paths()))
            self.assertTrue(any(name.endswith("/README.md") for name in names))
            self.assertFalse(any("/node_modules/" in n or "/private/" in n for n in names))

    def test_cli_errors_produce_nonzero_exit(self):
        completed = subprocess.run([sys.executable, str(ROOT / "toolkit.py"), "new-project", str(ROOT)],
                                   capture_output=True, text=True, encoding="utf-8")
        self.assertEqual(completed.returncode, 1)
        self.assertIn("error", json.loads(completed.stderr))


class StandaloneSkillTests(unittest.TestCase):
    """v0.1.3: one self-contained ZIP per skill for skill marketplaces."""

    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(prefix="ahill-package-")
        self.addCleanup(self.temp.cleanup)
        self.base = Path(self.temp.name)

    @staticmethod
    def linked_paths(text):
        found = set()
        for match in re.findall(r"\./([A-Za-z0-9_][A-Za-z0-9_./-]*)", text):
            found.add(match.rstrip(".,);\"'"))
        return found

    def fixture(self, body, name="ahill-test", bundles=()):
        repo = self.base / "repo"
        toolkit.atomic_write(repo / "skills" / name / "SKILL.md",
                             f"---\nname: {name}\ndescription: fixture\n---\n\n{body}\n")
        return repo

    def test_each_skill_becomes_a_standalone_zip(self):
        output = self.base / "dist" / "skills"
        result = toolkit.package_skills(output, root=ROOT)
        self.assertEqual([item["skill"] for item in result["skills"]], sorted(toolkit.SKILLS))
        self.assertEqual(result["files"], sum(item["files"] for item in result["skills"]))
        for item in result["skills"]:
            archive_path = Path(item["archive"]).resolve()
            self.assertEqual(archive_path, (output / f"{item['skill']}.zip").resolve())
            with zipfile.ZipFile(archive_path) as archive:
                names = archive.namelist()
                self.assertEqual(names[0], "SKILL.md")
                self.assertEqual(item["files"], len(names))
                self.assertEqual(item["bytes"], archive_path.stat().st_size)
                text = archive.read("SKILL.md").decode("utf-8")
                self.assertNotIn("{{TOOLKIT_ROOT}}", text)
                self.assertNotIn(ROOT.as_posix(), text)
                self.assertIn("name: " + item["skill"], text.split("---")[1])
                for relative in toolkit.SKILL_BUNDLES[item["skill"]]:
                    self.assertIn(relative, names)
                # Every `.`-relative link in the packaged SKILL.md must resolve.
                for relative in self.linked_paths(text):
                    self.assertIn(relative, names, f"{item['skill']} links to missing {relative}")
                self.assertFalse(any("node_modules" in n or "private" in n or "__pycache__" in n
                                     for n in names))

    def test_packaging_is_byte_identical_on_rerun(self):
        first = toolkit.package_skills(self.base / "out", root=ROOT)
        second = toolkit.package_skills(self.base / "out", root=ROOT)
        self.assertEqual([item["sha256"] for item in first["skills"]],
                         [item["sha256"] for item in second["skills"]])

    def test_packaging_refuses_leaks_before_writing(self):
        cases = (("Clip copied from C:" + "/Users/someone/private/clip.mp4", "credential"),
                 ("Run python {0}/toolkit.py".format(
                     bash_path(Path(self.base / "repo").resolve())), "Absolute installation path"))
        for body, message in cases:
            repo = self.fixture(body)
            with patch.object(toolkit, "SKILLS", ("ahill-test",)), \
                    patch.object(toolkit, "SKILL_BUNDLES", {"ahill-test": ()}):
                with self.assertRaises(ValueError) as caught:
                    toolkit.package_skills(self.base / "out", root=repo)
            self.assertIn(message, str(caught.exception))
            self.assertFalse((self.base / "out").exists())

    def test_packaging_reports_missing_bundled_asset(self):
        repo = self.fixture("See docs/MISSING.md")
        with patch.object(toolkit, "SKILLS", ("ahill-test",)), \
                patch.object(toolkit, "SKILL_BUNDLES", {"ahill-test": ("docs/MISSING.md",)}):
            with self.assertRaisesRegex(ValueError, "Missing bundled asset"):
                toolkit.package_skills(self.base / "out", root=repo)

    def test_packaging_reports_frontmatter_mismatch(self):
        repo = self.base / "repo"
        toolkit.atomic_write(repo / "skills" / "ahill-test" / "SKILL.md",
                             "---\nname: another-skill\ndescription: fixture\n---\n\nBody\n")
        with patch.object(toolkit, "SKILLS", ("ahill-test",)), \
                patch.object(toolkit, "SKILL_BUNDLES", {"ahill-test": ()}):
            with self.assertRaisesRegex(ValueError, "Frontmatter name mismatch"):
                toolkit.package_skills(self.base / "out", root=repo)


    def test_release_manifest_tracks_new_files(self):
        listed = json.loads((ROOT / "release-files.json").read_text(encoding="utf-8"))["files"]
        for relative in ("setup.sh", "scripts/fill_handoff.py",
                         "templates/examples/shorts-vlog-brief.md",
                         "templates/examples/shorts-vlog-handoff.json"):
            self.assertIn(relative, listed)
            self.assertTrue((ROOT / relative).is_file(), relative)
        self.assertEqual(toolkit.release_issues(), [])


class HandoffHelperTests(unittest.TestCase):
    PROBE = {
        "streams": [
            {"codec_type": "video", "width": 1920, "height": 1080, "avg_frame_rate": "30000/1001",
             "r_frame_rate": "30/1", "color_space": "bt709", "duration": "12.512"},
            {"codec_type": "audio", "sample_rate": "48000"},
        ],
        "format": {"duration": "12.512000"},
    }

    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(prefix="ahill-handoff-")
        self.addCleanup(self.temp.cleanup)
        self.base = Path(self.temp.name)

    def test_parse_extracts_measured_values(self):
        result = fill_handoff.parse_ffprobe_json(json.dumps(self.PROBE))
        self.assertEqual(result["width"], 1920)
        self.assertEqual(result["height"], 1080)
        self.assertEqual(result["fps"], {"numerator": 30000, "denominator": 1001})
        self.assertEqual(result["duration_seconds"], 12.512)
        self.assertEqual(result["color_space"], "bt709")
        self.assertEqual(result["audio_sample_rate"], 48000)

    def test_missing_streams_and_fields_stay_null(self):
        result = fill_handoff.parse_ffprobe_json({"streams": [{"codec_type": "video", "width": 1080,
                                                               "height": 1920, "color_space": "unknown"}],
                                                  "format": {}})
        self.assertIsNone(result["fps"])
        self.assertIsNone(result["duration_seconds"])
        self.assertIsNone(result["color_space"])
        self.assertIsNone(result["audio_sample_rate"])
        self.assertEqual(fill_handoff.parse_ffprobe_json("{\"streams\": []}"),
                         {"width": None, "height": None, "fps": None, "duration_seconds": None,
                          "color_space": None, "audio_sample_rate": None})

    def test_frame_rate_falls_back_to_real_rate(self):
        probe = {"streams": [{"codec_type": "video", "avg_frame_rate": "0/0", "r_frame_rate": "25/1"}]}
        self.assertEqual(fill_handoff.parse_ffprobe_json(probe)["fps"], {"numerator": 25, "denominator": 1})
        probe["streams"][0] = {"codec_type": "video", "avg_frame_rate": "30000/1001"}
        self.assertEqual(fill_handoff.parse_ffprobe_json(probe)["fps"],
                         {"numerator": 30000, "denominator": 1001})
        probe["streams"][0] = {"codec_type": "video", "avg_frame_rate": "0/0", "r_frame_rate": "0/0"}
        self.assertIsNone(fill_handoff.parse_ffprobe_json(probe)["fps"])

    def test_invalid_payloads_are_rejected(self):
        for payload in ("", "not json", "[1, 2]", {"streams": "video"}, 42):
            with self.assertRaises(ValueError):
                fill_handoff.parse_ffprobe_json(payload)

    def test_build_handoff_keeps_template_shape_and_unverified_checks(self):
        template = json.loads((ROOT / "templates" / "handoff.json").read_text(encoding="utf-8"))
        handoff = fill_handoff.build_handoff(json.dumps(self.PROBE), template, "sample-shorts-vlog")
        self.assertEqual(list(handoff), list(template))
        self.assertEqual(handoff["project_slug"], "sample-shorts-vlog")
        self.assertEqual(handoff["verification"], {"metadata": False, "visual": False, "audio_listened": False})
        self.assertIsNone(handoff["editable_master"])
        self.assertIsNone(handoff["alpha_required"])
        # The template passed in is never mutated.
        self.assertIsNone(template["width"])

    def test_cli_fills_handoff_from_saved_probe(self):
        probe = self.base / "probe.json"
        probe.write_text(json.dumps(self.PROBE), encoding="utf-8")
        output = self.base / "project" / "handoff.json"
        completed = subprocess.run(
            [sys.executable, str(ROOT / "scripts" / "fill_handoff.py"), "--probe", str(probe),
             "--template", str(ROOT / "templates" / "handoff.json"), "--slug", "sample-shorts-vlog",
             "--output", str(output)], capture_output=True, text=True, encoding="utf-8")
        self.assertEqual(completed.returncode, 0, completed.stderr)
        written = json.loads(output.read_text(encoding="utf-8"))
        self.assertEqual((written["width"], written["height"]), (1920, 1080))
        self.assertEqual(written["fps"], {"numerator": 30000, "denominator": 1001})
        self.assertFalse(written["verification"]["metadata"])
        self.assertIn("width", json.loads(completed.stdout)["measured"])

    def test_cli_reports_invalid_probe(self):
        probe = self.base / "probe.json"
        probe.write_text("{", encoding="utf-8")
        completed = subprocess.run(
            [sys.executable, str(ROOT / "scripts" / "fill_handoff.py"), "--probe", str(probe)],
            capture_output=True, text=True, encoding="utf-8")
        self.assertEqual(completed.returncode, 1)
        self.assertIn("error", json.loads(completed.stderr))

    @unittest.skipUnless(shutil.which("ffprobe") and shutil.which("ffmpeg"), "ffmpeg/ffprobe not installed")
    def test_probe_media_reads_a_generated_clip(self):
        media = self.base / "clip.mp4"
        made = subprocess.run(
            [shutil.which("ffmpeg"), "-hide_banner", "-loglevel", "error", "-y",
             "-f", "lavfi", "-i", "testsrc=size=320x240:rate=25",
             "-f", "lavfi", "-i", "sine=frequency=440:sample_rate=44100", "-t", "1",
             "-c:v", "libx264", "-pix_fmt", "yuv420p", "-c:a", "aac", str(media)],
            capture_output=True, text=True, encoding="utf-8", errors="replace")
        if made.returncode != 0 or not media.exists():
            self.skipTest("ffmpeg could not encode the fixture: " + (made.stderr or "")[:160])
        result = fill_handoff.parse_ffprobe_json(fill_handoff.probe_media(media))
        self.assertEqual((result["width"], result["height"]), (320, 240))
        self.assertEqual(result["fps"], {"numerator": 25, "denominator": 1})
        self.assertEqual(result["audio_sample_rate"], 44100)
        self.assertIsNotNone(result["duration_seconds"])


class SetupScriptTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(prefix="ahill-setup-")
        self.addCleanup(self.temp.cleanup)
        self.base = Path(self.temp.name)
        self.script = ROOT / "setup.sh"
        self.bash = shutil.which("bash") or shutil.which("bash.exe")

    def require_bash(self):
        if not self.bash:
            self.skipTest("bash is not available on this machine")
        return self.bash

    def run_script(self, *arguments):
        return subprocess.run([self.require_bash(), bash_path(self.script), *arguments],
                              capture_output=True, text=True, encoding="utf-8", errors="replace")

    def test_installer_exists_and_parses(self):
        self.assertTrue(self.script.is_file())
        self.assertTrue(os.access(self.script, os.R_OK))
        completed = subprocess.run([self.require_bash(), "-n", bash_path(self.script)],
                                   capture_output=True, text=True, encoding="utf-8", errors="replace")
        self.assertEqual(completed.returncode, 0, completed.stderr)
        text = self.script.read_text(encoding="utf-8")
        for option in ("--profile", "--target", "--skills-home", "--dry-run", "toolkit.py"):
            self.assertIn(option, text)

    def test_dry_run_prints_the_plan_and_writes_nothing(self):
        target, skills = self.base / "toolkit", self.base / "skills"
        completed = self.run_script("--profile", "research", "--target", bash_path(target),
                                    "--skills-home", bash_path(skills), "--dry-run")
        self.assertEqual(completed.returncode, 0, completed.stderr)
        plan = json.loads(completed.stdout)
        self.assertTrue(plan["dry_run"])
        self.assertEqual(plan["skills"], ["ahill-research-browser", "ahill-work-memory"])
        self.assertFalse(target.exists())
        self.assertFalse(skills.exists())

    def test_unknown_profile_fails_before_installing(self):
        completed = self.run_script("--profile", "bogus", "--target", bash_path(self.base / "toolkit"))
        self.assertEqual(completed.returncode, 2)
        self.assertIn("Unknown profile", completed.stderr)
        self.assertFalse((self.base / "toolkit").exists())

    def test_install_runs_and_rewrites_toolkit_root(self):
        target, skills = self.base / "toolkit", self.base / "skills"
        completed = self.run_script("--profile", "core", "--target", bash_path(target),
                                    "--skills-home", bash_path(skills))
        self.assertEqual(completed.returncode, 0, completed.stderr)
        self.assertEqual(json.loads(completed.stdout)["state"], "complete")
        installed = (skills / "ahill-work-memory" / "SKILL.md").read_text(encoding="utf-8")
        self.assertNotIn("{{TOOLKIT_ROOT}}", installed)
        self.assertIn(target.resolve().as_posix(), installed)


if __name__ == "__main__":
    unittest.main()
