"""Public package allowlist and installer boundary contracts."""
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SCRIPTS = ROOT / "model-router" / "scripts"
sys.path.insert(0, str(SCRIPTS))
import public_package


class PublicPackageTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.source = self.root / "source"
        shutil.copytree(ROOT / "model-router", self.source, symlinks=True)
        shutil.copy2(ROOT / "LICENSE", self.source / "LICENSE")
        (self.source / "private.py").write_text("premium sentinel", encoding="utf-8")
        (self.source / "scripts" / "private.py").write_text("premium script sentinel", encoding="utf-8")
        (self.source / "assets" / "private.py").write_text("premium asset sentinel", encoding="utf-8")
        external = self.root / "external-secret.py"
        external.write_text("outside sentinel", encoding="utf-8")
        try:
            (self.source / "external-link.py").symlink_to(external)
        except (OSError, NotImplementedError):
            self.skipTest("symlinks unavailable")

    def test_allowlist_copy_excludes_unknown_files_and_keeps_license(self):
        for bundle in (False, True):
            destination = self.root / ("bundle" if bundle else "installed")
            public_package.copy_public_package(self.source, destination, bundle=bundle)
            paths = [path for path in destination.rglob("*") if path.is_file()]
            self.assertTrue((destination / "LICENSE").is_file())
            self.assertFalse(any(path.name in {"private.py", "external-link.py"} for path in paths))
            for canary in ("premium sentinel", "premium script sentinel", "premium asset sentinel"):
                self.assertFalse(any(canary in path.read_text(encoding="utf-8", errors="ignore") for path in paths))
            self.assertFalse(any(path.read_text(encoding="utf-8", errors="ignore").find("outside sentinel") >= 0
                                 for path in paths))

    def test_selected_symlink_and_malformed_allowlist_paths_are_rejected(self):
        manifest_path = self.source / "public-manifest.json"
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
        selected = self.source / "scripts" / "router.py"
        selected.unlink()
        selected.symlink_to(self.root / "external-secret.py")
        with self.assertRaises((ValueError, OSError)):
            public_package.copy_public_package(self.source, self.root / "bad-link")

        selected.unlink()
        shutil.copy2(ROOT / "model-router" / "scripts" / "router.py", selected)
        def replace_path(value, target, replacement):
            changed = False
            if isinstance(value, str):
                return (replacement, True) if value == target else (value, False)
            if isinstance(value, list):
                result = []
                for item in value:
                    next_item, updated = replace_path(item, target, replacement)
                    result.append(next_item)
                    changed = changed or updated
                return result, changed
            if isinstance(value, dict):
                result = {}
                for key, item in value.items():
                    next_key = replacement if key == target else key
                    next_item, updated = replace_path(item, target, replacement)
                    result[next_key] = next_item
                    changed = changed or updated or next_key != key
                return result, changed
            return value, False

        bad_manifest, changed = replace_path(manifest, "scripts/router.py", "../outside.py")
        self.assertTrue(changed)
        manifest_path.write_text(json.dumps(bad_manifest), encoding="utf-8")
        with self.assertRaises((ValueError, OSError)):
            public_package.copy_public_package(self.source, self.root / "bad-path")

    def test_standard_installer_uses_public_package_filter(self):
        tree = self.root / "checkout"
        tree.mkdir()
        shutil.copy2(ROOT / "install.sh", tree / "install.sh")
        shutil.copytree(self.source, tree / "model-router", symlinks=True)
        (tree / "LICENSE").write_bytes((ROOT / "LICENSE").read_bytes())
        destination = self.root / "prefix with spaces"
        result = subprocess.run(["sh", str(tree / "install.sh"), "--dest", str(destination)],
                                text=True, capture_output=True, timeout=30, check=False)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertTrue((destination / "LICENSE").is_file())
        self.assertFalse((destination / "scripts" / "private.py").exists())
        for canary in ("premium sentinel", "premium script sentinel", "premium asset sentinel"):
            self.assertFalse(any(canary in path.read_text(encoding="utf-8", errors="ignore")
                                 for path in destination.rglob("*") if path.is_file()))

    def test_statusbar_installer_uses_bundle_filter(self):
        tree = self.root / "checkout-statusbar"
        tree.mkdir()
        shutil.copy2(ROOT / "install.sh", tree / "install.sh")
        shutil.copytree(self.source, tree / "model-router", symlinks=True)
        (tree / "LICENSE").write_bytes((ROOT / "LICENSE").read_bytes())
        prefix = self.root / "statusbar-prefix"
        bashrc = self.root / "bashrc"
        bashrc.write_text("# user shell config\n", encoding="utf-8")
        result = subprocess.run([sys.executable, str(tree / "model-router" / "scripts" / "statusbar_install.py"),
                                 "--prefix", str(prefix), "--bashrc", str(bashrc)],
                                text=True, capture_output=True, timeout=30, check=False)
        self.assertEqual(result.returncode, 0, result.stderr)
        bundle = prefix / "share" / "model-router" / "statusbar"
        self.assertTrue((bundle / "LICENSE").is_file())
        self.assertFalse((bundle / "scripts" / "private.py").exists())
        for canary in ("premium sentinel", "premium script sentinel", "premium asset sentinel"):
            self.assertFalse(any(canary in path.read_text(encoding="utf-8", errors="ignore")
                                 for path in bundle.rglob("*") if path.is_file()))

    def test_public_workflow_imports_without_private_module_on_path(self):
        installed = self.root / "installed-import"
        public_package.copy_public_package(self.source, installed)
        script = "import sys; sys.path.insert(0, sys.argv[1]); import workflow, strategy_contract, remote_strategy; print('ok')"
        env = dict(os.environ)
        env.pop("PYTHONPATH", None)
        result = subprocess.run([sys.executable, "-c", script, str(installed / "scripts")], cwd=self.root,
                                env=env, text=True, capture_output=True, timeout=10, check=False)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(result.stdout.strip(), "ok")


if __name__ == "__main__":
    unittest.main()
