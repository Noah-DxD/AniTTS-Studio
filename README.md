# AniTTS Studio

Windows companion for creating Japanese navigation voice packs. Bring a voice profile exported from AniTTS or a short voice sample with its exact transcript. Generate locally, listen to the result and save an Android-compatible `.anv` library.

This is a private Windows x64 preview. The repository holds source and build tools. Model weights, compiled dependencies, user voices, projects, routes and setup archives stay outside Git.

![The Windows pack editor with a Complete library and Rich wording selected](preview.png)

## Quick start

If you have the portable build, run **AniTTS Studio.exe** in its folder. Keep the adjacent `_internal` and `runtime` folders together. The alternative offline kit includes **AniTTS Studio Setup.exe**, **Studio.zip** and the engine archives. Leave them together, select at least one engine and choose an empty destination path that does not exist yet. Setup verifies each archive before installation.

1. In **New voice pack**, choose your exported voice ZIP. On Android use Studio → Voices → Export. You can also choose **Use an audio sample** and enter its exact transcript. Use a short recording of one speaker with their permission.
2. Select an engine and processor. Irodori v5 Small supports CPU and NVIDIA CUDA. Fish S1 Mini uses CPU. The GPU option requires a suitable NVIDIA driver and about 8 GB of graphics memory. Use CPU on an AMD or Intel graphics system. The app uses the first NVIDIA GPU it detects.
3. Try **Benchmark & preview** first. This makes four short Japanese instructions in its own project. A completed sample updates the time estimate for that engine and processor. The estimates are approximate. Startup, retries, clip lengths and manual review can change the total substantially.
4. Choose Essential (250), Standard (2,000), Complete (4,788) or a UTF-8 text file containing one exact instruction per line. Put frequent directions first. Custom text is only useful for matching guidance requests. Blank lines and lines beginning with `#` are ignored.
5. Choose Simple, Varied or Rich. The first 192 instructions can have up to one, three or five compatible wordings. The rest keep their original wording. Complete with Rich plans up to 5,556 recordings. An existing library may include additional takes of the same words.
6. Generate. Studio checks the original and the Opus playback with SenseVoice, then retries missing clips. Pause takes effect at a checkpoint. Continue under **Projects**. Cold model loading can take several minutes.
7. Listen to the compressed clips. Check the direction, lane, distance, turn order and pronunciation. Approve a clip after it plays or flag it for another attempt. The review screen allows another three attempts at a time, up to 16. Automated matching cannot verify meaning or voice quality.
8. **Export approved .anv** writes only approved recordings. Alternatives require their original instruction. A partial selection creates a partial library. Studio reopens the finished pack and checks the recording hashes and instruction assignments.
9. Copy the file to the phone. In a compatible AniTTS build use **Voices → Add from a file → All recordings → Install**. Activate the voice, select your variety in Settings and preview it while stationary.

Generated libraries are standalone navigation voices. A custom sample does not train a model. No live synthesis or additional navigation events are needed. Separate compatible Maps integration is required for navigation playback.

## Storage and privacy

Everything runs locally. Each project under `%LOCALAPPDATA%\AniTTS Studio\Projects` contains a private copy of the input, generation cache, checks, review decisions and the most recent export. Use **Projects → Folder** to locate it. Keep the project for retries. After copying the finished library elsewhere you can remove projects you no longer need. The working files can take several times the space of the final pack. Allow tens of GB for large jobs. Removing the application folder leaves projects intact.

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

After the first stage use `bundle.py gui` to rebuild the app and copy worker scripts. Use `bundle.py app`, `bundle.py fish` or `bundle.py irodori` to rebuild a single archive, then `bundle.py setup` to bind the new hashes to setup. For GUI development use `.venv/Scripts/python studio.py`. Output folders are `release/AniTTS Studio` and `release/Offline setup`.

For an optional local integration check, run `python tests/verify_export.py PATH_TO_SMALL_TEST_PROJECT` on a generated test project with up to 16 distinct clips. It simulates review in a temporary directory, validates the completed pack and discards the copy. Original decisions are untouched.

## Current limits

- Japanese navigation only. No personality controls or voice hosting.
- AMD and Intel systems use CPU generation. NVIDIA acceleration is for Irodori only.
- Setup reads local archives. There is no hosted model catalog or automatic update service.
- Small-batch timings do not establish full-library build times. An export must still be checked in the target Android installation.
