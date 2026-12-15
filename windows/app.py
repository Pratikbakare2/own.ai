from flask import Flask, jsonify, render_template, request
from pathlib import Path
from llama_cpp import Llama
import json, os, threading, webbrowser, uuid, re, base64, urllib.request, urllib.error
from datetime import datetime

BASE = Path(__file__).resolve().parent
DATA = BASE / "data"
DATA.mkdir(exist_ok=True)
STATE_FILE = DATA / "state.json"
app = Flask(__name__)
app.config["MAX_CONTENT_LENGTH"] = 20 * 1024 * 1024
lock = threading.RLock()
llm = None
model_path = ""
chats = {}
active_chat_id = None
history = []

def new_chat_record(title="New chat"):
    chat_id = uuid.uuid4().hex
    return {"id": chat_id, "title": title, "created_at": datetime.now().isoformat(timespec="seconds"),
            "updated_at": datetime.now().isoformat(timespec="seconds"), "messages": []}

def sync_history():
    global history
    record = chats.get(active_chat_id) if active_chat_id else None
    history = record.get("messages", []) if record else []

def save_state():
    DATA.mkdir(exist_ok=True)
    STATE_FILE.write_text(json.dumps({
        "model_path": model_path, "active_chat_id": active_chat_id, "chats": chats
    }, ensure_ascii=False, indent=2), encoding="utf-8")

def load_state():
    global model_path, chats, active_chat_id, history
    try:
        state = json.loads(STATE_FILE.read_text(encoding="utf-8"))
        model_path = state.get("model_path", "")
        if isinstance(state.get("chats"), dict) and state["chats"]:
            chats = state["chats"]
            active_chat_id = state.get("active_chat_id") or next(iter(chats))
        else:
            old = state.get("history", [])
            record = new_chat_record("Previous chat" if old else "New chat")
            record["messages"] = old[-200:]
            first = next((m.get("content", "") for m in old if m.get("role") == "user"), "")
            if first:
                record["title"] = first.replace("\\n", " ")[:48]
            chats = {record["id"]: record}
            active_chat_id = record["id"]
    except Exception:
        chats = {}
    if not chats:
        record = new_chat_record()
        chats[record["id"]] = record
        active_chat_id = record["id"]
    if active_chat_id not in chats:
        active_chat_id = next(iter(chats))
    sync_history()

def list_chat_data():
    return sorted(
        [{"id": c["id"], "title": c.get("title", "New chat"),
          "updated_at": c.get("updated_at", "")} for c in chats.values()],
        key=lambda x: x["updated_at"], reverse=True
    )

@app.get("/")
def index():
    return render_template("index.html")

@app.get("/api/status")
def status():
    return jsonify({"loaded": llm is not None, "model": Path(model_path).name if model_path else "", "path": model_path})

@app.get("/api/chats")
def get_chats():
    with lock:
        sync_history()
        return jsonify({"chats": list_chat_data(), "active_chat_id": active_chat_id,
                        "messages": chats[active_chat_id]["messages"]})

@app.post("/api/chats/new")
def create_chat():
    global active_chat_id
    with lock:
        record = new_chat_record()
        chats[record["id"]] = record
        active_chat_id = record["id"]
        sync_history()
        save_state()
        return jsonify({"ok": True, "chats": list_chat_data(),
                        "active_chat_id": active_chat_id, "messages": []})

@app.post("/api/chats/select")
def select_chat():
    global active_chat_id
    chat_id = (request.json or {}).get("chat_id", "")
    with lock:
        if chat_id not in chats:
            return jsonify({"error": "Chat not found"}), 404
        active_chat_id = chat_id
        sync_history()
        save_state()
        return jsonify({"ok": True, "active_chat_id": active_chat_id,
                        "messages": chats[chat_id]["messages"]})

@app.delete("/api/chats/<chat_id>")
def remove_chat(chat_id):
    global active_chat_id
    with lock:
        if chat_id not in chats:
            return jsonify({"error": "Chat not found"}), 404
        del chats[chat_id]
        if not chats:
            record = new_chat_record()
            chats[record["id"]] = record
        if active_chat_id == chat_id:
            active_chat_id = next(iter(chats))
        sync_history()
        save_state()
        return jsonify({"ok": True, "chats": list_chat_data(),
                        "active_chat_id": active_chat_id,
                        "messages": chats[active_chat_id]["messages"]})

@app.post("/api/browse")
def browse():
    try:
        import tkinter as tk
        from tkinter import filedialog
        root = tk.Tk(); root.withdraw(); root.attributes("-topmost", True)
        chosen = filedialog.askopenfilename(title="Select a GGUF model", filetypes=[("GGUF model", "*.gguf"), ("All files", "*.*")])
        root.destroy()
        return jsonify({"path": chosen})
    except Exception as exc:
        return jsonify({"error": str(exc)}), 500

@app.post("/api/load")
def load_model():
    global llm, model_path
    path = (request.json or {}).get("path", "").strip().strip('"')
    if not path or not Path(path).is_file() or Path(path).suffix.lower() != ".gguf":
        return jsonify({"error": "Select an existing .gguf file."}), 400
    try:
        with lock:
            llm = None
            model_path = path
            # 1.5B Q4 is recommended for 8 GB RAM. 4B may be slow or memory constrained.
            llm = Llama(model_path=path, n_ctx=4096, n_threads=4, n_batch=128, verbose=False)
            save_state()
        return jsonify({"ok": True, "model": Path(path).name})
    except Exception as exc:
        llm = None
        return jsonify({"error": str(exc)}), 500

@app.post("/api/chat")
def chat():
    prompt = (request.json or {}).get("message", "").strip()
    if not prompt:
        return jsonify({"error": "Type a message first."}), 400
    if llm is None:
        return jsonify({"error": "Load a GGUF model first."}), 400

    system_prompt = (
        "You are own.ai, a helpful creative writing and roleplay assistant. Follow the user's "
        "requested genre, characters, point of view and continuity. Keep fictional characters "
        "adults and interactions consensual. Never output private reasoning or <think> tags. "
        "Return the finished answer only. Be thorough and complete."
    )
    with lock:
        sync_history()
        messages = [{"role": "system", "content": system_prompt}]
        messages.extend(history[-8:])  # Only the selected conversation is ever added to the prompt.
        messages.append({"role": "user", "content": prompt})
        try:
            parts = []
            finish_reason = ""
            # Up to 4 passes of 1,536 tokens each; bounded by the 4,096-token context window.
            for pass_number in range(4):
                result = llm.create_chat_completion(
                    messages=messages, max_tokens=1536, temperature=0.8,
                    top_p=0.9, repeat_penalty=1.1
                )
                choice = result["choices"][0]
                chunk = (choice.get("message", {}).get("content") or "").strip()
                finish_reason = choice.get("finish_reason", "")
                if chunk:
                    parts.append(chunk)
                    messages.append({"role": "assistant", "content": chunk})
                if finish_reason != "length" or not chunk:
                    break
                messages.append({"role": "user", "content":
                    "Continue exactly where you stopped. Do not repeat previous text. Finish the answer."})

            answer = "\\n\\n".join(parts).strip()
            # Remove hidden model reasoning, including an unfinished think block.
            answer = re.sub(r"<think>.*?</think>", "", answer, flags=re.I | re.S)
            answer = re.sub(r"<think>.*$", "", answer, flags=re.I | re.S)
            answer = re.sub(r"</?think>", "", answer, flags=re.I).strip()
            answer = re.sub(r"<reasoning_summary>.*?</reasoning_summary>", "", answer, flags=re.I | re.S).strip()
            if not answer:
                answer = "The model returned no visible answer. Please try again."

            record = chats[active_chat_id]
            record["messages"].extend([
                {"role": "user", "content": prompt},
                {"role": "assistant", "content": answer}
            ])
            record["messages"] = record["messages"][-200:]
            record["updated_at"] = datetime.now().isoformat(timespec="seconds")
            if record["title"] == "New chat":
                record["title"] = prompt.replace("\\n", " ")[:48] or "New chat"
            sync_history()
            save_state()
            return jsonify({"answer": answer, "truncated": finish_reason == "length"})
        except Exception as exc:
            return jsonify({"error": str(exc)}), 500

@app.post("/api/new")
def new_chat():
    # Backward compatibility with the earlier frontend.
    return create_chat()

@app.post("/api/image")
def generate_image():
    prompt = (request.json or {}).get("prompt", "").strip()
    if not prompt:
        return jsonify({"error": "Enter an image description first."}), 400
    payload = {
        "prompt": prompt,
        "negative_prompt": (request.json or {}).get("negative_prompt", ""),
        "image_width": 512,
        "image_height": 512,
        "inference_steps": 1,
        "guidance_scale": 1.0,
        "number_of_images": 1,
        "use_openvino": False,
        "use_lcm_lora": False,
        "use_offline_model": False,
        "use_tiny_auto_encoder": True,
        "diffusion_task": "text_to_image",
        "use_safety_checker": True
    }
    try:
        req = urllib.request.Request(
            "http://127.0.0.1:8000/api/generate",
            data=json.dumps(payload).encode("utf-8"),
            headers={"Content-Type": "application/json"},
            method="POST"
        )
        with urllib.request.urlopen(req, timeout=900) as response:
            result = json.loads(response.read().decode("utf-8"))
        images = result.get("images") or []
        if not images:
            return jsonify({"error": result.get("error") or "Image engine returned no image."}), 502
        raw = base64.b64decode(images[0])
        output_dir = DATA / "generated_images"
        output_dir.mkdir(parents=True, exist_ok=True)
        filename = "ownai_" + datetime.now().strftime("%Y%m%d_%H%M%S") + ".jpg"
        (output_dir / filename).write_bytes(raw)
        return jsonify({"image": "data:image/jpeg;base64," + images[0],
                        "filename": filename, "latency": result.get("latency")})
    except urllib.error.URLError as exc:
        return jsonify({"error": "Offline image engine is not running. Start FastSD CPU API on port 8000 first. " + str(exc)}), 503
    except Exception as exc:
        return jsonify({"error": str(exc)}), 500

@app.post("/api/import")
def import_data():
    file = request.files.get("file")
    if not file or not file.filename.lower().endswith((".json", ".jsonl", ".ndjson")):
        return jsonify({"error":"Choose a .json, .jsonl or .ndjson file."}), 400
    rows = []
    try:
        if file.filename.lower().endswith((".jsonl", ".ndjson")):
            for line in file.stream:
                if not line.strip(): continue
                item = json.loads(line.decode("utf-8-sig"))
                if isinstance(item, str): story = item
                elif isinstance(item, dict):
                    story = next((item.get(k) for k in ("story","text","content","output","completion","response","body") if isinstance(item.get(k),str) and item.get(k).strip()), "")
                    if not story and isinstance(item.get("messages"), list):
                        story = "\n\n".join(str(m.get("content","")) for m in item["messages"] if isinstance(m,dict) and m.get("role") in ("assistant","gpt"))
                else: story = ""
                if story: rows.append({"instruction":"Write or continue a fictional story in the requested style.","input":"","output":story})
                if len(rows) >= 2000: break
        else:
            data = json.load(file)
            data = data.get("examples", data.get("data", [])) if isinstance(data,dict) else data
            for item in data if isinstance(data,list) else []:
                if isinstance(item,dict) and item.get("output", item.get("answer", item.get("response"))):
                    rows.append({"instruction":item.get("instruction",item.get("question",item.get("prompt",""))),"input":item.get("input",""),"output":item.get("output",item.get("answer",item.get("response")) )})
                if len(rows) >= 2000: break
        out = DATA / "training_data.json"
        existing = json.loads(out.read_text(encoding="utf-8")) if out.exists() else []
        existing.extend(rows)
        out.write_text(json.dumps(existing,ensure_ascii=False,indent=2),encoding="utf-8")
        return jsonify({"imported":len(rows),"total":len(existing)})
    except Exception as exc:
        return jsonify({"error":str(exc)}),400

if __name__ == "__main__":
    load_state()
    webbrowser.open("http://127.0.0.1:7860")
    app.run(host="127.0.0.1", port=7860, debug=False, threaded=True)
