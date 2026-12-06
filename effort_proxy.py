#!/usr/bin/env python3
"""effort_proxy.py - a small proxy in front of an OpenAI-compatible LLM server that caps reasoning_effort for chosen
clients only (e.g. your agent), leaving every other client and every other request untouched.

Rule (the one I use for my agent): on POST /v1/chat/completions from a listed client, a reasoning_effort of
high, xhigh or max - or no field at all, since my server treats a missing field as xhigh - is replaced by the
client's set value. Lower values (none, minimal, low, medium) are left alone, so a client can still ask for less.
Everything else passes through unchanged, and streamed replies (SSE) are passed on as they arrive.

Clients are matched by API key (the Bearer token or x-api-key; give the key's sha256, first 12 hex characters, so
the key itself is not written in your config) or by source IP:
  EFFORT_RULES="key:3f9a1c0b7d2e=medium,ip:192.0.2.15=low"
  echo -n 'the-key' | sha256sum | cut -c1-12          # the key's hash prefix

  UPSTREAM=http://127.0.0.1:8080 LISTEN=0.0.0.0:8081 EFFORT_RULES=... python3 effort_proxy.py
Point the agent (or everything) at LISTEN instead of the server. One line per changed request goes to stderr.
Standard library only; one thread per connection. A simplified, standalone version of the logging proxy I run in
front of Halogen (that one also identifies local processes and logs every request, which is specific to my setup).
"""
import hashlib, http.client, json, os, sys, time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import urlsplit

UP = urlsplit(os.environ.get("UPSTREAM", "http://127.0.0.1:8080"))
HOST, PORT = os.environ.get("LISTEN", "127.0.0.1:8081").rsplit(":", 1)
RULES = dict(r.split("=", 1) for r in os.environ.get("EFFORT_RULES", "").split(",") if "=" in r)
CAP = ("high", "xhigh", "max", None)       # values that get replaced; anything lower is kept
HOP = {"connection", "keep-alive", "proxy-connection", "transfer-encoding", "te", "trailer", "upgrade",
       "content-length", "host"}


def wanted(handler):
    """The effort to force for this client, or None."""
    key = handler.headers.get("x-api-key") or ""
    auth = handler.headers.get("authorization") or ""
    if auth.lower().startswith("bearer "):
        key = auth[7:].strip()
    if key:
        h = hashlib.sha256(key.encode()).hexdigest()[:12]
        if "key:" + h in RULES:
            return RULES["key:" + h]
    return RULES.get("ip:" + handler.client_address[0])


class Proxy(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"

    def relay(self):
        n = int(self.headers.get("content-length") or 0)
        body = self.rfile.read(n) if n else None
        want = wanted(self)
        if want and body and self.command == "POST" and self.path.split("?")[0] == "/v1/chat/completions":
            try:
                j = json.loads(body)
                if isinstance(j, dict) and j.get("reasoning_effort") in CAP:
                    was = j.get("reasoning_effort")
                    j["reasoning_effort"] = want
                    body = json.dumps(j, ensure_ascii=False).encode()
                    print(f"{time.strftime('%H:%M:%S')} {self.client_address[0]} effort {was or '-'} -> {want}",
                          file=sys.stderr, flush=True)
            except ValueError:
                pass                                   # not JSON: forward as is
        conn = (http.client.HTTPSConnection if UP.scheme == "https" else http.client.HTTPConnection)(
            UP.hostname, UP.port or (443 if UP.scheme == "https" else 80), timeout=3600)
        headers = {k: v for k, v in self.headers.items() if k.lower() not in HOP}
        if body is not None:
            headers["Content-Length"] = str(len(body))
        try:
            conn.request(self.command, self.path, body=body, headers=headers)
            r = conn.getresponse()
        except OSError as e:
            self.send_error(502, f"upstream: {e}")
            return
        self.send_response_only(r.status, r.reason)
        for k, v in r.getheaders():
            if k.lower() not in HOP:
                self.send_header(k, v)
        if self.command == "HEAD" or r.status in (204, 304) or 100 <= r.status < 200:   # no body allowed
            self.send_header("Content-Length", "0")
            self.end_headers()
            conn.close()
            return
        self.send_header("Transfer-Encoding", "chunked")
        self.end_headers()
        try:
            while True:
                chunk = r.read1(65536)              # whatever has arrived: keeps streaming replies live
                if not chunk:
                    break
                self.wfile.write(b"%x\r\n%s\r\n" % (len(chunk), chunk))
                self.wfile.flush()
            self.wfile.write(b"0\r\n\r\n")
        except (BrokenPipeError, ConnectionResetError):
            self.close_connection = True           # client hung up: drop the upstream request too
        finally:
            conn.close()

    do_GET = do_POST = do_PUT = do_DELETE = do_PATCH = do_HEAD = relay

    def log_message(self, *a):
        pass


if __name__ == "__main__":
    print(f"effort_proxy on {HOST}:{PORT} -> {UP.geturl()}, rules: {', '.join(RULES) or 'none'}", file=sys.stderr)
    ThreadingHTTPServer((HOST, int(PORT)), Proxy).serve_forever()
