"""Test packing on a disposable copy of a short completed test project."""
import json
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

RUNTIME = Path(__file__).resolve().parents[1] / "release" / "AniTTS Studio 0.2.0" / "runtime"


def smoke(path):
    results = json.loads((path / "results.json").read_text(encoding="utf-8"))
    clips = results["clips"]
    assert clips and len(clips) <= 16
    with tempfile.TemporaryDirectory() as td:
        private = Path(td)
        for name in ("job.json", "voice.zip", "plan.json", "results.json", "voice.json", "reference.bin", "identity.json"):
            shutil.copyfile(path / name, private / name)
        for entry in clips:
            pack = Path(entry["pack"]) / "voice.anv"
            (private / pack).parent.mkdir(exist_ok=True, parents=True)
            shutil.copyfile(path / pack, private / pack)
        marks = {c["key"]: "approved" for c in clips}

        def verify(expected):
            (private / "decisions.json").write_text(json.dumps(marks))
            subprocess.run([RUNTIME / "python/python.exe", "-B", "-X", "utf8", RUNTIME / "scripts/job.py",
                            private, "export"], check=True, cwd=private)
            result = json.loads((private / "export.json").read_text())
            assert result["recordings"] == expected
            assert result["instructions"] == len([c for c in clips if c["group"] == "base"])
        verify(len(clips))
        if clips[-1]["group"] == "extra":
            marks[clips[-1]["key"]] = "flagged"
            verify(len(clips)-1)


if __name__ == "__main__":
    for directory in sys.argv[1:]:
        smoke(Path(directory))
