import json
from pathlib import Path
from datetime import datetime
from kivy.app import App
from kivy.metrics import dp, sp
from kivy.utils import get_color_from_hex
from kivy.uix.boxlayout import BoxLayout
from kivy.uix.gridlayout import GridLayout
from kivy.uix.scrollview import ScrollView
from kivy.uix.label import Label
from kivy.uix.button import Button
from kivy.uix.textinput import TextInput
from kivy.uix.popup import Popup
from kivy.uix.filechooser import FileChooserListView

try:
    from logging_utils import AppLogger
except Exception:
    AppLogger = None

COLORS = {
    "bg": get_color_from_hex("#F5F7FB"),
    "navy": get_color_from_hex("#17233D"),
    "blue": get_color_from_hex("#3157D5"),
    "green": get_color_from_hex("#23865B"),
    "red": get_color_from_hex("#D94343"),
    "muted": get_color_from_hex("#667085"),
    "white": get_color_from_hex("#FFFFFF"),
}

class OwnAIApp(App):
    title = "own.ai"

    def build(self):
        self.data_dir = Path(self.user_data_dir)
        self.data_dir.mkdir(parents=True, exist_ok=True)
        self.state_path = self.data_dir / "ownai_state.json"
        self.logger = None
        self.model_path = ""
        self.model_name = ""
        self.messages = []
        self._load_state()
        if AppLogger:
            try:
                self.logger = AppLogger(self.data_dir)
                self.logger.install_exception_hook()
                self.logger.info("APP_START", "own.ai starting")
            except Exception:
                self.logger = None
        self.root_box = BoxLayout(orientation="vertical", padding=dp(12), spacing=dp(8))
        with self.root_box.canvas.before:
            from kivy.graphics import Color, Rectangle
            Color(*COLORS["bg"])
            self.bg_rect = Rectangle(pos=self.root_box.pos, size=self.root_box.size)
        self.root_box.bind(pos=self._update_bg, size=self._update_bg)
        self.show_home()
        return self.root_box

    def _load_state(self):
        try:
            state = json.loads(self.state_path.read_text(encoding="utf-8"))
            self.model_path = state.get("model_path", "")
            self.model_name = state.get("model_name", "")
            self.messages = state.get("messages", [])[-100:]
        except Exception:
            self.model_path, self.messages = "", []

    def _save_state(self):
        try:
            self.state_path.write_text(json.dumps({
                "model_path": self.model_path,
                "model_name": self.model_name,
                "messages": self.messages[-100:],
            }, ensure_ascii=False, indent=2), encoding="utf-8")
        except Exception as exc:
            self._log_error("STATE_SAVE_FAILED", exc)

    def _log_error(self, event, exc):
        try:
            if self.logger:
                self.logger.exception(event, exc)
        except Exception:
            pass

    def _update_bg(self, *_):
        self.bg_rect.pos, self.bg_rect.size = self.root_box.pos, self.root_box.size

    def clear(self):
        self.root_box.clear_widgets()

    def heading(self, text, size=24, color=None):
        return Label(text=text, size_hint_y=None, height=dp(42), font_size=sp(size),
                     bold=True, color=color or COLORS["navy"], halign="left",
                     valign="middle", text_size=(None, None))

    def make_button(self, text, callback, color=None, height=48):
        btn = Button(text=text, size_hint_y=None, height=dp(height),
                     background_normal="", background_color=color or COLORS["blue"],
                     color=COLORS["white"], font_size=sp(14))
        def safe_callback(*_):
            try:
                callback()
            except Exception as exc:
                self._log_error("BUTTON_ACTION_FAILED", exc)
                self.message("Something went wrong", str(exc))
        btn.bind(on_release=safe_callback)
        return btn

    def message(self, title, body):
        content = BoxLayout(orientation="vertical", padding=dp(12), spacing=dp(10))
        content.add_widget(Label(text=str(body), color=COLORS["navy"]))
        close = Button(text="OK", size_hint_y=None, height=dp(44))
        popup = Popup(title=title, content=content, size_hint=(0.88, 0.42))
        close.bind(on_release=popup.dismiss)
        content.add_widget(close)
        popup.open()

    def show_home(self):
        self.clear()
        self.root_box.add_widget(self.heading("own.ai", 30))
        self.root_box.add_widget(Label(
            text="Your private AI assistant. Designed to work fully offline.",
            size_hint_y=None, height=dp(42), color=COLORS["muted"]))
        self.root_box.add_widget(self.heading("Local model", 18))
        name = self.model_name or (Path(self.model_path).name if self.model_path else "No GGUF model selected")
        self.root_box.add_widget(Label(text=name, size_hint_y=None, height=dp(44),
                                       color=COLORS["navy"], halign="left"))
        self.root_box.add_widget(self.make_button("Choose Qwen3-4B GGUF model", self.choose_model))
        self.root_box.add_widget(self.make_button("Open chat", self.show_chat, COLORS["green"]))
        self.root_box.add_widget(Label(
            text="Target model: Qwen3-4B · GGUF · Q3_K_M\nNo cloud API or internet connection is intended.",
            size_hint_y=None, height=dp(64), color=COLORS["muted"]))
        self.root_box.add_widget(Label(
            text="Development stage: Android/Kivy app shell. The llama.cpp inference engine is not included yet.",
            size_hint_y=None, height=dp(62), color=COLORS["red"]))

    def choose_model(self):
        # Android's normal file picker uses the Storage Access Framework.
        # This works with Android's scoped-storage rules and lets the user
        # browse Downloads and other document providers.
        if self._is_android():
            try:
                from jnius import autoclass
                from android import activity

                self._pending_model_pick = True
                Intent = autoclass("android.content.Intent")
                intent = Intent(Intent.ACTION_OPEN_DOCUMENT)
                intent.addCategory(Intent.CATEGORY_OPENABLE)
                intent.setType("*/*")
                intent.putExtra("android.intent.extra.TITLE", "Choose a GGUF model")
                activity.bind(on_activity_result=self._on_model_picker_result)
                PythonActivity = autoclass("org.kivy.android.PythonActivity")
                PythonActivity.mActivity.startActivityForResult(intent, 1701)
                return
            except Exception as exc:
                self._log_error("ANDROID_FILE_PICKER_FAILED", exc)
                self.message("File picker unavailable", "{}: {}".format(type(exc).__name__, exc))
                return

        # Desktop fallback for development/testing.
        chooser = FileChooserListView(path=str(Path.home()), filters=["*.gguf"],
                                      dirselect=False, size_hint=(1, 1))
        layout = BoxLayout(orientation="vertical", spacing=dp(8), padding=dp(8))
        layout.add_widget(chooser)
        controls = BoxLayout(size_hint_y=None, height=dp(46), spacing=dp(8))
        popup = Popup(title="Select a GGUF model", content=layout,
                      size_hint=(0.96, 0.88), auto_dismiss=True)
        cancel, select = Button(text="Cancel"), Button(text="Use selected file")
        controls.add_widget(cancel)
        controls.add_widget(select)
        layout.add_widget(controls)
        cancel.bind(on_release=popup.dismiss)

        def choose(*_):
            if not chooser.selection:
                self.message("No file selected", "Choose a .gguf model file first.")
                return
            selected = chooser.selection[0]
            if not selected.lower().endswith(".gguf"):
                self.message("Unsupported file", "Please select a .gguf model file.")
                return
            self.model_path = selected
            self.model_name = Path(selected).name
            self._save_state()
            popup.dismiss()
            self.show_home()

        select.bind(on_release=choose)
        popup.open()

    def _is_android(self):
        try:
            from kivy.utils import platform
            return platform == "android"
        except Exception:
            return False

    def _on_model_picker_result(self, request_code, result_code, intent):
        if request_code != 1701:
            return
        try:
            from android import activity
            activity.unbind(on_activity_result=self._on_model_picker_result)
        except Exception:
            pass
        if result_code != -1 or intent is None:
            self._pending_model_pick = False
            return
        try:
            uri = intent.getData()
            if uri is None:
                self.message("No file selected", "Choose a GGUF model file.")
                return
            uri_text = str(uri.toString())
            display_name = self._get_document_name(uri)
            if not display_name.lower().endswith(".gguf"):
                self.message("Unsupported file", "Please select a .gguf model file.")
                return
            # Keep the SAF content URI. Android grants the app access to this
            # selected document without broad storage permissions.
            try:
                from jnius import autoclass
                PythonActivity = autoclass("org.kivy.android.PythonActivity")
                flags = intent.getFlags()
                read_flag = autoclass("android.content.Intent").FLAG_GRANT_READ_URI_PERMISSION
                persist_flag = autoclass("android.content.Intent").FLAG_GRANT_PERSISTABLE_URI_PERMISSION
                PythonActivity.mActivity.getContentResolver().takePersistableUriPermission(
                    uri, flags & (read_flag | persist_flag))
            except Exception:
                pass
            self.model_path = uri_text
            self.model_name = display_name
            self._save_state()
            self.show_home()
        except Exception as exc:
            self._log_error("MODEL_SELECTION_FAILED", exc)
            self.message("Could not select model", str(exc))
        finally:
            self._pending_model_pick = False

    def _get_document_name(self, uri):
        try:
            from jnius import autoclass
            PythonActivity = autoclass("org.kivy.android.PythonActivity")
            resolver = PythonActivity.mActivity.getContentResolver()
            columns = autoclass("android.provider.OpenableColumns")
            cursor = resolver.query(uri, None, None, None, None)
            if cursor is not None:
                try:
                    if cursor.moveToFirst():
                        index = cursor.getColumnIndex(columns.DISPLAY_NAME)
                        if index >= 0:
                            return str(cursor.getString(index))
                finally:
                    cursor.close()
        except Exception as exc:
            self._log_error("MODEL_NAME_LOOKUP_FAILED", exc)
        return str(uri.getLastPathSegment() or "selected-model.gguf")

    def show_chat(self):
        self.clear()
        top = BoxLayout(size_hint_y=None, height=dp(46), spacing=dp(8))
        top.add_widget(self.heading("Chat", 22))
        top.add_widget(self.make_button("Home", self.show_home, COLORS["navy"], 40))
        self.root_box.add_widget(top)
        scroll = ScrollView(size_hint=(1, 1))
        self.chat_list = GridLayout(cols=1, spacing=dp(8), size_hint_y=None, padding=dp(4))
        self.chat_list.bind(minimum_height=self.chat_list.setter("height"))
        scroll.add_widget(self.chat_list)
        self.root_box.add_widget(scroll)
        for item in self.messages:
            self._add_message(item.get("role", "assistant"), item.get("text", ""))
        self.input_box = TextInput(hint_text="Message own.ai…", multiline=True,
                                   size_hint_y=None, height=dp(88), font_size=sp(16))
        self.root_box.add_widget(self.input_box)
        self.root_box.add_widget(self.make_button("Send", self.send_message))
        if not self.model_path:
            self.root_box.add_widget(Label(
                text="Select a GGUF model on the Home screen. The inference engine is not available yet.",
                size_hint_y=None, height=dp(52), color=COLORS["red"]))

    def _add_message(self, role, text):
        label = Label(text=f"{role.title()}: {text}", size_hint_y=None,
                      height=dp(max(48, min(160, 24 + len(str(text)) // 2))),
                      color=COLORS["navy"], halign="left", valign="middle",
                      text_size=(self.root_box.width - dp(36), None))
        self.chat_list.add_widget(label)

    def send_message(self):
        text = self.input_box.text.strip()
        if not text:
            return
        self.messages.append({"role": "user", "text": text, "time": datetime.now().isoformat()})
        self._add_message("user", text)
        self.input_box.text = ""
        reply = ("The app interface is ready, but the offline llama.cpp engine has not been added yet. "
                 "This build does not generate AI answers yet.")
        self.messages.append({"role": "assistant", "text": reply, "time": datetime.now().isoformat()})
        self._add_message("assistant", reply)
        self._save_state()

if __name__ == "__main__":
    OwnAIApp().run()
