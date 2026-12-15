# own.ai

Android-first offline AI assistant project using Python + Kivy + Buildozer, following the Android packaging approach used by the DailyTask project.

## Target
- App: own.ai
- Model target: Qwen3-4B GGUF, Q3_K_M
- Android ABI: arm64-v8a
- Minimum Android API: 26
- No app-owned API server or cloud inference

## Build
GitHub Actions builds on every push to main, or manually from Actions → Build own.ai APK → Run workflow. The APK artifact is named own-ai-arm64-debug-apk.

The workflow uses Buildozer/python-for-android to provision the Android SDK and NDK. It does not call sdkmanager directly.

## Current implementation stage
This commit replaces the earlier Kotlin/Gradle starter with the DailyTask-style Python/Kivy/Buildozer project structure. It provides the app shell, local state persistence, crash logging, and a GGUF file-selection UI.

Important: the native llama.cpp inference engine is not included yet. This APK is a build-and-startup foundation, not a functioning Qwen chat assistant. The next development step is compiling and packaging the Android ARM64 llama.cpp native library and connecting the chat UI to it.


## Windows browser edition

A separate local browser-based Windows interface is available in `windows/`. It runs only on the PC and listens on `127.0.0.1:7860`; it is not exposed to the network.

### Start on Windows 11
1. Install 64-bit Python 3.11 from https://www.python.org/downloads/windows/ (enable the PATH option).
2. Open the `windows` folder and double-click `start-ownai.bat`.
3. On first run, the script creates a virtual environment and installs Flask and llama-cpp-python. Internet is needed for this one-time setup.
4. In the browser, choose a local GGUF model and select Load model.
5. After the model is downloaded and loaded, chat works offline.

For an 8 GB RAM Intel laptop, start with a 1B–1.5B Q4_K_M GGUF. A 4B model may be slow or exceed available memory. The app uses CPU inference (4 threads, 2K context) as a conservative starting configuration.

The Windows edition supports local JSON/JSONL dataset import (up to 2,000 examples per import). Importing data stores it locally; it does not fine-tune the model. Android build files remain separate and unchanged.
