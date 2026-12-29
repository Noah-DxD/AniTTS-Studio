from concurrent.futures import ThreadPoolExecutor
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import tempfile
import uuid
import zipfile

import assess_audio
import irodori_render

ROOT = Path(__file__).resolve().parent
MODEL = ROOT / "model-int8.json"
PACKAGE = "dev.animetts.benchmark."
TAKES = 16


class Stop(Exception):
    """A plain-language reason to stop. Everything finished so far is kept."""


class Paused(Exception):
    pass


def checkpoint():
    if Path(os.environ["STUDIO_PAUSE"]).exists():
        raise Paused()


def rows(path):
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line]


def save(path, value):
    part = path.with_name(path.name + ".part")
    part.write_text(json.dumps(value, ensure_ascii=False, indent=2), encoding="utf-8")
    part.replace(path)


def lines(path, values):
    path.write_text("".join(v + "\n" for v in values), encoding="utf-8", newline="\n")


def read_voice(folder, engine="irodori"):
    """Turn the app's voice export into the settings and reference that the recorder needs."""
    identity, meta = folder / "identity.json", folder / "voice.json"
    reference = folder / "reference.bin"
    if identity.exists() and reference.exists():
        if json.loads(identity.read_text(encoding="utf-8"))["backend"] != engine.upper():
            raise Stop("This folder was started with another engine. Use a new folder, so one voice never mixes two engines.")
        return json.loads(meta.read_text(encoding="utf-8"))["name"], identity, reference
    found = sorted(folder.glob("*.zip"))
    if len(found) != 1:
        raise Stop(f"Put exactly one exported voice (.zip) in {folder}. In AniTTS: Voices, then Export.")
    with zipfile.ZipFile(found[0]) as archive:
        names = set(archive.namelist())
        if not {"profile.json", "reference.audio"} <= names <= {"profile.json", "reference.audio", "picture", "conditioning.bin"}:
            raise Stop(f"{found[0].name} isn't a voice exported by AniTTS.")
        sizes = {i.filename: i.file_size for i in archive.infolist()}
        if sizes["profile.json"] > 1 << 20 or sizes["reference.audio"] > 256 << 20 or sizes.get("conditioning.bin", 0) > 100_000:
            raise Stop("This voice export is too large.")
        profile = json.loads(archive.read("profile.json"))
        audio = archive.read("reference.audio")
        tokens = archive.read("conditioning.bin") if "conditioning.bin" in names else None
    digest = hashlib.sha256(audio).hexdigest()
    if profile.get("format") != 1 or digest != profile["audioHash"]:
        raise Stop("This voice export is damaged. Export it again.")
    if engine == "fish" and tokens is None:
        # A standalone navigation voice can use a normalized WAV as its own identity.
        original, wav = folder / "original.audio", folder / "fish.wav"
        original.write_bytes(audio)
        subprocess.run(["ffmpeg", "-nostdin", "-v", "error", "-y", "-protocol_whitelist", "file",
                        "-format_whitelist", "wav,mp3,flac,ogg,mov,mp4,m4a,3gp,3g2,mj2,aac",
                        "-i", str(original), "-t", "60", "-vn", "-map_metadata", "-1", "-fflags", "+bitexact",
                        "-ar", "44100", "-ac", "1", "-c:a", "pcm_s16le", str(wav)], check=True)
        audio = wav.read_bytes()
        digest = hashlib.sha256(audio).hexdigest()
    settings = profile.get("settings", {})
    exported = folder / "voice-settings.json"
    if engine == "irodori":
        # A separate voice with its own identity. The Fish voice of the same speaker can stay installed beside it.
        value = irodori_identity(digest, profile["transcript"])
    elif exported.exists():  # From "Export settings for PC recordings": the library then belongs to that Studio voice.
        value = json.loads(exported.read_text(encoding="utf-8-sig"))
        value = value.get("identity", value)
        if value["audioHash"] != digest or value["transcript"] != profile["transcript"]:
            raise Stop("voice-settings.json belongs to another voice.")
    else:
        pack = json.loads(MODEL.read_text(encoding="utf-8"))
        value = dict(profileId=str(uuid.uuid5(uuid.NAMESPACE_OID, digest + profile["transcript"])),
                     audioHash=digest, transcript=profile["transcript"], backend="FISH",
                     modelRevision=pack["revision"], synthesisConfig=synthesis_key(), language="ja-JP",
                     speed=100, pitch=100, sampleRate=44100,
                     temperature=min(1.5, max(.1, settings.get("temperature", .8))),
                     topP=min(1, max(.1, settings.get("topP", .8))),
                     profileSettings=json.dumps(settings, separators=(",", ":")))
    reference.write_bytes(audio if engine == "irodori" else tokens or audio)
    save(meta, {"name": profile["name"]})
    save(identity, value)
    return profile["name"], identity, reference


def irodori_identity(digest, transcript):
    made = dict(irodori_render.SETTINGS, code=irodori_render.CODE, codec=irodori_render.CODEC)
    return dict(profileId=str(uuid.uuid5(uuid.NAMESPACE_OID, digest + transcript + "IRODORI")),
                audioHash=digest, transcript=transcript, backend="IRODORI", modelRevision=irodori_render.MODEL,
                synthesisConfig=irodori_render.CONFIG, language="ja-JP", speed=100, pitch=100, sampleRate=44100,
                temperature=1.0, topP=1.0,  # Irodori has neither setting. The format needs a value.
                profileSettings=json.dumps(made, separators=(",", ":")))


_COMPASS = {"北東": "ほくとう", "北西": "ほくせい", "南東": "なんとう", "南西": "なんせい",
            "北": "きた", "南": "みなみ", "東": "ひがし", "西": "にし"}


# Other wordings use words with two readings, such as 通って (とおって or かよって). Google Maps' own sentences have none of these.
_KANA = {"の方": "のほう", "約 ": "やく ", "に入": "にはい", "に行": "にい", "を行": "をい", "ぐ行": "ぐい", "って行": "ってい", "ル行": "ルい",
         "ロ行": "ロい", "通": "とお", "使って": "つかって", "着い": "つい", "着く": "つく", "沿って": "そって", "抜け": "ぬけ"}


def irodori_reading(text, take):
    """How to say an instruction. Only the prompt changes, never the instruction itself.

    Irodori slurs digits and the を after 車線 most often, so every new take spells more of it out.
    """
    out = re.sub(r"([1-9]) つ目", lambda m: ("ひとつ", "ふたつ", "みっつ", "よっつ", "いつつ", "むっつ", "ななつ", "やっつ", "ここのつ")[int(m[1]) - 1] + "め", text)
    # Maps writes some distances as 800 m 先 or 1.5キロ, without the usual spaces.
    out = re.sub(r"(?<=[0-9])キロ", " キロ", re.sub(r"(?<=[0-9]) ?m ?(?=先|進みます)", " メートル", out))
    out = re.sub(r"([0-9])\.([0-9]) キロ", lambda m: f"{assess_audio._DIGITS[int(m[1])]}点{assess_audio._DIGITS[int(m[2])]}キロメートル",
                 out.replace("1.5 キロ", "いってん、ごキロ") if take % 3 != 1 else out)
    out = re.sub(r"(?<![0-9.])([1-9][0-9]{0,3}) ?(?=メートル|キロ|車線|番目)", assess_audio._counter, out).replace("U ターン", "ユーターン")
    if take % 3 != 1:
        out = re.sub("^(" + "|".join(_COMPASS) + ")に", lambda m: _COMPASS[m[1]] + "に", out)
        out = out.replace("車線を", "車線を、") if take % 3 == 2 else out.replace("車線を", "しゃせんを ")
    for word, kana in _KANA.items():
        out = out.replace(word, kana)
    return out


def irodori_plan(profile, texts, take, reading=None):
    """The same text, take and reading always give the same seed and file name."""
    out = []
    for text in texts:
        spoken = reading(text) if reading else text
        name = f"irodori-v1/{profile}/{take}/{text}/{spoken}".encode()
        digest = hashlib.sha256(name).digest()
        out.append(dict(text=text, take=take, reading=spoken, seed=int.from_bytes(digest[:8], "big") >> 1,
                        file=digest.hex()[:24] + ".wav"))
    return out


def synthesis_key():
    return "s1mini-d4190d8-v1"


class Tools:
    """Entry points into the isolated Studio runtime."""

    def __init__(self, runtime, engine, root, pkg):
        global MODEL
        self.engine = engine
        self.lib = runtime / "lib"
        self.irodori_python = root / "python/python.exe"
        if pkg and engine=="irodori":
            irodori_render.configure(pkg)
        if pkg and engine=="fish":
            MODEL = root / "model-int8.json"
            if pkg["config"] != synthesis_key():
                raise Stop("This Fish package requires a newer pack compiler.")
        self.value = dict(java=str(runtime / "java/bin/java.exe"), model=str(root),
                          irodori=str(root), asr=str(runtime / "sensevoice"),
                          asr_python=str(runtime / "python/python.exe"), asr_libs=str(runtime / "libs"),
                          workers=1, threads=4)

    def run(self, name, *args):
        command = [self.value["java"], "-Dfile.encoding=UTF-8", "-Xmx2100m", "-cp", str(self.lib / "*"), PACKAGE + name, *map(str, args)]
        print("Checking the pack" if name == "ExtendVoicePack" else name, flush=True)
        if subprocess.run(command, cwd=ROOT).returncode:
            raise Stop("This step failed. Open the project log for details, then resume.")

    def record(self, identity, reference, work, texts, take, *args):
        self.run("VoiceBankKt", "--identity", identity, "--reference", reference, "--model", self.value["model"], "--manifest", MODEL,
                 "--work", work, "--input", texts, "--variants", 1, "--takes", 1, "--first-take", take,
                 "--workers", self.value["workers"], "--threads", self.value["threads"], *args)

    def render(self, reference, plan, raw):
        """Speak every planned row with Irodori. Finished files are reused after an interruption."""
        home, listing = Path(self.value["irodori"]), raw.with_name(raw.name + "-plan.jsonl")
        listing.write_text("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in plan), encoding="utf-8")
        sound = reference.with_name("reference.wav")  # Any format that the app accepted becomes a plain WAV
        if not sound.exists():
            part = sound.with_name("part-reference.wav")
            subprocess.run(["ffmpeg", "-nostdin", "-v", "error", "-y", "-protocol_whitelist", "file",
                            "-format_whitelist", "wav,mp3,flac,ogg,mov,mp4,m4a,3gp,3g2,mj2,aac",
                            "-i", str(reference), "-t", "60", "-map_metadata", "-1", "-ac", "1",
                            "-c:a", "pcm_s16le", str(part)], check=True)
            part.replace(sound)
        log = raw.with_name(raw.name + ".log")
        with log.open("w", encoding="utf-8") as errors:
            if subprocess.run([str(self.irodori_python), "-X", "utf8", "-u", "-B", str(ROOT / "irodori_render.py"), str(home),
                               str(sound), str(listing), str(raw)], cwd=ROOT, stderr=errors).returncode:
                raise Stop(f"Irodori stopped early. See {log}")
        checkpoint()

    def stage(self, identity, reference, work, plan, run):
        """Render, convert to the library's rate and prepare the review files. Returns the manifest and its WAV folder."""
        source = run / "source"
        if not (source / "recordings.jsonl").exists():
            shutil.rmtree(source, ignore_errors=True)
            self.render(reference, plan, run / "raw")
            (run / "native").mkdir(exist_ok=True)

            def convert(row):
                part = run / "native" / ("part-" + row["file"])
                subprocess.run(["ffmpeg", "-nostdin", "-v", "error", "-y", "-i", str(run / "raw" / row["file"]), "-map_metadata", "-1",
                                "-fflags", "+bitexact", "-ar", "44100", "-ac", "1", "-c:a", "pcm_s16le", str(part)], check=True)
                part.replace(run / "native" / row["file"])

            with ThreadPoolExecutor(os.cpu_count()) as pool:
                list(pool.map(convert, plan))
            rendered(run / "rendered.jsonl", plan)
            with tempfile.TemporaryDirectory(dir=run) as tmp:
                staged = Path(tmp) / "source"
                self.run("RenderedVoicePack", identity, run / "rendered.jsonl", work, staged)
                staged.replace(source)
        return source / "recordings.jsonl", source / "waves"

    def assess(self, manifest, waves, checks):
        """Transcribe every recording and compare it with its text. Returns the rows that match."""
        checkpoint()
        print("Checking compressed speech" if checks.name.startswith("decoded") else "Checking original speech", flush=True)
        if not checks.exists():
            part = checks.with_name(checks.name + ".part")
            start = "import sys,runpy;p=sys.argv.pop(1);p and sys.path.insert(0,p);runpy.run_path(sys.argv.pop(1),run_name='__main__')"
            listed = manifest.read_text(encoding="utf-8").splitlines()
            count = max(1, min((os.cpu_count() or 4) // 4, len(listed) // 25))
            log = checks.with_suffix(".log")
            with tempfile.TemporaryDirectory(dir=checks.parent) as temp, log.open("w", encoding="utf-8") as errors:
                shares = [(Path(temp) / f"{n}.jsonl", Path(temp) / f"{n}-checks.jsonl") for n in range(count)]
                jobs = []
                for n, (share, result) in enumerate(shares):
                    share.write_text("".join(line + "\n" for line in listed[n::count]), encoding="utf-8")
                    jobs.append(subprocess.Popen(
                        [self.value["asr_python"], "-X", "utf8", "-c", start, self.value["asr_libs"] or "",
                         str(ROOT / "assess_audio.py"), "--asr", self.value["asr"], "--bank", str(share),
                         "--results", str(waves), "--checks", str(result)], cwd=ROOT, stdout=subprocess.DEVNULL, stderr=errors))
                codes = [job.wait() for job in jobs]
                if any(c not in (0, 1) for c in codes) or not all(result.is_file() for _, result in shares):
                    raise Stop(f"The speech checker failed. See {log}")
                part.write_text("".join(result.read_text(encoding="utf-8") for _, result in shares), encoding="utf-8")
            part.replace(checks)
        entries = rows(manifest)
        wanted = {r["key"]: r for r in entries}
        found = rows(checks)
        if len(wanted) != len(entries) or len(found) != len(wanted) or {r["key"] for r in found} != wanted.keys() or any(
                r["key"] not in wanted or any(r[k] != wanted[r["key"]][k] for k in ("sentence", "sha256")) for r in found):
            raise Stop(f"{checks} doesn't belong to these recordings.")
        return [wanted[r["key"]] | r for r in found if r["passed"] is True]


def rendered(path, plan):
    path.write_text("".join(json.dumps(dict(text=r["text"], take=r["take"], reading=r["reading"], file="native/" + r["file"]),
                                       ensure_ascii=False) + "\n" for r in plan), encoding="utf-8")


def one_take(tools, folder, identity, reference, batch, texts, take):
    """Record one take of every text, keep those that pass before and after compression."""
    run = batch / f"take-{take}"
    done = run / "done.json"
    if not done.exists():
        run.mkdir(exist_ok=True)
        lines(run / "input.txt", texts)
        print(f"\nRecording {len(texts)} instructions, take {take}", flush=True)
        plan = None
        if tools.engine == "irodori":
            plan = irodori_plan(json.loads(identity.read_text(encoding="utf-8"))["profileId"], texts, take,
                                lambda text: irodori_reading(text, take))
            manifest, waves = tools.stage(identity, reference, folder / "recordings", plan, run)
        else:
            manifest, waves = run / "source.anv.jsonl", run / "waves"
            if not manifest.exists():
                tools.record(identity, reference, folder / "recordings", run / "input.txt", take, "--stage-only", "true",
                             "--waves", waves, "--output", run / "source.anv")
        good = tools.assess(manifest, waves, run / "source-checks.jsonl") if rows(manifest) else []
        for attempt in range(1, 6):
            if not good:
                break
            pack = run / f"pack-{attempt}"
            pack.mkdir(exist_ok=True)
            lines(pack / "input.txt", [r["source"] for r in good])
            (pack / "accepted.jsonl").write_text("".join(json.dumps(r) + "\n" for r in good), encoding="utf-8")
            if not (pack / "voice.anv").exists() and plan:
                keep = {r["source"] for r in good}
                rendered(run / f"rendered-{attempt}.jsonl", [r for r in plan if r["text"] in keep])
                tools.run("RenderedVoicePack", identity, run / f"rendered-{attempt}.jsonl", folder / "recordings",
                          pack / "voice.anv", pack / "accepted.jsonl")
            elif not (pack / "voice.anv").exists():
                tools.record(identity, reference, folder / "recordings", pack / "input.txt", take, "--pack-only", "true",
                             "--checks", pack / "accepted.jsonl", "--opus", "true", "--output", pack / "voice.anv")
            if not (pack / "decoded/decoded.jsonl").exists():
                shutil.rmtree(pack / "decoded", ignore_errors=True)
                with tempfile.TemporaryDirectory(dir=pack) as temp:
                    staged = Path(temp) / "decoded"
                    tools.run("OpusReview", identity, pack / "voice.anv", staged)
                    staged.replace(pack / "decoded")
            heard = tools.assess(pack / "decoded/decoded.jsonl", pack / "decoded", pack / "decoded-checks.jsonl")
            kept = {r["source"] for r in heard}
            if len(heard) == len(good):
                save(done, {"pack": pack.name, "passed": sorted(kept)})
                return pack, kept
            good = [r for r in good if r["source"] in kept]
        save(done, {"pack": None, "passed": []})
    value = json.loads(done.read_text(encoding="utf-8"))
    return (run / value["pack"] if value["pack"] else None), set(value["passed"])
