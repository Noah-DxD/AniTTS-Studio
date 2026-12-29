"""Shared file formats for the desktop app and its isolated audio worker."""
import hashlib
import json
import re
import shutil
import uuid
import zipfile
from datetime import datetime
from pathlib import Path

COUNTS = {"Sample": 4, "Essential": 250, "Standard": 2000, "Complete": 4788}
VARIETY = {"Simple": 1, "Varied": 3, "Rich": 5}
LIMIT = 192
SAMPLE = [0, 3, 5, 15]


def read(path, default=None):
    if not path.exists():
        return default
    return json.loads(path.read_text(encoding="utf-8"))


def write(path, data):
    tmp = path.with_suffix(path.suffix + ".part")
    tmp.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
    tmp.replace(path)


def sha(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def from_sample(destination, name, transcript, audio):
    """Make a project input from a local recording and a verbatim transcript."""
    name, transcript = name.strip(), transcript.strip()
    if not name or not transcript or len(name)>80 or len(transcript)>2000:
        raise ValueError("Provide a voice name and the exact words in the sample.")
    if audio.suffix.lower() not in (".wav",".mp3",".flac",".m4a",".ogg") or not 1 <= audio.stat().st_size <= 256 << 20:
        raise ValueError("Choose a short WAV, MP3, FLAC, M4A or OGG voice recording.")
    record = dict(format=1,name=name,transcript=transcript,audioHash=sha(audio),settings={})
    with zipfile.ZipFile(destination, "x") as archive:
        archive.writestr("profile.json", json.dumps(record))
        archive.write(audio, "reference.audio")


def profile(path):
    """Read only fixed members. Never extract paths from a voice archive."""
    with zipfile.ZipFile(path) as z:
        names = set(z.namelist())
        limits = {"profile.json": 1 << 20, "reference.audio": 256 << 20, "conditioning.bin": 100000, "picture": 32 << 20}
        if len(names) != len(z.infolist()) or not {"profile.json", "reference.audio"} <= names <= limits.keys():
            raise ValueError("Choose a voice ZIP exported by AniTTS Studio on Android.")
        if any(not 0 < z.getinfo(n).file_size <= limits[n] for n in names):
            raise ValueError("An archive entry is empty or too large.")
        info = json.loads(z.read("profile.json"))
        if not isinstance(info, dict) or info.get("format") != 1 or any(
                not isinstance(info.get(k), str) or not info[k].strip() for k in ("name", "transcript")):
            raise ValueError("This voice needs a name and a reference transcript.")
        with z.open("reference.audio") as stream:
            if hashlib.file_digest(stream, "sha256").hexdigest() != info.get("audioHash"):
                raise ValueError("The reference audio does not match the voice profile.")
        return info["name"]


def read_custom(path):
    if path.stat().st_size > 2 << 20:
        raise ValueError("Use a smaller instruction list.")
    cues = list(dict.fromkeys(t for t in path.read_text(encoding="utf-8-sig").splitlines()
                             if t.strip() and not t.startswith("#")))
    if not 1 <= len(cues) <= 5000 or any(len(t) > 250 or re.search(r'[\x00-\x1f]', t) for t in cues):
        raise ValueError("Use 1–5,000 plain instructions up to 250 characters each, one per line.")
    return cues


def create(parent, source, engine, device, cues, preset, variety, benchmark=False, *,
           engine_version=None, language="ja-JP", pack_revision=1):
    from versions import DEFAULTS, number, LANGUAGE
    if language != LANGUAGE:
        raise ValueError("This worker requires the Japanese language pack.")
    if engine not in ("irodori", "fish") or device not in ("cuda", "cpu") or (engine == "fish" and device != "cpu"):
        raise ValueError("Unsupported engine or device.")
    if not cues or variety not in VARIETY or len(set(cues)) != len(cues):
        raise ValueError("Check the instructions and variety.")
    engine_version = engine_version or DEFAULTS[engine]
    number(engine_version)
    name = profile(source)
    folder = parent / (datetime.now().strftime("%y%m%d-%H%M%S-") + uuid.uuid4().hex[:6])
    folder.mkdir(parents=True)
    shutil.copyfile(source, folder / "voice.zip")
    config = dict(name=name, engine=engine, device=device, preset=preset, variety=variety,
                  instructions=cues, profile=sha(folder / "voice.zip"), benchmark=benchmark,
                  engineVersion=engine_version, language=language, packRevision=pack_revision)
    write(folder / "job.json", config)
    return folder


def variants(uses, variety):
    selected, seen = [], {}
    for u in uses:
        source, sentence = u["source"], u["sentence"]
        group = seen.setdefault(source, {source})
        if len(group) < VARIETY[variety] and sentence not in group:
            group.add(sentence)
            selected.append(u)
    return selected


def exportable(clips, decisions, uses):
    allowed = [r for r in clips if decisions.get(r["key"]) == "approved"]
    base = [r for r in allowed if r["group"] == "base"]
    originals = {r["source"] for r in base}
    extra = {r["source"]: r for r in allowed if r["group"] == "extra"}
    mappings = [u for u in uses if u["source"] in originals and u["sentence"] in extra]
    return base, [extra[t] for t in dict.fromkeys(u["sentence"] for u in mappings)], mappings
