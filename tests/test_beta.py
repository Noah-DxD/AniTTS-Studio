"""Small, offline checks for the public beta entry points."""
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
from downloads import Network, validate
from prerequisites import requirements
from project import read


class Beta(unittest.TestCase):
    def test_packaged_assets(self):
        from bundle import bundled_assets
        paths = {source.name: (source, dest) for source, dest in bundled_assets()}
        self.assertNotIn("engines.json", paths)
        self.assertTrue(all(source.exists() for source, _ in paths.values()))
        self.assertEqual(paths["engines-v3.json"][1], "assets")
        self.assertEqual(paths["ja-JP.json"][1], "assets")
        self.assertEqual(paths["instructions.txt"][1], "assets")
        licenses, dest = paths["licenses"]
        self.assertEqual(dest, "assets/licenses")
        self.assertTrue((licenses / "FunASR-model.txt").is_file())

    def test_public_download(self):
        net = Network()
        url = net.asset("v0.3.0", "Studio-0.3.0.zip.001")
        self.assertEqual(url, "https://github.com/Noah-DxD/AniTTS-Studio/releases/download/v0.3.0/Studio-0.3.0.zip.001")
        with patch.object(net.opener, "open") as send:
            net.open(url, 20)
            request = send.call_args.args[0]
            self.assertFalse(request.has_header("Authorization"))
            self.assertEqual(request.get_header("Range"), "bytes=20-")
        with self.assertRaises(ValueError):
            net.asset("v0.3.0", "../not-an-asset")

    def test_offline_space_and_public_parts(self):
        doc = read(Path(__file__).resolve().parents[1] / "assets/engines-v3.json")
        p = validate(doc)["irodori","5.0.0"]
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            installed, download, temporary = requirements(p,root,root)
            self.assertGreater(download, 8_000_000_000)
            self.assertGreater(temporary, 0)
            self.assertGreater(installed, download)
            (root/p["offline"]["name"]).touch()
            self.assertEqual(requirements(p,root,root)[1:],(0,0))
