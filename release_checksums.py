"""Validate public asset names and digests before preparing a Studio release."""
from pathlib import Path
from project import read, sha
from publish_assets import BUILD, HOME, OUT, TAG


def prepare():
    base = read(BUILD / "base.json")
    catalog = read(HOME / "assets/engines-v3.json")
    archives = [base["archive"]] + [p["archive"] for p in catalog["packages"] if "archive" in p]
    if base["archive"]["tag"] != TAG:
        raise ValueError("Rebuild Studio and Setup for this tag")
    parts = {p["asset"]: p for a in archives if a["tag"] == TAG for p in a["parts"]}
    installer = "AniTTS-Studio-Setup.exe"
    manifest = OUT / "SHA256SUMS.txt"
    names = {p.name for p in OUT.iterdir() if p != manifest}
    if names != set(parts) | {installer}:
        raise ValueError("Unexpected or missing release files")
    checksums = []
    for name in sorted(names):
        path = OUT / name
        digest = sha(path)
        if name in parts:
            part = parts[name]
            if digest != part["sha256"] or path.stat().st_size != part["size"]:
                raise ValueError("Rebuild mismatched part " + name)
        checksums.append(f"{digest}  {name}")
    manifest.write_text("\n".join(checksums) + "\n", encoding="ascii", newline="\n")
    print("Verified", len(parts), "runtime parts and recorded the installer checksum.")


if __name__ == "__main__":
    prepare()
