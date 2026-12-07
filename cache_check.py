#!/usr/bin/env python3
"""cache_check.py - does the server's prompt cache help an agent-like conversation?

Per prompt size (16k, 64k): turn 1 = a fresh long prompt (random first line, so nothing is cached), turn 2 = the same
conversation + the model's reply + a short new question (what an agent's next round looks like), turn 3 = turn 2 sent
again unchanged. Prints time to first token for each; a working cache shows as turn 2/3 << turn 1.

  ENGINE_URL=http://127.0.0.1:8080 ENGINE_MODEL=<id from /v1/models> CORPUS=some-text.txt OUT=results/x python3 cache_check.py
  ENGINE_KEY (optional bearer key), SIZES (default 16384,65536). CORPUS: as for engine_speed.py.
"""
import json, os, random, string, time, urllib.request

URL = os.environ["ENGINE_URL"].rstrip("/") + "/v1/chat/completions"
KEY = os.environ.get("ENGINE_KEY", "none")
MODEL = os.environ["ENGINE_MODEL"]
OUT = os.environ.get("OUT") or "results/%s-cache-%s" % (time.strftime("%y%m%d"), MODEL)
CORPUS = os.environ["CORPUS"]
SIZES = [int(s) for s in os.environ.get("SIZES", "16384,65536").split(",")]
CPT = 3.6
os.makedirs(OUT, exist_ok=True)
text = open(CORPUS, errors="replace").read()


def ask(messages):
    body = {"model": MODEL, "max_tokens": 64, "temperature": 0, "stream": True,
            "stream_options": {"include_usage": True}, "messages": messages}
    req = urllib.request.Request(URL, json.dumps(body).encode(),
                                 {"Content-Type": "application/json", "Authorization": "Bearer " + KEY})
    t0, first, reply, usage = time.time(), None, "", {}
    with urllib.request.urlopen(req, timeout=1800) as r:
        for raw in r:
            line = raw.decode("utf-8", "replace").strip()
            if not line.startswith("data:") or line == "data: [DONE]":
                continue
            d = json.loads(line[5:])
            usage = d.get("usage") or usage
            for c in d.get("choices") or []:
                delta = c.get("delta") or {}
                if delta.get("content") or delta.get("reasoning_content") or delta.get("reasoning"):
                    first = first or time.time()
                    reply += delta.get("content") or ""
    return {"ttft_s": round(first - t0, 2) if first else None, "prompt_tokens": usage.get("prompt_tokens"),
            "cached_tokens": (usage.get("prompt_tokens_details") or {}).get("cached_tokens"),
            "wall_s": round(time.time() - t0, 2)}, reply


rows = []
for size in SIZES:
    want = int((size - 40) * CPT)
    doc = (text * (want // len(text) + 1))[:want]
    msgs = [{"role": "user", "content": "Session " + "".join(random.choices(string.ascii_lowercase + string.digits, k=24))
             + ".\n\n" + doc + "\n\nIn one sentence, what kind of text is above?"}]
    r1, reply = ask(msgs)
    msgs2 = msgs + [{"role": "assistant", "content": reply or "It is a document."},
                    {"role": "user", "content": "Name one license or project mentioned near the start, in a few words."}]
    r2, _ = ask(msgs2)
    r3, _ = ask(msgs2)
    for turn, r in (("1 fresh", r1), ("2 next turn", r2), ("3 same again", r3)):
        row = {"size": size, "turn": turn, **r}
        rows.append(row)
        print(f"{size:6} {turn:13} ttft {r['ttft_s']} s  prompt {r['prompt_tokens']}  cached {r['cached_tokens']}", flush=True)
with open(os.path.join(OUT, "cache.jsonl"), "w") as f:
    for row in rows:
        f.write(json.dumps(row) + "\n")
