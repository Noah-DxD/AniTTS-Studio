# AniTTS Studio 0.3.0 · Public beta

Create a Japanese navigation voice pack on Windows x64. Start with a voice you have permission to reproduce, generate recordings locally, review them and export an `.anv` library for AniTTS on Android.

**[Download the Windows installer](https://github.com/Noah-DxD/AniTTS-Studio/releases/download/v0.3.0/AniTTS-Studio-Setup.exe)** · [Release files](https://github.com/Noah-DxD/AniTTS-Studio/releases/tag/v0.3.0) · [Licenses and privacy](THIRD_PARTY_NOTICES.md)

This beta is unsigned. Use the official GitHub release and compare the installer’s SHA-256 with the published checksum. Only download **AniTTS-Studio-Setup.exe**. Setup handles the numbered files. No GitHub login, separate Python installation or CUDA Toolkit is required.

> **Speech quality and accuracy**
>
> The selected speech engine generates each recording. Voice quality, pronunciation and how accurately the audio follows the text depend on that engine and the voice sample. AniTTS Studio cannot guarantee a correct reading. Its automatic checks can miss errors, including wrong directions, distances or lane numbers. Listen to every instruction before approving it.

## Install

Choose one or both engines, review the terms and select a new folder. An internet connection is needed for the initial download. To keep an earlier Studio version, leave its folder intact. Projects are shared across versions.

| Speech engine | Processor | Download including Studio | Installed | Free space to allow during setup |
| --- | --- | ---: | ---: | ---: |
| Irodori v5 Small | CPU or NVIDIA CUDA | ~9 GB | ~11.5 GB | 23 GB |
| Fish S1 Mini | CPU | ~4.3 GB | ~4.5 GB | 11 GB |
| Both | Choose per project | ~13 GB | ~15 GB | 31 GB |

Use Irodori on NVIDIA hardware with a current driver and about 8 GB of VRAM. AMD and Intel systems use CPU rendering. Fish is an alternative for noncommercial use. Use **Benchmark & preview** to compare speed and pronunciation on your own hardware. Project storage is additional.

The public installer downloads verified Studio components from GitHub, Java from Eclipse Adoptium, FFmpeg from Gyan, model files from Hugging Face and PyTorch from its official wheel service for Irodori. If you already have a matching offline kit, keep Studio.zip and the required engine ZIPs beside the installer.

## Create your first voice pack

1. In **New voice pack**, choose your exported voice ZIP and confirm voice permission. On Android use Studio → Voices → Export. You can also choose **Use an audio sample** and enter its exact transcript. Use a short recording of one speaker with their permission.
2. Select an engine and processor. Irodori v5 Small supports CPU and NVIDIA CUDA. Fish S1 Mini uses CPU. The GPU option requires a suitable NVIDIA driver and about 8 GB of graphics memory. Use CPU on an AMD or Intel graphics system. The app uses the first NVIDIA GPU it detects.
3. Try **Benchmark & preview** first. This makes four short Japanese instructions in its own project. A completed sample updates the time estimate for that engine and processor. The estimates are approximate. Startup, retries, clip lengths and manual review can change the total substantially.
4. Choose Essential (250), Standard (2,000), Complete (4,788) or Custom. In Custom, select matching instructions across categories and distances, search Japanese text, or import a TXT file. The **Selected** category shows the selection in priority order. **TXT template** saves examples. Import replaces the selection. Blank lines, duplicate lines and lines beginning with `#` are ignored. Preserve spacing and punctuation. Studio flags unknown lines, which may never play in Maps. Export up to 5,000 instructions, one per line in UTF-8.
5. Choose Simple, Varied or Rich. The first 192 instructions can have up to one, three or five compatible wordings. The rest keep their original wording. Complete with Rich plans up to 5,556 recordings. An existing library may include additional takes of the same words.
6. Generate. Studio checks the original and the Opus playback with SenseVoice, then retries missing clips. Pause takes effect at a checkpoint. Continue under **Projects**. Cold model loading can take several minutes.
7. Listen to the compressed clips. Check the direction, lane, distance, turn order and pronunciation. Approve a clip after it plays or flag it for another attempt. The review screen allows another three attempts at a time, up to 16. Automated matching cannot verify meaning or voice quality.
8. **Export approved .anv** writes only approved recordings. Alternatives require their original instruction. A partial selection creates a partial library. Studio reopens the finished pack and checks the recording hashes and instruction assignments.
9. Copy the file to the phone. In a compatible AniTTS build use **Voices → Add from a file → All recordings → Install**. Activate the voice, select your variety in Settings and preview it while stationary.

Generated libraries are standalone navigation voices. A custom sample does not train a model. No live synthesis or additional navigation events are needed. Separate compatible Maps integration is required for navigation playback.

![Selecting Japanese instructions for a custom voice pack](https://github.com/Noah-DxD/AniTTS-Studio/blob/main/preview.png?raw=true)

## Downloads and engine versions

Open **Downloads → Manage engine versions** to check for compatible packages on GitHub, install a release alongside an older version, switch back or remove unused versions. Updates happen on request. The active version is used for new projects only. Projects created by v0.1.0 resolve to the original Fish 1.0.0 or Irodori 5.0.0 package. These numbers identify Studio packages. Model and code revisions are tracked separately. Versions used by saved projects are protected. Engines bundled in a legacy portable folder are read-only.

To resume a transfer after closing setup or pausing, select the same packages again. The cache keeps partial and verified content under `%LOCALAPPDATA%\AniTTS Studio\Downloads`. Allow free space for both the cache and installation, plus temporary assembly space. After installation use **Clear cached downloads** to reclaim space. An offline kit can also be selected inside the manager.

## Storage and privacy

Generation and review run locally. Only an explicit install, download or update check needs network access. Each project under `%LOCALAPPDATA%\AniTTS Studio\Projects` contains a private copy of the input, generation cache, checks, review decisions and the most recent export. Use **Projects → Folder** to locate it. Keep the project for retries. After copying the finished library elsewhere you can remove projects you no longer need. The working files can take several times the space of the final pack. Allow tens of GB for large jobs. Removing the application folder leaves projects intact.

The offline kit includes the Python runtimes, selected inference models, CPU or CUDA libraries, FFmpeg, SenseVoice, a Java runtime and the AniTTS library compiler. Preserve the Irodori watermark. Fish S1 Mini is offered for noncommercial use under CC BY-NC-SA 4.0. See **Licenses and privacy** inside Studio before sharing any material.

## Troubleshooting

- **Downloads stopped.** Select the same packages to resume. Keep your cache until setup finishes. If an offline ZIP fails verification, move the mismatched file out of the setup folder and retry online.
- **No NVIDIA option.** Check your driver and available GPU memory or use CPU. Model loading can take a few minutes on first use.
- **Unexpected wording.** Try a quiet recording with one speaker and a verbatim transcript. Listen to the compressed audio. Flag errors and regenerate. Unknown text may never be requested by Maps.
- **Removing Studio.** Close the app, clear cached downloads if desired, then remove the installation folder. Projects and voice data remain in the local workspace until you remove them separately.
- **Reporting issues.** Include Windows version, engine version, processor choice and the failing step. Leave out personal routes, voice samples, tokens and project files.

## Developer build

Use Windows x64 with Python 3.13 for the GUI build. The audio worker uses a separate embedded Python 3.11. The private AniTTS Engine checkout used for this build was at `fa212d6`. The desktop compiler is the existing JVM benchmark distribution. No phone, ADB, mobile signing material or Maps source is required.

```powershell
python -m venv .venv
.venv/Scripts/python -m pip install -r requirements-build.txt
.venv/Scripts/python -m unittest discover -s tests
.venv/Scripts/python stage.py PATH_TO_ENGINE --fish PATH_TO_FISH_INT8
.venv/Scripts/python bundle.py all
```

Staging expects a provisioned builder. Build `:benchmark:installDist` in the Engine project first. Its private `.work/make-voice.json` supplies paths to the Java 17 JDK, Irodori repository with its provisioned Windows environment and offline model snapshots, the embedded ASR Python, NumPy and sherpa-onnx libraries, and the SenseVoice July 2024 INT8 directory. FFmpeg with libopus must be on PATH. The Fish folder must match `worker/model-int8.json`. Use a clean, trusted environment dedicated to the build. The private builder machines and packages are separate from this source checkout.

The public installer uses `assets/engines-v3.json`. The previous catalog remains for older clients. Package identifiers track the engine, model and generation settings. Keep existing versions immutable within each catalog. For new package versions preserve previously released entries and pin all URLs, sizes and checksums. The current packaging script generates the initial 0.3.0 inventory from trusted offline archives. Publish only the matched assets listed in the [release checklist](PUBLISHING.md). The Japanese pack descriptor is `assets/ja-JP.json`. Additional languages require validated instructions, checker and Android playback support.

Use `.venv/Scripts/python studio.py` for GUI development. The build folders are `release/AniTTS Studio 0.3.0`, `release/Offline setup 0.3.0` and `release/v0.3.0`. Use a clean staging directory when rebuilding so existing managed engine versions are kept separate.

For an optional local integration check, run `python tests/verify_export.py PATH_TO_SMALL_TEST_PROJECT` on a generated test project with up to 16 distinct clips. It simulates review in a temporary directory, validates the completed pack and discards the copy. Original decisions are untouched.

## Current limits

- Japanese navigation only. No personality controls or voice hosting.
- AMD and Intel systems use CPU generation. NVIDIA acceleration is for Irodori only.
- The catalog currently offers one tested version of each engine. Rollback requires a second installed compatible version. SenseVoice is part of the shared Studio runtime.
- Small-batch timings do not establish full-library build times. An export must still be checked in the target Android installation.
