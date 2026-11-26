"""Run with python -m unittest discover -s tests."""
import hashlib
import json
from pathlib import Path
import unittest


ROOT = Path(__file__).resolve().parents[1]


class ManifestTests(unittest.TestCase):
    def test_every_official_adapter_declares_its_runtime_helper_requirement(self):
        manifest = json.loads((ROOT / "manifest.json").read_text(encoding="utf-8"))
        adapter = next(mod for mod in manifest["games"]["roadwarden"]["mods"]
                       if mod["file"] == "roadwarden/roadwarden.rpy")
        self.assertEqual(adapter["requires_shim_api"], 1)
        self.assertTrue(all(mod["requires_shim_api"] == 1
                            for mod in manifest["games"]["roadwarden"]["mods"]))
        for entry in manifest["games"].values():
            for mod in entry["mods"]:
                self.assertIs(type(mod["requires_shim_api"]), int)
                self.assertEqual(mod["requires_shim_api"], 1)

    def test_ending_declarations_match_the_runtime_call(self):
        # The manifest field documents what the adapter declares at runtime;
        # only the runtime call turns the inferred ending off, so they must
        # agree. Roadwarden's catalogue is not verified complete, so it keeps
        # inference on (its adapter endings are still published).
        manifest = json.loads((ROOT / "manifest.json").read_text(encoding="utf-8"))
        providers = set()
        for game, entry in manifest["games"].items():
            for mod in entry["mods"]:
                declared = mod.get("provides_ending_events", False)
                self.assertIs(type(declared), bool)
                calls = "_vnf_declare_ending_events()" in (ROOT / mod["file"]).read_text(encoding="utf-8")
                with self.subTest(game=game, file=mod["file"]):
                    self.assertEqual(declared, calls)
                if declared:
                    providers.add(mod["file"])
        self.assertEqual(providers, {"echoes_of_tomorrow/echoes_progress.rpy",
                                     "mystic_cafe/mystic_cafe.rpy"})

    def test_license_matches_manifest(self):
        manifest = json.loads((ROOT / "manifest.json").read_text(encoding="utf-8"))
        entry = manifest["license"]
        self.assertEqual(entry["file"], "LICENSE")
        data = (ROOT / "LICENSE").read_bytes()
        self.assertNotIn(b"\r", data)
        self.assertEqual(hashlib.sha256(data).hexdigest(), entry["sha256"])

    def test_every_adapter_matches_its_manifest(self):
        manifest = json.loads((ROOT / "manifest.json").read_text(encoding="utf-8"))
        for game, entry in manifest["games"].items():
            for adapter in entry["mods"]:
                with self.subTest(game=game, file=adapter["file"]):
                    data = (ROOT / adapter["file"]).read_bytes()
                    self.assertNotIn(b"\r", data)
                    self.assertEqual(hashlib.sha256(data).hexdigest(), adapter["sha256"])


if __name__ == "__main__":
    unittest.main()
