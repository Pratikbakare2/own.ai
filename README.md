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
