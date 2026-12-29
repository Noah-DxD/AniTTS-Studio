"""Produce the release inventory from the tested offline archives. Does not publish anything."""
from pathlib import Path
from prerequisites import SOURCES
import argparse
import hashlib
import json
import shutil
import zipfile

HOME = Path(__file__).resolve().parent
KIT = HOME / "release" / "Offline setup 0.3.0"
OUT = HOME / "release" / "v0.3.0"
BUILD = HOME / "build"
TAG = "v0.3.0"


def dump(path, obj):
    path.write_text(json.dumps(obj, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")


def split(path, name):
    parts = []
    with path.open("rb") as stream:
        while block := stream.read(96 << 20):
            filename = f"{name}.{len(parts)+1:03}"
            (OUT / filename).write_bytes(block)
            parts.append(dict(asset=filename, size=len(block), sha256=hashlib.sha256(block).hexdigest()))
    with zipfile.ZipFile(path) as z:
        size = sum(f.file_size for f in z.infolist())
    return dict(tag=TAG, parts=parts, unpacked=size)


def local(name):
    meta = json.loads((BUILD / f"{name}.json").read_text())
    path = KIT / meta["file"]
    with path.open("rb") as stream:
        assert hashlib.file_digest(stream, "sha256").hexdigest() == meta["digest"]
    return dict(name=path.name, size=path.stat().st_size, sha256=meta["digest"], unpacked=meta["size"])


def hf(item, output, path):
    return dict(path=output, url="https://huggingface.co/"+path, size=item["bytes"], sha256=item["sha256"])


def engines():
    common = dict(minStudio="0.3.0", languages=["ja-JP"], api=1)
    fish = json.loads((HOME / "worker/model-int8.json").read_text())
    f = dict(common, engine="fish", version="1.0.0", label="Fish S1 Mini", devices=["cpu"],
             offline=local("fish"), revision=fish["revision"], config="s1mini-d4190d8-v1",
             files=[hf(item, item["name"], f"{fish['repo']}/resolve/{fish['revision']}/{fish['path']}/{item['name']}")
                    for item in fish["files"]])
    ir = dict(common, engine="irodori", version="5.0.0", label="Irodori v5 Small", devices=["cpu","cuda"],
              vramMiB=7900, offline=local("irodori"), files=[], config="irodori-v5-small-rf40-fp32-v1")
    python = BUILD / "Irodori-beta.zip"
    with zipfile.ZipFile(KIT / ir["offline"]["name"]) as source, zipfile.ZipFile(
            python, "w", compression=zipfile.ZIP_DEFLATED, compresslevel=1) as dest:
        for zi in source.infolist():
            assert zi.filename.startswith("runtime/irodori/")
            filename = zi.filename[len("runtime/irodori/"):]
            if filename.startswith("python/Lib/site-packages/") and filename.split("/")[3] in (
                    "torch", "torchgen", "functorch", "torch-2.10.0+cu128.dist-info"):
                continue
            if filename.startswith("hf/hub/") and "/snapshots/" in filename:
                _, _, repo, _, revision, file = filename.split("/", 5)
                repo = repo.removeprefix("models--").replace("--","/")
                with source.open(zi) as stream:
                    digest = hashlib.file_digest(stream, "sha256").hexdigest()
                ir["files"].append(hf(dict(bytes=zi.file_size, sha256=digest),filename,
                                      f"{repo}/resolve/{revision}/{file}"))
                if file=="model.safetensors":
                    ir["revision"] = revision
                elif file=="weights.pth":
                    ir["codec"] = revision
            else:
                if filename=="revision":
                    ir["code"] = source.read(zi).decode().strip()
                with source.open(zi) as src, dest.open(filename, "w") as out:
                    shutil.copyfileobj(src, out, length=1 << 20)
    ir["archive"] = split(python, "Irodori-5.0.0.zip")
    ir["archive"]["external"] = ["torch"]
    ir["installed"] = ir["archive"]["unpacked"] + SOURCES["torch"][4] + sum(e["size"] for e in ir["files"])
    for item in (ir,f):
        print(item["label"],item["revision"],len(item["files"]),flush=True)
    dump(HOME / "assets/engines-v3.json", dict(schema=1, packages=[ir,f]))


if __name__=="__main__":
    cli=argparse.ArgumentParser(description=__doc__)
    cli.add_argument("component",choices=["engines","app"])
    OUT.mkdir(exist_ok=True,parents=True)
    if cli.parse_args().component=="engines":
        engines()
    else:
        offline = local("app")
        core = BUILD / "Studio-core.zip"
        with zipfile.ZipFile(KIT / "Studio.zip") as source, zipfile.ZipFile(
                core, "w", compression=zipfile.ZIP_DEFLATED, compresslevel=1) as dest:
            for info in source.infolist():
                if not info.filename.startswith(("runtime/java/", "runtime/bin/")):
                    with source.open(info) as src, dest.open(info.filename, "w") as out:
                        shutil.copyfileobj(src, out, length=1 << 20)
        archive = split(core, "Studio-0.3.0.zip")
        archive["external"] = ["java", "ffmpeg"]
        installed = archive["unpacked"] + sum(SOURCES[k][4] for k in archive["external"])
        dump(BUILD / "base.json", dict(offline=offline, archive=archive, installed=installed))
