# Building AniTTS Studio

[Back to Studio](README.md) · [Component notices](THIRD_PARTY_NOTICES.md) · [Published beta](https://github.com/Noah-DxD/AniTTS-Studio/releases/tag/v0.3.0)

The public beta is 0.3.0. GitHub hosts the installer and numbered runtime files. The [engine catalog](assets/engines-v3.json) on main also serves installed copies. The installer includes a copy for first use.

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

The public installer uses `assets/engines-v3.json`. The withdrawn 0.2.0 installer used `assets/engines.json`. Keep that URL available for existing clients. Its old release parts are no longer public. Package identifiers track the engine, model and generation settings. Keep existing versions immutable within each catalog. For new package versions preserve previously released entries and pin all URLs, sizes and checksums. The current packaging script generates the initial 0.3.0 inventory from trusted offline archives. Publish only the matched assets listed in the [release checklist](#release-checklist). The Japanese pack descriptor is `assets/ja-JP.json`. Additional languages require validated instructions, checker and Android playback support.

Use `.venv/Scripts/python studio.py` for GUI development. The build folders are `release/AniTTS Studio 0.3.0`, `release/Offline setup 0.3.0` and `release/v0.3.0`. Use a clean staging directory when rebuilding so existing managed engine versions are kept separate.

For an optional local integration check, run `python tests/verify_export.py PATH_TO_SMALL_TEST_PROJECT` on a generated test project with up to 16 distinct clips. It simulates review in a temporary directory, validates the completed pack and discards the copy. Original decisions are untouched.

## Local files

| Path | Purpose |
| --- | --- |
| `release/AniTTS Studio 0.3.0` | Staged app. Generating new parts requires a provisioned builder. |
| `release/Offline setup 0.3.0` | Private offline kit. Keep matching engine ZIPs with the installer. |
| `release/v0.3.0` | Published installer, numbered files and checksum manifest. |
| `build/` | Packaging intermediates. Check for local test projects, offline downloads and exports before cleaning. |

## Release checklist

- Build in a clean staging directory. Review [NOTICE](NOTICE) and [third-party notices](THIRD_PARTY_NOTICES.md) whenever an engine, dependency or model changes. Keep the matching Qt and PySide sources, replacement instructions, licenses and build scripts available.
- Run the fast unit suite and one install using the release parts. For a local test before publication, populate a temporary cache by SHA-256 from the release files and verified upstream packages. Keep personal samples out of the test.
- Run `python release_checksums.py` after packaging. This verifies sizes and digests against the manifests and creates SHA256SUMS.txt.
- Prepare a draft prerelease with the exact source commit. Attach the installer, matching numbered Studio and Irodori parts, and SHA256SUMS.txt. Do not upload the offline ZIP files, model weights, user profiles, generated packs or the contents of the build folder. Verify GitHub asset digests against the local manifest.

1. Verify the release target and the catalog URL. For a new version, update the versioned paths, download metadata and documentation together. Keep release filenames and checksums immutable.
2. Publish the reviewed draft. Point the README at the specific installer because GitHub may omit prereleases from the latest stable download.
3. Without GitHub credentials, fetch the raw catalog, installer and a short range from one Studio part and one Irodori part. Confirm the installer checksum.
4. If a release must be withdrawn, remove its download links and preserve installed users’ project data. Retain the old manifest for recovery.
