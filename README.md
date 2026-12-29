# AniTTS Studio 0.2.0

Windows companion for creating Japanese navigation voice packs. Bring a voice profile exported from AniTTS or a short voice sample with its exact transcript. Generate locally, listen to the result and save an Android-compatible `.anv` library.

This is a private Windows x64 preview. The repository holds source and build tools. Model weights, user voices, projects and routes stay outside Git.

> **Speech quality and accuracy**
>
> The selected speech engine generates each recording. Voice quality, pronunciation and how accurately the audio follows the text depend on that engine and the voice sample. AniTTS Studio cannot guarantee a correct reading. Its automatic checks can miss errors, including wrong directions, distances or lane numbers. Listen to every instruction before approving it.

## Quick start

Download **[AniTTS Studio Setup.exe](https://github.com/Noah-DxD/AniTTS-Studio/releases/download/v0.2.0/AniTTS-Studio-Setup.exe)** from the private release. You only need that executable. Select Irodori, Fish or both. Setup downloads the Studio runtime from this repository and verifies model files from pinned Hugging Face revisions. Use an account with repository access. Sign in to GitHub CLI or enter a fine-grained token with read-only Contents access to this repository in the installer. Studio keeps the token in memory only. Do not send a token in chat or include one in a project.

For offline setup, leave **Studio.zip** and the selected **Irodori.zip** or **Fish.zip** archives next to the matching installer. You can also run the existing portable build directly from its folder. Keep the adjacent `_internal` and `runtime` folders together. Choose a new installation directory to keep a previous build intact.

1. In **New voice pack**, choose your exported voice ZIP. On Android use Studio → Voices → Export. You can also choose **Use an audio sample** and enter its exact transcript. Use a short recording of one speaker with their permission.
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

Generation and review run locally. Only an explicit install, download or update check needs network access.  Each project under `%LOCALAPPDATA%\AniTTS Studio\Projects` contains a private copy of the input, generation cache, checks, review decisions and the most recent export. Use **Projects → Folder** to locate it. Keep the project for retries. After copying the finished library elsewhere you can remove projects you no longer need. The working files can take several times the space of the final pack. Allow tens of GB for large jobs. Removing the application folder leaves projects intact.

The offline kit includes the Python runtimes, selected inference models, CPU or CUDA libraries, FFmpeg, SenseVoice, a Java runtime and the AniTTS library compiler. A system CUDA Toolkit, Python development environment and JDK are unnecessary for users. Builds are unsigned. Use only a trusted kit. Preserve the Irodori watermark. Check rights and redistribution terms for all voices, software and models before sharing any output or installer.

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

The release catalog in `assets/engines.json` is an immutable list of versioned package records. The engine ZIPs and catalog must agree exactly. For a new release, generate offline archives first, then run `python publish_assets.py engines` against those trusted archives to prepare split runtime assets and model URLs. Assign new package versions and a fresh release tag for any changed bytes. Preserve existing records when updating the catalog. Rebuild the GUI after generating its catalog. Use `bundle.py gui`, `bundle.py app`, then `bundle.py setup` to package Studio and the installer. Upload the generated files in `release/v0.2.0` to the matching GitHub release. The loader accepts only compatible worker API versions and never replaces an existing version record during refresh. New architectures or incompatible Fish synthesis settings require a matching compiler update. The Japanese pack descriptor is `assets/ja-JP.json`. Additional languages require validated instructions, checker and Android playback support.

For GUI development use `.venv/Scripts/python studio.py`. Output folders are `release/AniTTS Studio 0.2.0` and `release/Offline setup`.

For an optional local integration check, run `python tests/verify_export.py PATH_TO_SMALL_TEST_PROJECT` on a generated test project with up to 16 distinct clips. It simulates review in a temporary directory, validates the completed pack and discards the copy. Original decisions are untouched.

## Current limits

- Japanese navigation only. No personality controls or voice hosting.
- AMD and Intel systems use CPU generation. NVIDIA acceleration is for Irodori only.
- The catalog currently offers one tested version of each engine. Rollback requires a second installed compatible version. SenseVoice is part of the shared Studio runtime.
- Small-batch timings do not establish full-library build times. An export must still be checked in the target Android installation.
