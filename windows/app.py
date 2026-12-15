from flask import Flask, jsonify, render_template, request
from pathlib import Path
from llama_cpp import Llama
import json, os, threading, webbrowser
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
history = []

def load_state():
    global model_path, history
    try:
        state = json.loads(STATE_FILE.read_text(encoding="utf-8"))
        model_path = state.get("model_path", "")
        history = state.get("history", [])[-100:]
    except Exception:
        pass

def save_state():
    STATE_FILE.write_text(json.dumps({"model_path": model_path, "history": history[-100:]}, ensure_ascii=False, indent=2), encoding="utf-8")

@app.get("/")
def index():
    return render_template("index.html")

@app.get("/api/status")
def status():
    return jsonify({"loaded": llm is not None, "model": Path(model_path).name if model_path else "", "path": model_path})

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
    global history
    prompt = (request.json or {}).get("message", "").strip()
    enable_thinking = bool((request.json or {}).get("enable_thinking", False))
    if not prompt:
        return jsonify({"error": "Type a message first."}), 400
    if llm is None:
        return jsonify({"error": "Load a GGUF model first."}), 400
    messages = [{"role": "system", "content": "You are own.ai, a creative writing and roleplay assistant. Follow the user's requested genre, characters, point of view and continuity. Keep fictional characters adults and interactions consensual. Never output private reasoning, analysis, or <think> tags. Provide only the finished answer. Keep responses complete and continue naturally when the user asks for more."}]
    with lock:
        recent = history[-12:]
        messages.extend(recent)
        model_prompt = prompt
        messages.append({"role": "user", "content": model_prompt})
        try:
            result = llm.create_chat_completion(messages=messages, max_tokens=1024, temperature=0.8, top_p=0.9)
            answer = result["choices"][0]["message"]["content"].strip()
            import re
            # Never display raw model reasoning. Some Qwen builds put it in <think> tags.
            answer = re.sub(r"<think>.*?</think>", "", answer, flags=re.IGNORECASE | re.DOTALL).strip()
            summary_match = re.search(r"<reasoning_summary>(.*?)</reasoning_summary>", answer, flags=re.IGNORECASE | re.DOTALL)
            reasoning_summary = summary_match.group(1).strip() if summary_match else ""
            if summary_match:
                answer = (answer[:summary_match.start()] + answer[summary_match.end():]).strip()
            answer = re.sub(r"</?think>", "", answer, flags=re.IGNORECASE).strip()
            history.extend([{"role":"user","content":model_prompt},{"role":"assistant","content":answer}])
            history = history[-100:]
            save_state()
            return jsonify({"answer": answer, "reasoning_summary": reasoning_summary})
        except Exception as exc:
            return jsonify({"error": str(exc)}), 500

@app.post("/api/new")
def new_chat():
    global history
    with lock:
        history = []
        save_state()
    return jsonify({"ok": True})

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
