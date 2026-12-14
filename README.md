# own.ai

An Android app project for a fully offline assistant targeting Qwen3-4B in GGUF Q3_K_M format.

## Current state

The repository now contains an Android application scaffold and a GitHub Actions workflow that builds and uploads a debug APK. The current app can select a GGUF file, but **native llama.cpp inference is not connected yet**. This first APK is a UI/build validation, not a working local AI assistant.

## Model

The Qwen3-4B Q3_K_M GGUF model is a separate large download/import. It is not bundled inside the APK because model files are multi-gigabyte assets and device memory/storage requirements vary.

## Build

Pushes to `main` and manual runs from the Actions tab trigger `.github/workflows/android.yml`. After a successful run, download the `own-ai-debug-apk` artifact from that run.

## Next engineering step

Integrate llama.cpp for Android (ARM64), connect the selected model file through the Android content resolver, and implement local prompt generation. No hosted inference API is intended.
