import json
import os
from pathlib import Path
from datetime import datetime
import threading
from kivy.clock import Clock
from kivy.core.window import Window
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
        self.engine = None
        self.model_loaded = False
        self.busy = False
        self._load_state()
        try:
            from model_engine import OfflineModelEngine
            self.engine = OfflineModelEngine(self.data_dir)
        except Exception as exc:
            self._log_error('ENGINE_INIT_FAILED', exc)
        if AppLogger:
            try:
                self.logger = AppLogger(self.data_dir)
                self.logger.install_exception_hook()
                self.logger.info("APP_START", "own.ai starting")
            except Exception:
                self.logger = None
        # Resize the app viewport when the Android keyboard opens so the composer stays visible.
        Window.softinput_mode = "resize"
        self.thinking_expanded = False
        self.thinking_row = None
        self.root_box = BoxLayout(orientation="vertical", padding=[dp(14), dp(8), dp(14), dp(8)], spacing=dp(8))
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
            self.chats = state.get("chats", [])
            self.training_examples = state.get("training_examples", [])
            self.active_chat_id = state.get("active_chat_id", "")
            # Migrate older installs that stored one flat messages list.
            if not self.chats:
                old_messages = state.get("messages", [])
                self.chats = [{
                    "id": datetime.now().strftime("%Y%m%d%H%M%S"),
                    "title": "Previous chat",
                    "messages": old_messages[-100:],
                }]
            active = next((c for c in self.chats if c.get("id") == self.active_chat_id), None)
            if active is None:
                active = self.chats[-1] if self.chats else None
            if active is None:
                active = {"id": datetime.now().strftime("%Y%m%d%H%M%S"), "title": "New chat", "messages": []}
                self.chats.append(active)
            self.active_chat_id = active["id"]
            self.messages = active.setdefault("messages", [])
        except Exception:
            self.model_path, self.model_name = "", ""
            self.training_examples = []
            self.chats = [{"id": datetime.now().strftime("%Y%m%d%H%S"), "title": "New chat", "messages": []}]
            self.active_chat_id = self.chats[0]["id"]
            self.messages = self.chats[0]["messages"]

    def _save_state(self):
        try:
            active = next((c for c in self.chats if c.get("id") == self.active_chat_id), None)
            if active is not None:
                active["messages"] = self.messages[-100:]
            self.state_path.write_text(json.dumps({
                "model_path": self.model_path,
                "model_name": self.model_name,
                "active_chat_id": self.active_chat_id,
                "chats": self.chats,
                "training_examples": self.training_examples,
            }, ensure_ascii=False, indent=2), encoding="utf-8")
        except Exception as exc:
            self._log_error("STATE_SAVE_FAILED", exc)

    def new_chat(self):
        if self.busy:
            self.message("Please wait", "Finish the current response before starting a new chat.")
            return
        chat = {
            "id": datetime.now().strftime("%Y%m%d%H%M%S%f"),
            "title": "New chat",
            "messages": [],
        }
        self.chats.append(chat)
        self.active_chat_id = chat["id"]
        self.messages = chat["messages"]
        self._save_state()
        self.show_chat()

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
        self.root_box.add_widget(self.make_button("Load model for offline chat", self.load_model, COLORS["navy"]))
        self.root_box.add_widget(self.make_button("Open chat", self.show_chat, COLORS["green"]))
        self.root_box.add_widget(self.make_button("Training Data", self.show_training_data, COLORS["navy"]))
        self.root_box.add_widget(Label(
            text="Target model: Qwen3-4B · GGUF · Q3_K_M\nNo cloud API or internet connection is intended.",
            size_hint_y=None, height=dp(64), color=COLORS["muted"]))
        self.root_box.add_widget(Label(
            text=("Model is loaded and ready for offline chat." if self.model_loaded else "Select your GGUF file, then tap Load model. First load can take several minutes."),
            size_hint_y=None, height=dp(62), color=COLORS["red"]))

    def _save_training_dataset(self):
        path = self.data_dir / "training_data.json"
        path.write_text(json.dumps(self.training_examples, ensure_ascii=False, indent=2), encoding="utf-8")
        self._save_state()

    def show_training_data(self):
        self.clear()
        top = BoxLayout(size_hint_y=None, height=dp(48), spacing=dp(8))
        back = Button(text="‹ Home", size_hint_x=None, width=dp(82),
                      background_normal="", background_color=COLORS["bg"], color=COLORS["blue"])
        back.bind(on_release=lambda *_: self.show_home())
        top.add_widget(back)
        top.add_widget(self.heading("Training Data", 21))
        self.root_box.add_widget(top)
        self.root_box.add_widget(Label(
            text="Curate story examples for optional in-context guidance. This does not train model weights.",
            size_hint_y=None, height=dp(48), color=COLORS["muted"]))
        actions = BoxLayout(size_hint_y=None, height=dp(46), spacing=dp(6))
        actions.add_widget(self.make_button("+ Add", self.add_training_example, height=44))
        actions.add_widget(self.make_button("Import JSON/JSONL", self.import_training_json, COLORS["navy"], 44))
        actions.add_widget(self.make_button("Export JSON", self.export_training_json, COLORS["green"], 44))
        self.root_box.add_widget(actions)
        self.root_box.add_widget(Label(
            text="Saved examples: {}".format(len(self.training_examples)),
            size_hint_y=None, height=dp(32), color=COLORS["muted"]))
        scroll = ScrollView(do_scroll_x=False)
        listing = GridLayout(cols=1, spacing=dp(8), size_hint_y=None, padding=[0, dp(4), 0, dp(8)])
        listing.bind(minimum_height=listing.setter("height"))
        if not self.training_examples:
            listing.add_widget(Label(text="No examples yet. Tap Add to create one.",
                                     size_hint_y=None, height=dp(80), color=COLORS["muted"]))
        for index, item in enumerate(self.training_examples):
            card = BoxLayout(orientation="vertical", size_hint_y=None, height=dp(144), padding=dp(8))
            card.add_widget(Label(text="{}. {}".format(index + 1, item.get("instruction", "")),
                                  color=COLORS["navy"], bold=True, halign="left",
                                  size_hint_y=None, height=dp(38)))
            card.add_widget(Label(text=item.get("output", "")[:120], color=COLORS["muted"],
                                  halign="left", size_hint_y=None, height=dp(34)))
            controls = BoxLayout(size_hint_y=None, height=dp(34), spacing=dp(5))
            edit = Button(text="Edit")
            use = Button(text=("In chat: ON" if item.get("approved_for_context") else "In chat: OFF"),
                         background_normal="", background_color=(COLORS["green"] if item.get("approved_for_context") else COLORS["muted"]))
            delete = Button(text="Delete", background_normal="", background_color=COLORS["red"])
            edit.bind(on_release=lambda _, i=index: self.add_training_example(i))
            use.bind(on_release=lambda _, i=index: self.toggle_training_example(i))
            delete.bind(on_release=lambda _, i=index: self.delete_training_example(i))
            controls.add_widget(edit)
            controls.add_widget(use)
            controls.add_widget(delete)
            card.add_widget(controls)
            listing.add_widget(card)
        scroll.add_widget(listing)
        self.root_box.add_widget(scroll)

    def add_training_example(self, index=None):
        old = self.training_examples[index] if index is not None else {}
        panel = BoxLayout(orientation="vertical", spacing=dp(8), padding=dp(10))
        question = TextInput(text=old.get("instruction", ""), hint_text="Question / instruction",
                             multiline=False, size_hint_y=None, height=dp(48))
        context = TextInput(text=old.get("input", ""), hint_text="Optional context",
                            size_hint_y=None, height=dp(68))
        answer = TextInput(text=old.get("output", ""), hint_text="Ideal answer")
        panel.add_widget(question)
        panel.add_widget(context)
        panel.add_widget(answer)
        controls = BoxLayout(size_hint_y=None, height=dp(44), spacing=dp(8))
        popup = Popup(title="Training example", content=panel, size_hint=(0.94, 0.82), auto_dismiss=False)
        cancel = Button(text="Cancel")
        save = Button(text="Save", background_normal="", background_color=COLORS["green"])
        cancel.bind(on_release=popup.dismiss)
        def save_item(*_):
            if not question.text.strip() or not answer.text.strip():
                self.message("Missing information", "Enter a question and an ideal answer.")
                return
            row = {"instruction": question.text.strip(), "input": context.text.strip(),
                   "output": answer.text.strip(),
                   "approved_for_context": bool(old.get("approved_for_context", False))}
            if index is None:
                self.training_examples.append(row)
            else:
                self.training_examples[index] = row
            self._save_training_dataset()
            popup.dismiss()
            self.show_training_data()
        save.bind(on_release=save_item)
        controls.add_widget(cancel)
        controls.add_widget(save)
        panel.add_widget(controls)
        popup.open()

    def toggle_training_example(self, index):
        if 0 <= index < len(self.training_examples):
            item = self.training_examples[index]
            item["approved_for_context"] = not bool(item.get("approved_for_context", False))
            self._save_training_dataset()
            self.show_training_data()

    def delete_training_example(self, index):
        if 0 <= index < len(self.training_examples):
            del self.training_examples[index]
            self._save_training_dataset()
            self.show_training_data()

    def _story_text(self, item):
        if isinstance(item, str):
            return item.strip()
        if not isinstance(item, dict):
            return ""
        # Common story-generation dataset field names, in preference order.
        for key in ("story", "text", "content", "output", "completion",
                    "response", "assistant", "body", "full_text"):
            value = item.get(key)
            if isinstance(value, str) and value.strip():
                return value.strip()
        # Chat-style records: join assistant turns into one story.
        messages = item.get("messages", item.get("conversations", item.get("dialogue")))
        if isinstance(messages, list):
            parts = []
            for message in messages:
                if not isinstance(message, dict):
                    continue
                role = str(message.get("role", message.get("from", ""))).lower()
                value = message.get("content", message.get("value", message.get("text", "")))
                if isinstance(value, str) and value.strip() and role in ("assistant", "gpt", "bot"):
                    parts.append(value.strip())
            if parts:
                return "\\n\\n".join(parts)
        return ""

    def _normalize_training_json(self, data):
        if isinstance(data, dict):
            data = data.get("examples", data.get("data", data.get("records", [data])))
        if not isinstance(data, list):
            raise ValueError("Expected a JSON list or an object containing examples/data.")
        rows = []
        for item in data:
            if isinstance(item, dict):
                q = item.get("instruction", item.get("question", item.get("prompt", "")))
                a = item.get("output", item.get("answer", item.get("response", "")))
                c = item.get("input", item.get("context", ""))
                if not str(a).strip():
                    a = self._story_text(item)
                    if a and not str(q).strip():
                        q = "Write or continue a fictional adult roleplay story in the requested style."
                if str(q).strip() and str(a).strip():
                    rows.append({"instruction": str(q).strip(), "input": str(c).strip(),
                                 "output": str(a).strip(),
                                 "approved_for_context": bool(item.get("approved_for_context", False))})
        if not rows:
            raise ValueError("No usable story or instruction/output examples were found.")
        return rows

    def _import_training_stream(self, source, filename):
        name = str(filename).lower()
        if name.endswith(".jsonl") or name.endswith(".ndjson"):
            rows = []
            # Keep the phone responsive: the current Training Data screen and
            # local state are designed for a curated set, not million-row corpora.
            max_rows = 2000
            for line_number, line in enumerate(source, 1):
                if not line.strip():
                    continue
                try:
                    item = json.loads(line)
                except Exception as exc:
                    raise ValueError("Invalid JSONL at line {}: {}".format(line_number, exc))
                if isinstance(item, dict):
                    normalized = self._normalize_training_json([item])
                elif isinstance(item, str) and item.strip():
                    normalized = [{
                        "instruction": "Write or continue a fictional adult roleplay story in the requested style.",
                        "input": "", "output": item.strip(), "approved_for_context": False
                    }]
                else:
                    normalized = []
                rows.extend(normalized)
                if len(rows) >= max_rows:
                    rows = rows[:max_rows]
                    break
            if not rows:
                raise ValueError("No usable story records found in this JSONL file.")
            return rows, len(rows) >= max_rows
        data = json.load(source)
        return self._normalize_training_json(data), False

    def import_training_json(self):
        if self._is_android():
            try:
                from jnius import autoclass
                from android import activity
                Intent = autoclass("android.content.Intent")
                intent = Intent(Intent.ACTION_OPEN_DOCUMENT)
                intent.addCategory(Intent.CATEGORY_OPENABLE)
                intent.setType("*/*")
                intent.putExtra(Intent.EXTRA_TITLE, "Choose a .json or .jsonl training file")
                activity.bind(on_activity_result=self._on_training_import_result)
                autoclass("org.kivy.android.PythonActivity").mActivity.startActivityForResult(intent, 1702)
                return
            except Exception as exc:
                self.message("Import unavailable", str(exc))
                return
        chooser = FileChooserListView(path=str(Path.home()),
                                      filters=["*.json", "*.jsonl", "*.ndjson"], dirselect=False)
        panel = BoxLayout(orientation="vertical", spacing=dp(8), padding=dp(8))
        panel.add_widget(chooser)
        popup = Popup(title="Import JSON or JSONL", content=panel, size_hint=(0.95, 0.85))
        choose = Button(text="Import selected file", size_hint_y=None, height=dp(44))
        def do_import(*_):
            if chooser.selection:
                self._import_training_path(chooser.selection[0], popup)
            else:
                self.message("Select a file", "Choose a .json or .jsonl file first.")
        choose.bind(on_release=do_import)
        panel.add_widget(choose)
        popup.open()

    def _finish_training_import(self, rows, truncated=False, popup=None):
        self.training_examples.extend(rows)
        self._save_training_dataset()
        if popup:
            popup.dismiss()
        note = "Imported {} examples.".format(len(rows))
        if truncated:
            note += "\\nStopped at 2,000 examples to protect phone memory and keep the app responsive."
        self.message("Import complete", note)
        self.show_training_data()

    def _import_training_path(self, path, popup=None):
        try:
            with open(path, "r", encoding="utf-8-sig") as source:
                rows, truncated = self._import_training_stream(source, path)
            self._finish_training_import(rows, truncated, popup)
        except Exception as exc:
            self.message("Import failed", str(exc))

    def _on_training_import_result(self, request_code, result_code, intent):
        try:
            from android import activity
            activity.unbind(on_activity_result=self._on_training_import_result)
        except Exception:
            pass
        if request_code != 1702 or result_code != -1 or intent is None:
            return
        pfd = None
        try:
            from jnius import autoclass
            uri = intent.getData()
            if uri is None:
                return
            filename = self._get_document_name(uri)
            if not filename.lower().endswith((".json", ".jsonl", ".ndjson")):
                raise ValueError("Please select a .json, .jsonl or .ndjson file.")
            pfd = autoclass("org.kivy.android.PythonActivity").mActivity.getContentResolver().openFileDescriptor(uri, "r")
            fd = os.dup(pfd.getFd())
            with os.fdopen(fd, "r", encoding="utf-8-sig") as source:
                rows, truncated = self._import_training_stream(source, filename)
            self._finish_training_import(rows, truncated)
        except Exception as exc:
            self.message("Import failed", str(exc))
        finally:
            if pfd is not None:
                try:
                    pfd.close()
                except Exception:
                    pass

    def export_training_json(self):
        if not self.training_examples:
            self.message("Nothing to export", "Add or import examples first.")
            return
        self._pending_training_export = json.dumps(self.training_examples, ensure_ascii=False, indent=2)
        if self._is_android():
            try:
                from jnius import autoclass
                from android import activity
                Intent = autoclass("android.content.Intent")
                intent = Intent(Intent.ACTION_CREATE_DOCUMENT)
                intent.addCategory(Intent.CATEGORY_OPENABLE)
                intent.setType("application/json")
                intent.putExtra(Intent.EXTRA_TITLE, "ownai_training_data.json")
                activity.bind(on_activity_result=self._on_training_export_result)
                autoclass("org.kivy.android.PythonActivity").mActivity.startActivityForResult(intent, 1703)
                return
            except Exception as exc:
                self.message("Export unavailable", str(exc))
                return
        path = self.data_dir / "ownai_training_data.json"
        path.write_text(self._pending_training_export, encoding="utf-8")
        self.message("JSON saved", str(path))

    def _on_training_export_result(self, request_code, result_code, intent):
        try:
            from android import activity
            activity.unbind(on_activity_result=self._on_training_export_result)
        except Exception:
            pass
        if request_code != 1703 or result_code != -1 or intent is None:
            return
        try:
            from jnius import autoclass
            uri = intent.getData()
            pfd = autoclass("org.kivy.android.PythonActivity").mActivity.getContentResolver().openFileDescriptor(uri, "w")
            fd = os.dup(pfd.getFd())
            try:
                with os.fdopen(fd, "w", encoding="utf-8") as target:
                    target.write(self._pending_training_export)
                    target.flush()
            finally:
                pfd.close()
            self.message("Export complete", "Training JSON saved to your selected location.")
        except Exception as exc:
            self.message("Export failed", str(exc))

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
        # Compact ChatGPT-style header.
        top = BoxLayout(size_hint_y=None, height=dp(48), spacing=dp(8))
        home_btn = Button(text="‹", size_hint_x=None, width=dp(42),
                          background_normal="", background_color=COLORS["bg"],
                          color=COLORS["navy"], font_size=sp(28))
        home_btn.bind(on_release=lambda *_: self.show_home())
        top.add_widget(home_btn)
        title_box = BoxLayout(orientation="vertical", spacing=0)
        title_box.add_widget(Label(text="own.ai", bold=True, font_size=sp(18),
                                   color=COLORS["navy"], halign="left",
                                   size_hint_y=0.62))
        title_box.add_widget(Label(
            text=("Offline · Model ready" if self.model_loaded else "Offline AI assistant"),
            font_size=sp(11), color=COLORS["muted"], halign="left",
            size_hint_y=0.38))
        top.add_widget(title_box)
        new_chat_btn = Button(text="+ New", size_hint_x=None, width=dp(76),
                              background_normal="", background_color=COLORS["blue"],
                              color=COLORS["white"], font_size=sp(12))
        new_chat_btn.bind(on_release=lambda *_: self.new_chat())
        top.add_widget(new_chat_btn)
        menu_btn = Button(text="Home", size_hint_x=None, width=dp(54),
                          background_normal="", background_color=COLORS["bg"],
                          color=COLORS["blue"], font_size=sp(12))
        menu_btn.bind(on_release=lambda *_: self.show_home())
        top.add_widget(menu_btn)
        self.root_box.add_widget(top)

        # Conversation occupies all remaining height and scrolls independently.
        self.chat_scroll = ScrollView(size_hint=(1, 1), do_scroll_x=False,
                                      bar_width=dp(3), scroll_type=["bars", "content"])
        self.chat_list = GridLayout(cols=1, spacing=dp(14), size_hint_y=None,
                                    padding=[dp(2), dp(12), dp(2), dp(14)])
        self.chat_list.bind(minimum_height=self.chat_list.setter("height"))
        self.chat_scroll.add_widget(self.chat_list)
        self.root_box.add_widget(self.chat_scroll)

        if not self.messages:
            welcome = Label(
                text="What can I help you with?",
                size_hint_y=None, height=dp(100), font_size=sp(23),
                bold=True, color=COLORS["navy"], halign="center",
                valign="middle")
            self.chat_list.add_widget(welcome)
        else:
            for item in self.messages:
                self._add_message(item.get("role", "assistant"), item.get("text", ""))

        # Thinking is a collapsible status row, not a permanent chat message.
        self.thinking_row = BoxLayout(orientation="vertical", size_hint_y=None,
                                      height=0, opacity=0, spacing=dp(2))
        self.thinking_toggle = Button(
            text="Thinking  ▾", size_hint=(None, None), size=(dp(112), dp(30)),
            background_normal="", background_color=COLORS["bg"],
            color=COLORS["muted"], font_size=sp(12))
        self.thinking_detail = Label(
            text="Generating a response on this device…",
            size_hint_y=None, height=dp(0), opacity=0,
            color=COLORS["muted"], font_size=sp(12), halign="left")
        self.thinking_toggle.bind(on_release=self.toggle_thinking)
        self.thinking_row.add_widget(self.thinking_toggle)
        self.thinking_row.add_widget(self.thinking_detail)
        self.root_box.add_widget(self.thinking_row)
        if self.busy:
            self._set_thinking_visible(True)

        # Composer stays at the bottom of the resized app viewport above the keyboard.
        composer = BoxLayout(size_hint_y=None, height=dp(58), spacing=dp(8),
                             padding=[dp(5), dp(4), dp(5), dp(4)])
        with composer.canvas.before:
            from kivy.graphics import Color, RoundedRectangle
            Color(*COLORS["white"])
            composer.bg = RoundedRectangle(pos=composer.pos, size=composer.size,
                                           radius=[dp(22)])
        composer.bind(pos=lambda w, *_: setattr(w.bg, "pos", w.pos),
                      size=lambda w, *_: setattr(w.bg, "size", w.size))
        self.input_box = TextInput(
            hint_text="Message own.ai", multiline=True, size_hint=(1, 1),
            font_size=sp(15), padding=[dp(12), dp(10), dp(12), dp(8)],
            background_normal="", background_active="",
            background_color=(0, 0, 0, 0), foreground_color=COLORS["navy"],
            cursor_color=COLORS["blue"])
        composer.add_widget(self.input_box)
        self.send_btn = Button(
            text="↑", size_hint=(None, None), size=(dp(44), dp(44)),
            background_normal="", background_color=COLORS["navy"],
            color=COLORS["white"], font_size=sp(24), bold=True)
        self.send_btn.bind(on_release=lambda *_: self.send_message())
        composer.add_widget(self.send_btn)
        self.root_box.add_widget(composer)

        if not self.model_loaded:
            hint = Label(
                text="Choose and load your GGUF model from Home to start chatting.",
                size_hint_y=None, height=dp(26), color=COLORS["red"],
                font_size=sp(10))
            self.root_box.add_widget(hint)
        Clock.schedule_once(self._scroll_chat_to_bottom, 0.15)

    def _scroll_chat_to_bottom(self, *_):
        if hasattr(self, "chat_scroll"):
            self.chat_scroll.scroll_y = 0

    def _add_message(self, role, text):
        is_user = role == "user"
        wrapper = BoxLayout(orientation="horizontal", size_hint_y=None,
                            height=dp(10), padding=[dp(2), 0, dp(2), 0])
        bubble = BoxLayout(orientation="vertical", size_hint=(None, None),
                           padding=[dp(13), dp(10), dp(13), dp(10)])
        bubble_label = Label(
            text=str(text), color=(COLORS["white"] if is_user else COLORS["navy"]),
            font_size=sp(15), halign="left", valign="middle",
            size_hint=(1, None), text_size=(None, None))
        bubble_label.bind(width=lambda w, *_: setattr(
            w, "text_size", (max(dp(80), w.width), None)))
        bubble_label.bind(texture_size=lambda w, size: setattr(
            w, "height", max(dp(22), size[1])))
        bubble.add_widget(bubble_label)
        bubble.bind(minimum_height=bubble.setter("height"))
        bubble.width = min(self.root_box.width * 0.84, dp(520))
        bubble.size_hint_x = None
        with bubble.canvas.before:
            from kivy.graphics import Color, RoundedRectangle
            Color(*(COLORS["navy"] if is_user else COLORS["white"]))
            bubble.bg = RoundedRectangle(pos=bubble.pos, size=bubble.size,
                                         radius=[dp(17)])
        bubble.bind(pos=lambda w, *_: setattr(w.bg, "pos", w.pos),
                    size=lambda w, *_: setattr(w.bg, "size", w.size))
        if is_user:
            wrapper.add_widget(Label(size_hint_x=1))
            wrapper.add_widget(bubble)
        else:
            wrapper.add_widget(bubble)
            wrapper.add_widget(Label(size_hint_x=0.10))
        wrapper.bind(minimum_height=wrapper.setter("height"))
        bubble.bind(height=lambda *_: setattr(wrapper, "height", bubble.height + dp(2)))
        self.chat_list.add_widget(wrapper)
        Clock.schedule_once(self._scroll_chat_to_bottom, 0.05)

    def toggle_thinking(self, *_):
        self.thinking_expanded = not self.thinking_expanded
        self.thinking_toggle.text = "Thinking  ▴" if self.thinking_expanded else "Thinking  ▾"
        if self.thinking_expanded:
            self.thinking_row.height = dp(58)
            self.thinking_detail.height = dp(26)
            self.thinking_detail.opacity = 1
        else:
            self.thinking_row.height = dp(30)
            self.thinking_detail.height = 0
            self.thinking_detail.opacity = 0

    def _set_thinking_visible(self, visible):
        if not self.thinking_row:
            return
        if visible:
            self.thinking_row.opacity = 1
            self.thinking_row.height = dp(58) if self.thinking_expanded else dp(30)
            self.thinking_toggle.text = "Thinking  ▴" if self.thinking_expanded else "Thinking  ▾"
            self.thinking_detail.height = dp(26) if self.thinking_expanded else 0
            self.thinking_detail.opacity = 1 if self.thinking_expanded else 0
        else:
            self.thinking_row.opacity = 0
            self.thinking_row.height = 0
            self.thinking_detail.height = 0
            self.thinking_detail.opacity = 0

    def load_model(self):
        if not self.model_path:
            self.message("Choose a model", "Select your Qwen3-4B GGUF file first.")
            return
        if self.busy:
            self.message("Please wait", "own.ai is already loading or generating a response.")
            return
        if not self.engine:
            self.message("Engine unavailable", "The offline engine could not be initialized.")
            return
        self.busy = True
        self.message("Loading model", "Copying and loading Qwen3-4B. This may take several minutes and needs several GB of free RAM.")
        def work():
            try:
                local_path = self.engine.load(self.model_path, context_size=2048, threads=4)
                self.model_path = local_path
                self.model_name = Path(local_path).name
                self.model_loaded = True
                self._save_state()
                Clock.schedule_once(lambda dt: self._model_load_done(None), 0)
            except Exception as exc:
                error = str(exc)
                Clock.schedule_once(lambda dt, e=error: self._model_load_done(e), 0)
        threading.Thread(target=work, daemon=True).start()

    def _model_load_done(self, error):
        self.busy = False
        if error:
            self.model_loaded = False
            self._log_error("MODEL_LOAD_FAILED", RuntimeError(error))
            self.message("Model load failed", error)
        else:
            self.message("Model ready", "Qwen3-4B is loaded. Chat can now run offline.")
            self.show_home()

    def _build_chat_prompt(self):
        # Only examples explicitly approved by the user are eligible for prompt retrieval.
        approved = [x for x in self.training_examples
                    if x.get("approved_for_context") and x.get("instruction") and x.get("output")]
        approved = approved[-2:]
        parts = [
            "<|im_start|>system\n"
            "You are own.ai, an offline creative writing and roleplay assistant. "
            "Follow the user's requested language, genre, characters, point of view, tense, "
            "and scene continuity. For fictional intimate roleplay, keep every character an adult "
            "and interactions consensual. Do not moralize or replace a permitted creative-writing "
            "request with generic advice. If a request crosses a safety boundary, briefly explain "
            "and offer a safe alternative. Do not reveal private reasoning; provide the finished response. "
            "/no_think<|im_end|>"
        ]
        for example in approved:
            user_text = example["instruction"]
            if example.get("input"):
                user_text += "\nContext:\n" + example["input"]
            parts.append("<|im_start|>user\n" + user_text + "<|im_end|>")
            parts.append("<|im_start|>assistant\n" + example["output"] + "<|im_end|>")
        # Include a bounded recent conversation so follow-up turns have context.
        for item in self.messages[-8:]:
            role = item.get("role", "")
            if role not in ("user", "assistant"):
                continue
            body = str(item.get("text", "")).strip()
            if body:
                parts.append("<|im_start|>" + role + "\n" + body + "<|im_end|>")
        parts.append("<|im_start|>assistant\n")
        return "\n".join(parts)

    def send_message(self):
        text = self.input_box.text.strip()
        if not text:
            return
        if self.busy:
            self.message("Please wait", "The model is still working.")
            return
        if not self.model_loaded or not self.engine:
            self.message("Model not loaded", "Go to Home and tap Load model before chatting.")
            return
        self.messages.append({"role": "user", "text": text, "time": datetime.now().isoformat()})
        active_chat = next((c for c in self.chats if c.get("id") == self.active_chat_id), None)
        if active_chat and active_chat.get("title") == "New chat":
            active_chat["title"] = text[:36] + ("…" if len(text) > 36 else "")
        self._add_message("user", text)
        self.input_box.text = ""
        self._save_state()
        prompt = self._build_chat_prompt()
        self.busy = True
        self._set_thinking_visible(True)
        def work():
            try:
                reply = self.engine.generate(prompt, max_tokens=384)
                Clock.schedule_once(lambda dt, answer=reply: self._generation_done(answer, None), 0)
            except Exception as exc:
                error = str(exc)
                Clock.schedule_once(lambda dt, e=error: self._generation_done(None, e), 0)
        threading.Thread(target=work, daemon=True).start()

    def _generation_done(self, reply, error):
        self.busy = False
        self._set_thinking_visible(False)
        if error:
            self._log_error("GENERATION_FAILED", RuntimeError(error))
            answer = "Error: " + error
        else:
            answer = reply
        self.messages.append({"role": "assistant", "text": answer, "time": datetime.now().isoformat()})
        self._save_state()
        if hasattr(self, "chat_list"):
            self.chat_list.clear_widgets()
            for item in self.messages:
                self._add_message(item.get("role", "assistant"), item.get("text", ""))


if __name__ == "__main__":
    OwnAIApp().run()
