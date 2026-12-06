#!/usr/bin/env python3
"""engine_speed.py - the same speed test for any OpenAI-compatible server.

Measures from the STREAMED reply, so every engine is timed the same way:
  prefill tok/s = prompt tokens / time to the first streamed token (thinking or answer)
  decode tok/s  = (generated tokens - 1) / (last token time - first token time)
Sizes 1k / 16k / 64k tokens, 1 and 3 requests at once (2 repeats below 64k). Each prompt starts with a fresh random
line, so no prompt cache can serve it. max_tokens 256, temperature 0. Writes OUT/results.jsonl and OUT/summary.txt.

  ENGINE_URL=http://127.0.0.1:8080 ENGINE_MODEL=<id from /v1/models> CORPUS=some-text.txt OUT=results/x python3 engine_speed.py
  ENGINE_KEY (optional bearer key), SIZES (default 1024,16384,65536)
CORPUS: any plain-text file of ~250 KB or more (it is repeated to fill the larger prompts).
"""
import json, os, random, statistics, string, time, urllib.request
from concurrent.futures import ThreadPoolExecutor

URL = os.environ["ENGINE_URL"].rstrip("/") + "/v1/chat/completions"
KEY = os.environ.get("ENGINE_KEY", "none")
MODEL = os.environ["ENGINE_MODEL"]
OUT = os.environ.get("OUT") or "results/%s-speed-%s" % (time.strftime("%y%m%d"), MODEL)
CORPUS = os.environ["CORPUS"]
SIZES = [int(s) for s in os.environ.get("SIZES", "1024,16384,65536").split(",")]
CPT = 3.6
os.makedirs(OUT, exist_ok=True)
text = open(CORPUS, errors="replace").read()


def filler(tokens):
    want = int(tokens * CPT)
    return (text * (want // len(text) + 1))[:want]


def one(size, par):
    prompt = ("Session " + "".join(random.choices(string.ascii_lowercase + string.digits, k=24)) + ".\n\n"
              + filler(size - 40) + "\n\nIn one sentence, what kind of text is above?")
    body = {"model": MODEL, "max_tokens": 256, "temperature": 0, "stream": True,
            "stream_options": {"include_usage": True}, "messages": [{"role": "user", "content": prompt}]}
    req = urllib.request.Request(URL, json.dumps(body).encode(),
                                 {"Content-Type": "application/json", "Authorization": "Bearer " + KEY})
    t0, first, last, chunks, usage = time.time(), None, None, 0, {}
    try:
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
                        now = time.time()
                        first = first or now
                        last = now
                        chunks += 1
    except Exception as e:
        return {"size": size, "par": par, "error": f"{type(e).__name__}: {e}"[:200]}
    pt = usage.get("prompt_tokens") or size
    gt = usage.get("completion_tokens") or chunks
    rec = {"size": size, "par": par, "prompt_tokens": pt, "gen_tokens": gt, "wall_s": round(time.time() - t0, 2),
           "ttft_s": round(first - t0, 2) if first else None,
           "prefill_tps": round(pt / (first - t0), 1) if first else None,
           "decode_tps": round((gt - 1) / (last - first), 1) if first and last and last > first and gt > 1 else None}
    return rec


def main():
    rows = []
    for par in (1, 3):
        for size in SIZES:
            for _ in range(1 if size >= 65536 else 2):
                with ThreadPoolExecutor(par) as ex:
                    got = list(ex.map(lambda _: one(size, par), range(par)))
                for g in got:
                    g["model"] = MODEL
                    with open(os.path.join(OUT, "results.jsonl"), "a") as f:
                        f.write(json.dumps(g) + "\n")
                rows += got
                ok = [g for g in got if "error" not in g]
                print("%s %s %3dk x%d  prefill %s  decode %s%s" % (
                    time.strftime("%H:%M:%S"), MODEL, size // 1024, par,
                    "/".join(str(g["prefill_tps"]) for g in ok), "/".join(str(g["decode_tps"]) for g in ok),
                    "  ERRORS: " + "; ".join(g["error"] for g in got if "error" in g) if len(ok) < len(got) else ""),
                    flush=True)
    out = []
    for par in (1, 3):
        for size in SIZES:
            s = [r for r in rows if r["par"] == par and r["size"] == size and r.get("decode_tps") and r.get("prefill_tps")]
            if s:
                out.append("%s %3dk x%d  prefill %7.1f  decode %5.1f tok/s  ttft %5.1f s (n=%d)" % (
                    MODEL, size // 1024, par, statistics.mean(r["prefill_tps"] for r in s),
                    statistics.mean(r["decode_tps"] for r in s), statistics.mean(r["ttft_s"] for r in s), len(s)))
    with open(os.path.join(OUT, "summary.txt"), "a") as f:
        f.write("\n".join(out) + "\n")
    print("\n".join(out))


if __name__ == "__main__":
    main()
