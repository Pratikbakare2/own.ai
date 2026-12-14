# own.ai

A fully offline Android AI chat app targeting Qwen3-4B in GGUF Q3_K_M format.

## Project goals

- Run inference locally on the Android device; no hosted API.
- Import a compatible GGUF model into app storage.
- Keep chat and model data on-device.
- Build Android APKs automatically with GitHub Actions.

## Model

The Qwen3-4B Q3_K_M GGUF model is a separate large download/import. It is not bundled inside the APK because model files are multi-gigabyte assets and device storage/RAM requirements vary.

## Status

Initial repository setup. The Android application and native inference integration must be added before this can produce a functional AI chat APK.
