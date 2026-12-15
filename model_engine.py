import ctypes
import os
import shutil
from pathlib import Path


class OfflineModelEngine:
    """Small ctypes wrapper around the bundled Android llama.cpp bridge."""

    def __init__(self, data_dir):
        self.data_dir = Path(data_dir)
        self.model_file = self.data_dir / "qwen3-4b-q3_k_m.gguf"
        self.bridge = None
        self._dependencies = []

    def prepare_model_file(self, selected_path):
        selected_path = str(selected_path or "")
        if selected_path.startswith("content://"):
            if self.model_file.exists() and self.model_file.stat().st_size > 0:
                return str(self.model_file)
            from jnius import autoclass
            PythonActivity = autoclass("org.kivy.android.PythonActivity")
            uri = autoclass("android.net.Uri").parse(selected_path)
            resolver = PythonActivity.mActivity.getContentResolver()
            pfd = resolver.openFileDescriptor(uri, "r")
            if pfd is None:
                raise RuntimeError("Android could not open the selected model file.")
            fd = None
            try:
                fd = os.dup(pfd.getFd())
                with os.fdopen(fd, "rb") as source, open(self.model_file, "wb") as target:
                    fd = None
                    shutil.copyfileobj(source, target, length=8 * 1024 * 1024)
            finally:
                if fd is not None:
                    os.close(fd)
                pfd.close()
            if not self.model_file.exists() or self.model_file.stat().st_size < 1024 * 1024:
                raise RuntimeError("The copied GGUF file is incomplete.")
            return str(self.model_file)
        path = Path(selected_path)
        if not path.is_file():
            raise RuntimeError("The selected GGUF model file is no longer available.")
        return str(path)

    def _load_libraries(self):
        if self.bridge is not None:
            return self.bridge
        from jnius import autoclass
        PythonActivity = autoclass("org.kivy.android.PythonActivity")
        native_dir = str(PythonActivity.mActivity.getApplicationInfo().nativeLibraryDir)
        # Load dependencies first so Android's dynamic linker can resolve them.
        for name in ("libggml-base.so", "libggml-cpu.so", "libggml.so", "libllama.so"):
            path = os.path.join(native_dir, name)
            if os.path.exists(path):
                self._dependencies.append(ctypes.CDLL(path, mode=ctypes.RTLD_GLOBAL))
        bridge_path = os.path.join(native_dir, "libownai_bridge.so")
        if not os.path.exists(bridge_path):
            raise RuntimeError("The offline engine is not bundled in this APK. Install the latest build.")
        self.bridge = ctypes.CDLL(bridge_path, mode=ctypes.RTLD_GLOBAL)
        self.bridge.ownai_last_error.restype = ctypes.c_char_p
        self.bridge.ownai_load_model.argtypes = [ctypes.c_char_p, ctypes.c_int, ctypes.c_int]
        self.bridge.ownai_load_model.restype = ctypes.c_int
        self.bridge.ownai_generate.argtypes = [ctypes.c_char_p, ctypes.c_int]
        self.bridge.ownai_generate.restype = ctypes.c_char_p
        self.bridge.ownai_unload_model.argtypes = []
        return self.bridge

    def load(self, selected_path, context_size=2048, threads=4):
        model_path = self.prepare_model_file(selected_path)
        bridge = self._load_libraries()
        ok = bridge.ownai_load_model(os.fsencode(model_path), int(context_size), int(threads))
        if not ok:
            error = bridge.ownai_last_error()
            raise RuntimeError(error.decode("utf-8", "replace") if error else "Model load failed.")
        return model_path

    @staticmethod
    def _clean_response(text):
        # Qwen3 may return explicit reasoning markers. Never show that section
        # in the user-facing chat, even if the model ignores /no_think.
        text = str(text or "")
        lower = text.lower()
        while "<think>" in lower:
            start = lower.find("<think>")
            end = lower.find("</think>", start)
            if end < 0:
                text = text[:start]
                break
            text = text[:start] + text[end + len("</think>"):]
            lower = text.lower()
        for token in ("<|im_start|>", "<|im_end|>", "<|endoftext|>", "<|end|>", "<|assistant|>"):
            text = text.replace(token, "")
        return text.strip()

    def generate(self, prompt, max_tokens=256):
        if self.bridge is None:
            raise RuntimeError("Load the model before sending a message.")
        result = self.bridge.ownai_generate(str(prompt).encode("utf-8"), int(max_tokens))
        if result is None:
            error = self.bridge.ownai_last_error()
            raise RuntimeError(error.decode("utf-8", "replace") if error else "Inference failed.")
        return self._clean_response(result.decode("utf-8", "replace"))

    def unload(self):
        if self.bridge is not None:
            self.bridge.ownai_unload_model()
            self.bridge = None
            self._dependencies = []
