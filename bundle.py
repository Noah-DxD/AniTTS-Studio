"""Build the GUI or assemble a private, offline Windows setup kit."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import zipfile

HOME = Path(__file__).resolve().parent
APP = HOME / "release" / "AniTTS Studio"
KIT = HOME / "release" / "Offline setup"
BUILD = HOME / "build"
PARTS = {"fish": "Fish", "irodori": "Irodori", "app": "Studio"}
RUNTIME = APP / "runtime"


def freeze(installer=False):
    from PySide6.QtWidgets import QApplication
    from design import symbol
    app = QApplication.instance() or QApplication([])
    icon = BUILD / "studio.ico"
    if not symbol("logo").pixmap(72,72).save(str(icon)):
        raise RuntimeError("Unable to write the icon.")
    name = "AniTTS Studio Setup" if installer else "AniTTS Studio"
    data = "build/packages.json" if installer else "assets/instructions.txt"
    target = "." if installer else "assets"
    subprocess.run([sys.executable, "-m", "PyInstaller", "--noconfirm", "--windowed",
                    "--onefile" if installer else "--onedir", "--noupx", "--name", name,
                    "--icon", str(icon), "--specpath", "build", "--distpath", "build/frozen",
                    "--workpath", "build/pyinstaller", "--log-level", "WARN",
                    "--add-data", f"{HOME / data}{os.pathsep}{target}",
                    str(HOME / ("setup_app.py" if installer else "studio.py"))], check=True)
    if installer:
        KIT.mkdir(exist_ok=True, parents=True)
        shutil.copy2(BUILD / "frozen" / (name + ".exe"), KIT / (name + ".exe"))
        return
    shutil.copytree(BUILD / "frozen" / name, APP, dirs_exist_ok=True)
    scripts = RUNTIME / "scripts"
    scripts.mkdir(exist_ok=True, parents=True)
    for path in [*sorted((HOME / "worker").glob("*.py")), HOME / "worker/model-int8.json", HOME / "project.py"]:
        shutil.copy2(path, scripts / path.name)
    shutil.copy2(HOME / "README.md", APP / "README.md")


def archive(package):
    KIT.mkdir(exist_ok=True, parents=True)
    out = KIT / (PARTS[package] + ".zip")
    tmp = out.with_suffix(".part")
    folders = [RUNTIME / package] if package != "app" else [
        APP / "_internal", APP / "AniTTS Studio.exe", APP / "README.md",
        *(RUNTIME / part for part in ["bin","java","lib","libs","python","scripts","sensevoice"])]
    size = 0
    with zipfile.ZipFile(tmp, "w", allowZip64=True, compresslevel=1) as z:
        for folder in folders:
            if not folder.exists():
                raise FileNotFoundError(folder)
            print("Packing", folder.name, flush=True)
            for path in ([folder] if folder.is_file() else folder.rglob("*")):
                if "__pycache__" in path.parts or path.suffix in (".pyc",".log") or not path.is_file():
                    continue
                length = path.stat().st_size
                size += length
                # Avoid spending minutes recompressing multi-GB quantized weights.
                how = zipfile.ZIP_STORED if length > 80_000_000 else zipfile.ZIP_DEFLATED
                z.write(path, path.relative_to(APP).as_posix(), compress_type=how)
    tmp.replace(out)
    with out.open("rb") as f:
        digest = hashlib.file_digest(f, "sha256").hexdigest()
    meta = dict(file=out.name, size=size, digest=digest)
    (BUILD / f"{package}.json").write_text(json.dumps(meta))
    print(out.name, size, "bytes installed", flush=True)


if __name__ == "__main__":
    os.chdir(HOME)
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("step", choices=["gui", "setup", "all", *PARTS])
    step = parser.parse_args().step
    BUILD.mkdir(exist_ok=True)
    if step in ("gui", "all"):
        freeze()
    for part in PARTS:
        if step in (part, "all"):
            archive(part)
    if step in ("setup", "all"):
        manifest = {part: json.loads((BUILD / f"{part}.json").read_text()) for part in PARTS}
        (BUILD / "packages.json").write_text(json.dumps(manifest, indent=2))
        freeze(True)
