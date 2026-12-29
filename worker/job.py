"""Run one private Studio project in the bundled Python environment."""
from pathlib import Path
import json
import os
import subprocess
import sys
import tempfile
import time

import audio
from versions import LANGUAGE, pinned, location, compatible, DEFAULTS
from project import LIMIT, VARIETY, exportable, profile, read, sha, variants, write

RUNTIME = Path(__file__).resolve().parents[1]


def listing(path, items):
    audio.lines(path, (json.dumps(row, ensure_ascii=False) for row in items))


def prepare(folder, tools, cfg):
    tag = sha(folder / "job.json")
    zipfile = folder / "voice.zip"
    if sha(zipfile) != cfg["profile"]:
        raise audio.Stop("The original profile has changed. Start a new project.")
    plan = folder / "plan.json"
    if not plan.exists():
        profile(zipfile)
        uses = []
        if VARIETY[cfg["variety"]] > 1:
            inp, out = folder / "common.jsonl", folder / "wordings.jsonl"
            listing(inp, (dict(source=s) for s in cfg["instructions"][:LIMIT]))
            tools.run("ExtendVoicePack", "wordings", inp, out)
            uses = variants(audio.rows(out), cfg["variety"])
        write(plan, dict(tag=tag, uses=uses))
    saved = read(plan)
    if saved["tag"] != tag:
        raise audio.Stop("This project's settings changed. Start a new project.")
    return saved["uses"]


def generate(folder, tools, cfg, uses, identity, reference):
    state_file = folder / "results.json"
    state = read(state_file, dict(clips=[], take=0, seconds=0))
    decisions = read(folder / "decisions.json", {})
    kept = [c for c in state["clips"] if decisions.get(c["key"]) != "flagged"]
    groups = {"base": cfg["instructions"], "extra": list(dict.fromkeys(u["sentence"] for u in uses))}
    total = sum(map(len, groups.values()))
    state["total"] = total
    if state.get("active"):
        # A partial round must resume with exactly the same ordered inputs.
        if state["active"]["decisions"] != decisions:
            raise audio.Stop("Restore your original review decisions before continuing.")
    else:
        if len(kept) == total:
            return
        if state["take"] >= audio.TAKES:
            raise audio.Stop("All 16 attempts are used. You can still export approved clips.")
        state["clips"] = kept
        state["active"] = dict(decisions=decisions, last=min(audio.TAKES, state["take"] + 3))
        write(state_file, state)
    active = state["active"]
    while state["take"] < active["last"] and len(state["clips"]) < total:
        take = state["take"] + 1
        for group, texts in groups.items():
            present = {c["source"] for c in state["clips"] if c["group"] == group}
            size = 128 if tools.engine == "irodori" else 8
            for i in range(0, len(texts), size):
                if f"{group}-{i}-{take}" in active.get("done", []):
                    continue
                todo = [t for t in texts[i:i+size] if t not in present]
                if not todo:
                    continue
                audio.checkpoint()
                chunk = folder / f"{group}-{i // size:03d}"
                chunk.mkdir(exist_ok=True)
                print(f"@progress {len(state['clips'])} {total} {take} {len(todo)}", flush=True)
                started = time.monotonic()
                pack, passed = audio.one_take(tools, folder, identity, reference, chunk, todo, take)
                state["seconds"] += time.monotonic() - started
                if pack:
                    records = audio.rows(pack / "decoded/decoded.jsonl")
                    if {r["source"] for r in records} != passed or not passed.issubset(todo):
                        raise audio.Stop("The completed batch differs from the requested recordings.")
                    for r in records:
                        state["clips"].append(dict(key=r["key"], source=r["source"], group=group, take=take,
                                                   pack=pack.relative_to(folder).as_posix(), pcm=r["sha256"]))
                # Store failed attempts too. Otherwise resume could change a chunk's manifest.
                active.setdefault("done", []).append(f"{group}-{i}-{take}")
                write(state_file, state)
        state["take"] = take
        write(state_file, state)
    state.pop("active")
    write(state_file, state)
    print(f"@progress {len(state['clips'])} {total} {state['take']} 0")
    print(f"{len(state['clips'])} verified recordings ready for review.")


def export(folder, tools, uses, identity):
    state = read(folder / "results.json")
    decisions = read(folder / "decisions.json", {})
    base, extras, mapping = exportable(state["clips"], decisions, uses)
    if not base:
        raise audio.Stop("Listen to and approve at least one original instruction.")
    with tempfile.TemporaryDirectory(dir=folder) as temp:
        tmp = Path(temp)

        def combine(name, clips):
            # A complete Fish library can have hundreds of batches, exceeding
            # CreateProcess's command length. Merge in bounded groups.
            groups = {}
            for r in clips:
                groups.setdefault(folder / r["pack"] / "voice.anv", []).append(r["key"])
            level = 0
            while True:
                merged = {}
                paths = list(groups)
                for i in range(0, len(paths), 48):
                    packs = paths[i:i + 48]
                    keys = [key for path in packs for key in groups[path]]
                    approved = tmp / f"{name}-{level}-{i}.json"
                    write(approved, keys)
                    out = approved.with_suffix(".anv")
                    tools.run("CombineVoicePacks", identity, out, "--approved", approved, *packs)
                    merged[out] = keys
                if len(merged) == 1:
                    return next(iter(merged))
                groups = merged
                level += 1

        result = combine("base", base)
        if extras:
            extra = combine("extras", extras)
            listing(tmp / "uses.jsonl", mapping)
            write(tmp / "files.json", [str(extra)])
            merged = tmp / "merged.anv"
            tools.run("ExtendVoicePack", "reword", result, merged, tmp / "uses.jsonl", tmp / "files.json")
            result = merged
        tools.run("ExtendVoicePack", "index", result, tmp / "index.jsonl", identity)
        index = audio.rows(tmp / "index.jsonl")
        extra_keys = {c["source"]: c["key"] for c in extras}
        expected = {(c["source"], c["key"]) for c in base}
        expected.update((row["source"], extra_keys[row["sentence"]]) for row in mapping)
        if {(r["source"], r["key"]) for r in index} != expected or len(index) != len(expected):
            raise audio.Stop("Export readback failed. Previous files are unchanged.")
        result.replace(folder / "voice.anv")
        write(folder / "export.json", dict(instructions=len(base), recordings=len(index), sha256=sha(folder / "voice.anv")))
        print(f"Verified {len(base)} instructions and {len(index)} recordings.")


def main():
    folder = Path(sys.argv[1]).resolve()
    cfg = read(folder / "job.json")
    os.environ["PATH"] = str(RUNTIME / "bin") + os.pathsep + os.environ["PATH"]
    os.environ["ANITTS_DEVICE"] = cfg["device"]
    os.environ["STUDIO_PAUSE"] = str(folder / "pause")
    os.environ["PYTHONIOENCODING"] = "utf-8"
    if cfg.get("language", LANGUAGE) != LANGUAGE:
        raise audio.Stop("This project requires another language pack.")
    engine, version = cfg["engine"], pinned(cfg)
    root = location(RUNTIME,engine,version)
    pkg = read(root / "installed.json")
    if pkg:
        if (pkg["engine"],pkg["version"])!=(engine,version) or not compatible(pkg) or cfg["device"] not in pkg["devices"]:
            raise audio.Stop("This engine version is incompatible with the project.")
    elif version != DEFAULTS[engine] or not root.is_dir():
        raise audio.Stop(f"Install {engine} {version} to resume this project.")
    tools = audio.Tools(RUNTIME,engine,root,pkg)
    uses = prepare(folder, tools, cfg)
    _, identity, reference = audio.read_voice(folder, cfg["engine"])
    if sys.argv[2] == "export":
        export(folder, tools, uses, identity)
    elif sys.argv[2] == "generate":
        generate(folder, tools, cfg, uses, identity, reference)
    else:
        raise audio.Stop("Unknown action")


if __name__ == "__main__":
    try:
        main()
    except audio.Paused:
        print("Paused. Completed recordings have been saved.")
        sys.exit(10)
    except (audio.Stop, OSError, subprocess.SubprocessError, ValueError) as exc:
        print("Studio stopped.", str(exc), file=sys.stderr)
        sys.exit(1)
