#!/usr/bin/env python3
"""humaneval_run.py - HumanEval+ (EvalPlus 0.3.1) code generation against an OpenAI-compatible server.

164 problems, thinking off (chat_template_kwargs enable_thinking false), temperature 0, max_tokens 1024.
  pip install evalplus==0.3.1
  OPENAI_API_KEY=none python3 humaneval_run.py <label> <base_url ending in /v1> <model>
  env: MAX_TOKENS (1024), ID_RANGE "0,3" (a quick try), OUT (default results/<yymmdd>-humaneval-<label>)
Only generates the answers. Scoring RUNS the model's code: do it apart, with no network (humaneval_score.sh).
Writes OUT/timing.jsonl (seconds and tokens per problem) and OUT/summary.json.
"""
import json, os, sys, time

from evalplus.codegen import run_codegen
from evalplus.gen.util import openai_request
from evalplus.provider import base

label, url = sys.argv[1], sys.argv[2]
model = sys.argv[3]
MAXT = int(os.environ.get("MAX_TOKENS", "1024"))
out = os.environ.get("OUT") or f"results/{time.strftime('%y%m%d')}-humaneval-{label}"
os.makedirs(out, exist_ok=True)
tlog = open(os.path.join(out, "timing.jsonl"), "a")

_init = base.DecoderBase.__init__
def init(self, *a, **k):
    _init(self, *a, **k)
    self.max_new_tokens = MAXT                      # EvalPlus has no flag for it (default 768)
base.DecoderBase.__init__ = init

_req = openai_request.make_request
def req(*a, **k):
    k.setdefault("extra_body", {"chat_template_kwargs": {"enable_thinking": False}})
    t = time.time()
    r = _req(*a, **k)
    u = getattr(r, "usage", None)
    tlog.write(json.dumps({"s": round(time.time() - t, 3), "out_tokens": getattr(u, "completion_tokens", None),
                           "finish": r.choices[0].finish_reason}) + "\n"); tlog.flush()
    return r
openai_request.make_request = req                    # make_auto_request looks it up at call time

ids = [int(x) for x in os.environ["ID_RANGE"].split(",")] if os.environ.get("ID_RANGE") else None
t0 = time.time()
samples = run_codegen(model=model, dataset="humaneval", root=out, greedy=True, backend="openai", base_url=url,
                      id_range=ids)
rows = [json.loads(l) for l in open(os.path.join(out, "timing.jsonl"))]
json.dump({"label": label, "url": url, "model": model, "max_tokens": MAXT, "samples": samples,
           "problems_timed": len(rows), "wall_s": round(time.time() - t0, 1),
           "mean_s_per_problem": round(sum(r["s"] for r in rows) / max(1, len(rows)), 2),
           "hit_token_limit": sum(1 for r in rows if r["finish"] == "length")},
          open(os.path.join(out, "summary.json"), "w"), indent=1)
print(open(os.path.join(out, "summary.json")).read())
