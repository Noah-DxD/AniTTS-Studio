"""Produce the release inventory from the tested offline archives. Does not publish anything."""
from pathlib import Path
import argparse
import hashlib
import json
import shutil
import zipfile

HOME = Path(__file__).resolve().parent
KIT = HOME / "release" / "Offline setup"
OUT = HOME / "release" / "v0.2.0"
BUILD = HOME / "build"
TAG = "v0.2.0"


def dump(path, obj):
    path.write_text(json.dumps(obj, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")


def split(path, name):
    parts = []
    with path.open("rb") as stream:
        while block := stream.read(96 << 20):
            filename = f"{name}.{len(parts)+1:03}"
            (OUT / filename).write_bytes(block)
            parts.append(dict(asset=filename, size=len(block), sha256=hashlib.sha256(block).hexdigest()))
    return dict(tag=TAG, parts=parts)


def local(name):
    meta = json.loads((BUILD / f"{name}.json").read_text())
    path = KIT / meta["file"]
    with path.open("rb") as stream:
        assert hashlib.file_digest(stream, "sha256").hexdigest() == meta["digest"]
    return dict(name=path.name, size=path.stat().st_size, sha256=meta["digest"], unpacked=meta["size"])


def hf(item, output, path):
    return dict(path=output, url="https://huggingface.co/"+path, size=item["bytes"], sha256=item["sha256"])


def engines():
    common = dict(minStudio="0.2.0", languages=["ja-JP"], api=1)
    fish = json.loads((HOME / "worker/model-int8.json").read_text())
    f = dict(common, engine="fish", version="1.0.0", label="Fish S1 Mini", devices=["cpu"],
             offline=local("fish"), revision=fish["revision"], config="s1mini-d4190d8-v1",
             files=[hf(item, item["name"], f"{fish['repo']}/resolve/{fish['revision']}/{fish['path']}/{item['name']}")
                    for item in fish["files"]])
    ir = dict(common, engine="irodori", version="5.0.0", label="Irodori v5 Small", devices=["cpu","cuda"],
              vramMiB=7900, offline=local("irodori"), files=[], config="irodori-v5-small-rf40-fp32-v1")
    python = BUILD / "Irodori-runtime.zip"
    with zipfile.ZipFile(KIT / ir["offline"]["name"]) as source, zipfile.ZipFile(
            python, "w", compression=zipfile.ZIP_DEFLATED, compresslevel=1) as dest:
        for zi in source.infolist():
            assert zi.filename.startswith("runtime/irodori/")
            filename = zi.filename[len("runtime/irodori/"):]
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
    for item in (ir,f):
        print(item["label"],item["revision"],len(item["files"]),flush=True)
    dump(HOME / "assets/engines.json", dict(schema=1, packages=[ir,f]))


if __name__=="__main__":
    cli=argparse.ArgumentParser(description=__doc__)
    cli.add_argument("component",choices=["engines","app"])
    OUT.mkdir(exist_ok=True,parents=True)
    if cli.parse_args().component=="engines":
        engines()
    else:
        dump(BUILD / "base.json", dict(offline=local("app"), archive=split(KIT / "Studio.zip", "Studio-0.2.0.zip")))
