# Licenses and privacy

AniTTS Studio is a local Windows tool. Its original code uses the Apache License 2.0. Other software, voice samples and models retain their own terms. See the license selector for the full texts available in Studio.

## Privacy and permission

Use your own voice or get the speaker’s explicit permission to reproduce their voice. Use recordings you are entitled to use. Do not impersonate people or generate deceptive speech.

Generation, speech checks and review happen on your PC. Studio does not send your recordings, text, routes or generated voices to a speech service. Setup and requested updates contact GitHub, Hugging Face, Eclipse Adoptium, Gyan, PyTorch and their download hosts. Those services receive ordinary web requests, including your IP address. Opening a link here uses your browser.

Project folders include a copy of the input voice, generated audio, review choices and exports. They remain under %LOCALAPPDATA%\AniTTS Studio\Projects when you remove the app. Clear download files in Downloads. Delete individual project folders separately after saving your work. Keep voice ZIPs, logs and projects out of public bug reports.

## Release inputs

Studio 0.3.0 uses the [engine catalog](https://github.com/Noah-DxD/AniTTS-Studio/blob/v0.3.0/assets/engines-v3.json) and [runtime package list](https://github.com/Noah-DxD/AniTTS-Studio/blob/v0.3.0/prerequisites.py). The matching [license texts and component inventory](https://github.com/Noah-DxD/AniTTS-Studio/tree/v0.3.0/assets/licenses) are also available in **Licenses and privacy**. Version numbers below refer to that build. The separate Android client and Maps installer are outside the Windows distribution.

## Speech models

- **Fish S1 Mini** by [Fish Audio](https://huggingface.co/fishaudio/s1-mini). [crobs808](https://huggingface.co/crobs808/voicex-s1mini-onnx/tree/d4190d8a5741586f4e4253ff358e8d5e90c33bb5/int8) exported and quantized the model to INT8 ONNX. The model and conversion use [CC BY-NC-SA 4.0](https://creativecommons.org/licenses/by-nc-sa/4.0/). Use is noncommercial unless separately authorized. When sharing the model or an adaptation, give credit, identify changes, retain the license and apply ShareAlike to adaptations.
- **[Irodori v5 Small](https://huggingface.co/Aratako/Irodori-TTS-v5-Small/tree/041d283300abd513046421c706165700e0b2c1dd)** and [Semantic DACVAE Japanese](https://huggingface.co/Aratako/Semantic-DACVAE-Japanese-32dim/tree/2ad9673b0a5e8c81a387e50fe5a83b5d9af97444) by Aratako, MIT. Follow the voice consent and anti-deception conditions on the model card. Keep the watermark enabled. [SilentCipher](https://github.com/sony/silentcipher) code by Sony Research uses MIT. Watermark model files are obtained directly from [Sony](https://huggingface.co/Sony/SilentCipher/tree/a1c4d021905e0dc5b24be5f68db5fc4dba410ee1). [DACVAE](https://github.com/facebookresearch/dacvae) code by Meta uses Apache 2.0.
- **[SenseVoiceSmall](https://huggingface.co/FunAudioLLM/SenseVoiceSmall)** by FunAudioLLM, Alibaba Group, under the FunASR Model License 1.1. Studio includes the [sherpa-onnx](https://github.com/k2-fsa/sherpa-onnx/releases/tag/asr-models) July 2024 INT8 ONNX conversion and vocabulary. This checks speech locally. Automatic checks can miss pronunciation and navigation errors.

## Desktop components

- **Qt 6.9.3, PySide6 Essentials and Shiboken** by The Qt Company and contributors are used under LGPL 3.0. The libraries are dynamically loaded. Users may replace them with compatible modified versions and reverse engineer the application to debug those modifications. Source archives for the unmodified libraries are available from the Qt Project for [Qt](https://download.qt.io/archive/qt/6.9/6.9.3/single/qt-everywhere-src-6.9.3.tar.xz) and [Qt for Python](https://download.qt.io/official_releases/QtForPython/pyside6/PySide6-6.9.3-src/pyside-setup-everywhere-src-6.9.3.tar.xz). The repository includes the build scripts for rebuilding Setup with replacement libraries. See the GPL 3.0 and LGPL 3.0 texts.
- **Python** by the Python Software Foundation and contributors. CPython license files accompany the desktop application and workers. PyInstaller uses the GPL with its bootloader exception. OpenSSL uses Apache 2.0. libffi uses the included permissive license. Microsoft runtime libraries are subject to their own distribution terms.
- **AniTTS compiler** and its adaptation of [Fish Speech](https://github.com/fishaudio/fish-speech/tree/d3df50503b36314a964f66cac1af1e19e95bcfa3) use Apache 2.0. Kotlin 1.9.25 and JetBrains annotations 13.0 use Apache 2.0. JSON-java 20240303 is public domain. Microsoft ONNX Runtime 1.27.0 uses MIT. Its dependency notices are in ThirdPartyNotices.txt inside the ONNX Runtime JAR in runtime/lib.
- **NumPy 1.26.4** and **sherpa-onnx 1.12.36** retain their license files in runtime/libs. Irodori uses a separate Python 3.12 environment. Its package metadata, licenses and notices are under python/Lib/site-packages in the installed engine folder. This includes NumPy 2.3.5 and Apache Arrow 23.0.0. Arrow’s LICENSE and NOTICE are also in the license selector. See the included component inventory for versions.
- The online installer retrieves **[Temurin 17](https://adoptium.net/)** from Eclipse Adoptium, **[FFmpeg 9.1](https://www.gyan.dev/ffmpeg/builds/)** from Gyan and **[PyTorch 2.10.0](https://pytorch.org/)** with CUDA 12.8 from the PyTorch wheel service for Irodori. Java runs separately under GPL 2 with the Classpath Exception. This FFmpeg build uses GPL 3 and is run as a separate program. Java notices are under runtime/java/legal and the FFmpeg license is in runtime/bin. PyTorch, CUDA and cuDNN retain their respective license terms. Review [NVIDIA’s CUDA terms](https://docs.nvidia.com/cuda/eula/) before redistributing software.

The model and runtime licenses do not grant rights to any particular voice. Studio has no affiliation with Google or the model publishers.
