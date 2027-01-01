"""Build Studio, the local offline kit and the public installer."""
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
APP = HOME / "release" / "AniTTS Studio 0.3.0"
KIT = HOME / "release" / "Offline setup 0.3.0"
BUILD = HOME / "build"
PARTS = {"fish": "Fish", "irodori": "Irodori", "app": "Studio"}
RUNTIME = APP / "runtime"


def bundled_assets():
    # Keep the 0.2 catalog at its published URL, outside new Windows packages.
    assets = HOME / "assets"
    return [(assets / name, "assets") for name in (
        "engines-v3.json", "ja-JP.json", "instructions.txt"
    )] + [(assets / "licenses", "assets/licenses")]


def freeze(installer=False):
    from PySide6.QtWidgets import QApplication
    from design import symbol
    app = QApplication.instance() or QApplication([])
    icon = BUILD / "studio.ico"
    if not symbol("logo").pixmap(72,72).save(str(icon)):
        raise RuntimeError("Unable to write the icon.")
    name = "AniTTS Studio Setup" if installer else "AniTTS Studio"
    data = []
    for source, destination in bundled_assets():
        data.extend(["--add-data", f"{source}{os.pathsep}{destination}"])
    for doc in ("NOTICE", "THIRD_PARTY_NOTICES.md"):
        data.extend(["--add-data", f"{HOME / doc}{os.pathsep}."])
    if installer:
        data.extend(["--add-data", f"{BUILD / 'base.json'}{os.pathsep}."])
    subprocess.run([sys.executable, "-m", "PyInstaller", "--noconfirm", "--windowed",
                    "--onefile" if installer else "--onedir", "--noupx", "--name", name,
                    "--icon", str(icon), "--specpath", "build", "--distpath", "build/frozen",
                    "--workpath", "build/pyinstaller", "--log-level", "WARN",
                    *data,
                    str(HOME / ("setup_app.py" if installer else "studio.py"))], check=True)
    if installer:
        KIT.mkdir(exist_ok=True, parents=True)
        shutil.copy2(BUILD / "frozen" / (name + ".exe"), KIT / (name + ".exe"))
        public = HOME / "release" / "v0.3.0"
        public.mkdir(parents=True,exist_ok=True)
        shutil.copy2(KIT/(name+".exe"),public/"AniTTS-Studio-Setup.exe")
        return
    shutil.copytree(BUILD / "frozen" / name, APP, dirs_exist_ok=True)
    scripts = RUNTIME / "scripts"
    scripts.mkdir(exist_ok=True, parents=True)
    for path in [*sorted((HOME / "worker").glob("*.py")), HOME / "worker/model-int8.json", HOME / "project.py", HOME / "versions.py"]:
        shutil.copy2(path, scripts / path.name)
    for doc in ("README.md", "LICENSE", "NOTICE", "THIRD_PARTY_NOTICES.md"):
        shutil.copy2(HOME / doc, APP / doc)


def archive(package):
    KIT.mkdir(exist_ok=True, parents=True)
    out = KIT / (PARTS[package] + ".zip")
    tmp = out.with_suffix(".part")
    folders = [RUNTIME / package] if package != "app" else [
        APP / "_internal", APP / "AniTTS Studio.exe", APP / "README.md", APP / "LICENSE", APP / "NOTICE", APP / "THIRD_PARTY_NOTICES.md",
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
    if step == "all":
        for engine in ("fish", "irodori"):
            archive(engine)
        subprocess.run([sys.executable,"publish_assets.py","engines"],check=True)
    if step in ("gui", "all"):
        freeze()
    for part in PARTS:
        if step == part or (step == "all" and part == "app"):
            archive(part)
    if step in ("setup","all"):
        subprocess.run([sys.executable,"publish_assets.py","app"],check=True)
        freeze(True)
