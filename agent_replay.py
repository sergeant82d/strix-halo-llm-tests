#!/usr/bin/env python3
"""agent_replay.py - replay real agent research jobs as tool-calling sessions against an OpenAI-compatible server,
at different reasoning-effort settings and round limits.

Each job in jobs/*.json is a fixture: messages + tool schemas + a grading list (grading is done by hand afterwards).
The model gets real, read-only tools:
  web_search(query, limit)  DuckDuckGo lite results (title, url, snippet)
  web_extract(urls)         GET each public URL, HTML -> text, 6000 chars each (private/LAN addresses refused)
  search_files(pattern, path) / read_file(path)   only if NOTES_DIR is set: regex search / read of .md files
                            inside that folder, read-only (for a notes-lookup job of your own, see examples/)
Search is paced (at most one live search per 5 s) and every result page is cached in ddg-cache.json and reused for
the same query, so later arms see the same results. A blocked/empty search page stops that run as search_blocked.
At the round limit the model gets one last call with no tools and "answer now" (forced=True in the results).

  ENGINE_URL=http://127.0.0.1:8080 ENGINE_MODEL=<id> python3 agent_replay.py results/effort.jsonl
  env: ENGINE_KEY (optional), JOBS_DIR (default ./jobs), NOTES_DIR (optional), JOBS=research-ssd-health,... (default all in jobs/), ARMS=medium-r15,... (default all)
Thinking is requested with "enable_thinking": true and "reasoning_effort" (no field = the server's default).
"""
import html, json, os, re, sys, time, urllib.parse, urllib.request

URL = os.environ["ENGINE_URL"].rstrip("/") + "/v1/chat/completions"
KEY = os.environ.get("ENGINE_KEY", "none")
MODEL = os.environ["ENGINE_MODEL"]
ONLY = [j for j in os.environ.get("JOBS", "").split(",") if j]   # e.g. JOBS=research-esp32-rtsp,research-ssd-health
ARMS_ENV = os.environ.get("ARMS")                                  # e.g. ARMS=medium-r15
FIX = os.environ.get("JOBS_DIR") or os.path.join(os.path.dirname(os.path.abspath(__file__)), "jobs")
NOTES = os.path.realpath(os.environ["NOTES_DIR"]) if os.environ.get("NOTES_DIR") else ""   # optional, read-only
OUT = sys.argv[1] if len(sys.argv) > 1 else "agent-replay.jsonl"
ARMS = [("xhigh-r15", {}, 15), ("medium-r15", {"reasoning_effort": "medium"}, 15), ("xhigh-r10", {}, 10),
        ("medium-r10", {"reasoning_effort": "medium"}, 10), ("medium-r6", {"reasoning_effort": "medium"}, 6),
        ("high-r15", {"reasoning_effort": "high"}, 15)]
UA = "Mozilla/5.0 (X11; Linux x86_64) agent-replay"
CACHE_F, PACE = os.environ.get("DDG_CACHE", "ddg-cache.json"), 5.0
CACHE = json.load(open(CACHE_F)) if os.path.exists(CACHE_F) else {}
LAST = [0.0]


class Blocked(Exception):
    pass


def ddg(query):
    """DuckDuckGo lite page for a query: cached, paced, one retry after 60 s; raises Blocked if still no results page."""
    k = " ".join(query.lower().split())
    if k in CACHE:
        return CACHE[k]
    for wait in (0, 60):
        time.sleep(max(0, PACE - (time.time() - LAST[0])) + wait)
        page = get_raw("https://lite.duckduckgo.com/lite/?q=" + urllib.parse.quote_plus(query))
        LAST[0] = time.time()
        if "result-link" in page or re.search(r"No (more )?results", page):
            CACHE[k] = page
            json.dump(CACHE, open(CACHE_F, "w"))
            return page
    raise Blocked(query)


def get(url, n=6000):
    if not re.match(r"^https?://", url) or re.match(r"^https?://(192\.168\.|10\.|127\.|localhost)", url):
        return "refused: only public http(s) pages"
    try:
        raw = urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": UA}), timeout=20).read(2_000_000)
        t = raw.decode("utf-8", "replace")
        t = re.sub(r"(?is)<(script|style|noscript)[^>]*>.*?</\1>", " ", t)
        t = html.unescape(re.sub(r"(?s)<[^>]+>", " ", t))
        return re.sub(r"\s+", " ", t).strip()[:n]
    except Exception as e:
        return f"fetch failed: {type(e).__name__}"


def tool(name, args):
    if name == "web_extract":
        return "\n\n".join(f"== {u}\n{get(u)}" for u in (args.get("urls") or [])[:4])
    if name == "web_search":
        page = ddg(str(args.get("query", "")))
        links = re.findall(r'<a[^>]+href="([^"]+)"[^>]*class=.result-link.[^>]*>(.*?)</a>', page, re.S)
        snips = re.findall(r"class=.result-snippet.[^>]*>(.*?)</td>", page, re.S)
        out = []
        for i, (u, t) in enumerate(links[:int(args.get("limit") or 6)]):
            if "uddg=" in u:
                u = urllib.parse.unquote(re.search(r"uddg=([^&]+)", u).group(1))
            s = re.sub(r"<[^>]+>", "", snips[i]) if i < len(snips) else ""
            out.append(f"{i+1}. {html.unescape(re.sub(r'<[^>]+>', '', t)).strip()} - {u}\n   {html.unescape(s).strip()}")
        return "\n".join(out) or "no results"
    if name in ("search_files", "read_file"):
        if not NOTES:
            return "refused: no NOTES_DIR set"
        p = os.path.realpath(os.path.join(NOTES, str(args.get("path") or "").lstrip("/")))
        if not p.startswith(NOTES):
            return "refused: outside the notes"
        if name == "read_file":
            try:
                return open(p, encoding="utf-8", errors="replace").read()[:8000]
            except Exception as e:
                return f"read failed: {type(e).__name__}"
        rx, hits = str(args.get("pattern", "")), []
        for root, dirs, files in os.walk(p if os.path.isdir(p) else NOTES):
            dirs[:] = [d for d in dirs if not d.startswith(".")]
            for f in files:
                if not f.endswith(".md"):
                    continue
                fp = os.path.join(root, f)
                try:
                    for n, line in enumerate(open(fp, encoding="utf-8", errors="replace"), 1):
                        if re.search(rx, line, re.I):
                            hits.append(f"{os.path.relpath(fp, NOTES)}:{n}: {line.strip()[:200]}")
                            if len(hits) >= 40:
                                return "\n".join(hits)
                except re.error:
                    return "bad pattern"
                except OSError:
                    pass
        return "\n".join(hits) or "no matches"
    return f"unknown tool {name}"


def get_raw(url):
    try:
        return urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": UA}), timeout=20).read().decode("utf-8", "replace")
    except Exception:
        return ""


def call(msgs, tools, extra):
    body = {"model": MODEL, "temperature": 0, "max_tokens": 16384, "enable_thinking": True, "messages": msgs, **extra}
    if tools:
        body["tools"] = tools
    req = urllib.request.Request(URL, json.dumps(body).encode(), {"Content-Type": "application/json", "Authorization": "Bearer " + KEY})
    return json.load(urllib.request.urlopen(req, timeout=1200))


def run(job, arm, extra, limit):
    msgs, tools = list(job["messages"]), job.get("tools") or []
    t0, calls, tcalls, think, rec = time.time(), 0, 0, [], {"job": job["job"], "arm": arm}
    try:
        for rnd in range(limit + 1):
            last = rnd == limit
            if last:
                msgs.append({"role": "user", "content": "Round limit reached. Answer now with what you have; no more tools."})
            d = call(msgs, [] if last else tools, extra)
            calls += 1
            u = d.get("usage") or {}
            think.append((u.get("completion_tokens_details") or {}).get("reasoning_tokens") or 0)
            m = d["choices"][0]["message"]
            tc = m.get("tool_calls") or []
            msgs.append({"role": "assistant", "content": m.get("content") or "", **({"tool_calls": tc} if tc else {})})
            if not tc:
                rec.update(finished=True, forced=last, answer=(m.get("content") or "")[:3000],
                           finish=d["choices"][0].get("finish_reason"))
                break
            if last:
                rec.update(finished=False, forced=True, answer="still calling tools after the limit")
                break
            for c in tc:
                tcalls += 1
                try:
                    a = json.loads(c["function"].get("arguments") or "{}")
                except ValueError:
                    a = {}
                msgs.append({"role": "tool", "tool_call_id": c.get("id"), "content": tool(c["function"]["name"], a)})
    except Blocked as e:
        rec.update(finished=False, search_blocked=True, answer=f"search blocked: {e}"[:300])
    except Exception as e:
        rec.update(finished=False, answer=f"error {type(e).__name__}: {e}"[:300])
    rec.update(model_calls=calls, tool_calls=tcalls, think_sum=sum(think), think_max=max(think or [0]),
               secs=round(time.time() - t0, 1))
    return rec


def main():
    jobs = [json.load(open(os.path.join(FIX, f))) for f in sorted(os.listdir(FIX)) if f.endswith(".json")]
    jobs = [j for j in jobs if not ONLY or j["job"] in ONLY]
    arms = [a for a in ARMS if not ARMS_ENV or a[0] in ARMS_ENV.split(",")]
    for job in jobs:
        for arm, extra, limit in arms:
            r = run(job, arm, extra, limit)
            with open(OUT, "a") as f:
                f.write(json.dumps(r) + "\n")
            print(f"{r['job']:18} {arm:13} calls {r['model_calls']:2} tools {r['tool_calls']:2} think {r['think_sum']:6}"
                  f" (max {r['think_max']:5}) {r['secs']:6} s  {'BLOCKED' if r.get('search_blocked') else 'forced' if r.get('forced') else 'OK' if r.get('finished') else 'NOT FINISHED'}", flush=True)


if __name__ == "__main__":
    main()
