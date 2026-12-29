"""Render a list of navigation recordings with Irodori-TTS v5 Small on CPU or CUDA.

Runs in Irodori's own Python environment, offline. The audio worker starts it:
  python irodori_render.py HOME REFERENCE.wav PLAN.jsonl OUTPUT
HOME holds repo/ (the official code) and hf/ (the official model files). Each plan row has "file", "reading" and "seed".
Finished files are kept, so the same command continues an interrupted run.
"""
import json
import os
from pathlib import Path
import sys
import time
import wave

SETTINGS = {"steps": 40, "precision": "fp32", "watermark": "silentcipher"}
CODE = "f3c7855777276a46fc8114034226fb2288b53424"
MODEL = "041d283300abd513046421c706165700e0b2c1dd"
CODEC = "2ad9673b0a5e8c81a387e50fe5a83b5d9af97444"
WATERMARK = "a1c4d021905e0dc5b24be5f68db5fc4dba410ee1"
BATCH = 4  # The fastest size that fits in 8 GB at full precision


CONFIG = "irodori-v5-small-rf40-fp32-v1"


def configure(pkg):
    global MODEL, CODE, CODEC, CONFIG
    MODEL, CODE, CODEC, CONFIG = pkg["revision"], pkg["code"], pkg["codec"], pkg["config"]


def main():
    home, reference, plan, output = (Path(a).resolve() for a in sys.argv[1:5])
    if (home/"installed.json").is_file():
        configure(json.loads((home/"installed.json").read_text(encoding="utf-8")))
    os.environ.update(HF_HOME=str(home / "hf"), HF_HUB_CACHE=str(home / "hf/hub"), HF_HUB_OFFLINE="1",
                      TRANSFORMERS_OFFLINE="1", HF_HUB_DISABLE_TELEMETRY="1",
                      WANDB_MODE="disabled", LOCALAPPDATA=str(output / "appdata"), TORCH_HOME=str(output / "torch"))
    commit = (home / "revision").read_text().strip()
    if commit != CODE:
        raise SystemExit(f"Irodori's code must be at {CODE}")
    sys.path.insert(0, str(home / "repo"))
    device = os.environ.get("ANITTS_DEVICE","cpu")
    if device == "cpu":
        os.environ["CUDA_VISIBLE_DEVICES"] = "-1"
    import torch
    if device == "cuda" and not torch.cuda.is_available():
        raise SystemExit("CUDA is unavailable. Try CPU instead.")
    from irodori_tts.inference_runtime import InferenceRuntime, RuntimeKey, SamplingRequest
    output.mkdir(parents=True, exist_ok=True)
    rows = [json.loads(line) for line in plan.read_text(encoding="utf-8").splitlines() if line]
    todo = sorted((r for r in rows if not (output / r["file"]).exists()), key=lambda r: len(r["reading"]))
    print(f"{len(rows)} recordings, {len(todo)} to make", flush=True)
    if not todo:
        return
    weights = home / "hf/hub/models--Aratako--Irodori-TTS-v5-Small/snapshots" / MODEL / "model.safetensors"
    began = time.perf_counter()
    runtime = InferenceRuntime.from_key(RuntimeKey(checkpoint=str(weights), model_device=device, codec_device=device,
                                                   model_precision="fp32", codec_precision="fp32"))
    print(f"Voice model ready in {time.perf_counter() - began:.0f} s", flush=True)
    began = time.perf_counter()
    for start in range(0, len(todo), BATCH):
        group = todo[start:start + BATCH]
        done = runtime.synthesize_batch([SamplingRequest(text=r["reading"], ref_wav=str(reference), num_steps=40,
                                                         seed=r["seed"]) for r in group])
        for row, result in zip(group, done, strict=True):
            samples = result.audio.detach().float().cpu().reshape(-1).clamp(-1, 1)
            part = output / (row["file"] + ".part")
            with wave.open(str(part), "wb") as target:
                target.setparams((1, 2, result.sample_rate, 0, "NONE", "not compressed"))
                target.writeframes((samples * 32767).round().to(torch.int16).numpy().tobytes())
            part.replace(output / row["file"])
        # Every new length leaves unused blocks behind. Above 8 GB Windows moves them to slower shared memory.
        if device == "cuda" and torch.cuda.memory_reserved() > 7 << 30:
            torch.cuda.empty_cache()
        made = start + len(group)
        if made:
            each = (time.perf_counter() - began) / made
            print(f"{made} / {len(todo)}, {each:.2f} s each, about {each * (len(todo) - made) / 60:.0f} min left", flush=True)
        if Path(os.environ["STUDIO_PAUSE"]).exists():
            return
    if device == "cuda":
        print(f"Peak GPU memory {torch.cuda.max_memory_reserved() // 2**20} MiB", flush=True)


if __name__ == "__main__":
    main()
