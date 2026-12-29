"""Known upstream binaries. Neither the catalog nor a redirect can change their digests."""
from pathlib import Path
import shutil
import zipfile

# name, URL, compressed size, SHA-256, installed size, prefix, destination
SOURCES = {
    "java": ("Temurin 17", "https://github.com/adoptium/temurin17-binaries/releases/download/jdk-17.0.21.1%2B2/OpenJDK17U-jre_x64_windows_hotspot_17.0.21.1_2.zip",
             43874958, "739d8f2fd286dc2736d55cc8c9260980baefd275ad48cda242335bb0f08e0795",
             131140890, "jdk-17.0.21.1+2-jre/", "runtime/java"),
    "ffmpeg": ("FFmpeg 9.1", "https://github.com/GyanD/codexffmpeg/releases/download/9.1/ffmpeg-9.1-essentials_build.zip",
               119467219, "b9bbbb3acece000cbeec994f856649354e52c773807841e78908374b24d658fd",
               110590976 + 35147 + 43002, "ffmpeg-9.1-essentials_build/", "runtime"),
    "torch": ("PyTorch 2.10.0 + CUDA 12.8", "https://download-r2.pytorch.org/whl/cu128/torch-2.10.0%2Bcu128-cp312-cp312-win_amd64.whl",
              2867409626, "fbde8f6a9ec8c76979a0d14df21c10b9e5cab6f0d106a73ca73e2179bc597cae",
              4526302323, "", "python/Lib/site-packages")
}


def external(key):
    title, url, size, digest, unpacked, _, _ = SOURCES[key]
    return dict(path=title, url=url, size=size, sha256=digest, unpacked=unpacked)


def extract(key, archive, target, check):
    _, _, _, _, expected, prefix, folder = SOURCES[key]
    count = 0
    with zipfile.ZipFile(archive) as z:
        for info in z.infolist():
            check()
            if info.is_dir():
                continue
            if not info.filename.startswith(prefix):
                raise ValueError("Unexpected upstream archive layout")
            name = info.filename[len(prefix):]
            if not name or Path(name).anchor or ".." in name.split("/") or "\\" in name or ":" in name:
                raise ValueError("Unexpected upstream archive path")
            if key == "ffmpeg":
                if name in ("LICENSE", "README.txt"):
                    name = "bin/FFmpeg-" + name
                elif name != "bin/ffmpeg.exe":
                    continue
            out = target / folder / name
            out.parent.mkdir(parents=True, exist_ok=True)
            with z.open(info) as src, out.open("xb") as dst:
                while data := src.read(4 << 20):
                    check()
                    dst.write(data)
                    count += len(data)
    if count != expected:
        raise ValueError("Incomplete installation of " + key)


def requirements(pkg, kit, cache):
    offline = pkg["offline"]
    if kit and (kit / offline["name"]).is_file():
        return offline["unpacked"], 0, 0
    archive = pkg.get("archive", {})
    parts = archive.get("parts", [])
    others = [external(k) for k in archive.get("external", [])]
    download = 0
    for spec in parts + others + pkg.get("files", []):
        path = cache / spec["sha256"]
        if not path.is_file() or path.stat().st_size != spec["size"]:
            download += spec["size"]
    return pkg.get("installed", offline["unpacked"]), download, sum(p["size"] for p in parts)


def check_space(packages, dest, kit, cache):
    cache.mkdir(parents=True, exist_ok=True)
    sizes = [requirements(p, kit, cache) for p in packages]
    app = sum(s[0] for s in sizes)
    scratch = sum(s[1] for s in sizes) + max(s[2] for s in sizes)
    if dest.stat().st_dev == cache.stat().st_dev:
        app += scratch
        scratch = 0
    for folder, need in ((dest, app), (cache, scratch)):
        if need and shutil.disk_usage(folder).free < need + (256 << 20):
            raise ValueError(f"Allow {(need + (256 << 20))/1e9:.2f} GB free on {folder.drive} for installation and temporary files.")
