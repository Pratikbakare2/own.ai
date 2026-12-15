[app]
title = own.ai
package.name = ownai
package.domain = ai.own
source.dir = .
source.include_exts = py,kv,png,jpg,atlas,ttf,txt,json,gguf,cpp,h
source.exclude_dirs = .git,.github,__pycache__,.buildozer,bin
version = 0.1.0
requirements = python3,kivy
android.add_libs_arm64_v8a = libs/android-v8/*.so
orientation = portrait
fullscreen = 0

# Buildozer/python-for-android provisions the Android SDK and NDK.
android.api = 35
android.minapi = 26
android.archs = arm64-v8a
android.accept_sdk_license = True
android.skip_update = False
p4a.branch = develop

[buildozer]
log_level = 2
warn_on_root = 1
