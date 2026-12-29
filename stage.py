"""Assemble the offline private Windows runtime from a provisioned AniTTS builder.
Never copy the user workspace, voice exports, arbitrary environment config or caches.
"""
import argparse
import hashlib
import json
from pathlib import Path
import shutil
import subprocess

ROOT = Path(__file__).resolve().parent
DEST = ROOT / "release" / "AniTTS Studio 0.2.0" / "runtime"


def copy(src, dest):
    dest.parent.mkdir(parents=True, exist_ok=True)
    if src.is_dir():
        shutil.copytree(src, dest, dirs_exist_ok=True, ignore=shutil.ignore_patterns(
            "__pycache__", "*.pyc", ".git", "*.log", ".cache", "direct_url.json"))
    else:
        shutil.copy2(src, dest)


def stage(engine, fish):
    config = json.loads((engine / ".work/make-voice.json").read_text(encoding="utf-8"))
    java = Path(config['java']).parent
    print("Staging the pack compiler, Java and FFmpeg", flush=True)
    jars = engine / "benchmark/build/install/benchmark/lib"
    for src in jars.glob("*.jar"):
        copy(src, DEST / "lib" / src.name)
    if not (DEST / "lib/benchmark.jar").exists():
        raise FileNotFoundError("Run :benchmark:installDist in the engine project first")
    if not (DEST / "java/bin/java.exe").exists():
        subprocess.run([java / "jlink.exe", "--add-modules",
                        "java.base,java.logging,java.management,java.naming,java.sql,java.desktop,jdk.unsupported,jdk.crypto.ec,jdk.charsets",
                        "--strip-debug", "--no-header-files", "--no-man-pages", "--output", DEST / "java"], check=True)
    copy(Path(shutil.which("ffmpeg")).resolve(), DEST / "bin/ffmpeg.exe")
    py = Path(config["asr_python"]).parent
    for src in py.iterdir():
        if src.is_file() and src.suffix.lower() in {".dll", ".exe", ".pyd", ".zip", ".txt"}:
            copy(src, DEST / "python" / src.name)
    (DEST / "python/python311._pth").write_text("python311.zip\n.\n../scripts\n../libs\nimport site\n")
    for item in Path(config['asr_libs']).iterdir():
        if item.is_dir() and item.name.startswith(("numpy", "sherpa_onnx")):
            copy(item, DEST / "libs" / item.name)
    for name in ("model.int8.onnx", "tokens.txt", "LICENSE"):
        copy(Path(config["asr"]) / name, DEST / "sensevoice" / name)
    if fish:
        print("Checking and staging Fish S1 Mini", flush=True)
        for f in json.loads((ROOT / "worker/model-int8.json").read_text())["files"]:
            src = fish / f["name"]
            with src.open("rb") as stream:
                if hashlib.file_digest(stream, "sha256").hexdigest() != f["sha256"]:
                    raise ValueError(f"Unverified Fish model file {src.name}")
            copy(src, DEST / "fish" / src.name)
    ir = Path(config["irodori"])
    if ir.is_dir():
        print("Staging Irodori and its isolated PyTorch environment", flush=True)
        target = DEST / "irodori"
        rev = subprocess.check_output(["git", "-C", ir / "repo", "rev-parse", "HEAD"], text=True).strip()
        if rev not in (ROOT / "worker/irodori_render.py").read_text(encoding="utf-8"):
            raise ValueError("Unexpected Irodori revision")
        home = next(line.split(" = ")[1] for line in (ir / "repo/.venv/pyvenv.cfg").read_text().splitlines()
                    if line.startswith("home = "))
        copy(Path(home).resolve(), target / "python")
        copy(ir / "repo/.venv/Lib/site-packages", target / "python/Lib/site-packages")
        for name in ("irodori_tts", "LICENSE", "configs"):
            copy(ir / "repo" / name, target / "repo" / name)
        (target / "revision").write_text(rev)
        for name in ("Aratako--Irodori-TTS-v5-Small", "Aratako--Semantic-DACVAE-Japanese-32dim", "Sony--SilentCipher"):
            model = "models--" + name
            for sub in ("refs", "snapshots"):
                copy(ir / "hf/hub" / model / sub, target / "hf/hub" / model / sub)
    print("Offline runtime staged", flush=True)


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("engine", type=Path)
    cli.add_argument("--fish", type=Path)
    args = cli.parse_args()
    stage(args.engine.resolve(), args.fish)
