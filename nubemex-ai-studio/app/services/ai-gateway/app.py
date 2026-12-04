from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json, os, time, urllib.request
from urllib.parse import urlparse
from telemetry import setup_logger, get_tracer

SERVICE_NAME = "ai-gateway-service"
PORT = int(os.environ.get("PORT", "8002"))
OLLAMA_URL = os.environ.get("OLLAMA_URL", "http://ollama.ai-apps.svc.cluster.local:11434")
OLLAMA_MODEL = os.environ.get("OLLAMA_MODEL", "qwen2.5:0.5b")

logger = setup_logger(SERVICE_NAME)
tracer = get_tracer(SERVICE_NAME)
HTTP_COUNTS = {}
LATENCY_SUM = 0.0
LATENCY_CNT = 0

def call_ollama(prompt: str) -> str:
payload = json.dumps({"model": OLLAMA_MODEL, "prompt": prompt, "stream": False}).encode("utf-8")
req = urllib.request.Request(
    f"{OLLAMA_URL}/api/generate",
    data=payload,
    headers={"Content-Type": "application/json"},
    method="POST",
)
with urllib.request.urlopen(req, timeout=60) as resp:
    data = json.loads(resp.read().decode("utf-8"))
    return data.get("response", "")

class Handler(BaseHTTPRequestHandler):
def _send_json(self, code: int, payload: dict):
    raw = json.dumps(payload, default=str).encode("utf-8")
    self.send_response(code)
    self.send_header("Content-Type", "application/json; charset=utf-8")
    self.send_header("Content-Length", str(len(raw)))
    self.end_headers()
    self.wfile.write(raw)

def _record(self, path: str, code: int, elapsed: float):
    global LATENCY_SUM, LATENCY_CNT
    HTTP_COUNTS[(path, code)] = HTTP_COUNTS.get((path, code), 0) + 1
    LATENCY_SUM += elapsed
    LATENCY_CNT += 1

def do_GET(self):
    t0 = time.time()
    path = urlparse(self.path).path
    if path == "/health":
        self._send_json(200, {"status": "ok", "service": SERVICE_NAME, "model": OLLAMA_MODEL})
        self._record(path, 200, time.time() - t0)
        return
    if path == "/metrics":
        lines = ["# HELP http_requests_total Total HTTP requests", "# TYPE http_requests_total counter"]
        for (p, c), v in HTTP_COUNTS.items():
            lines.append(f'http_requests_total{{service="{SERVICE_NAME}",path="{p}",status="{c}"}} {v}')
        avg = (LATENCY_SUM / LATENCY_CNT) if LATENCY_CNT else 0.0
        lines.append(f'http_request_duration_seconds_sum{{service="{SERVICE_NAME}"}} {LATENCY_SUM:.6f}')
        lines.append(f'http_request_duration_seconds_count{{service="{SERVICE_NAME}"}} {LATENCY_CNT}')
        lines.append(f'http_request_duration_seconds_avg{{service="{SERVICE_NAME}"}} {avg:.6f}')
        raw = ("\n".join(lines) + "\n").encode("utf-8")
        self.send_response(200)
        self.send_header("Content-Type", "text/plain; version=0.0.4")
        self.send_header("Content-Length", str(len(raw)))
        self.end_headers()
        self.wfile.write(raw)
        self._record(path, 200, time.time() - t0)
        return
    self._send_json(404, {"error": "not found"})
    self._record(path, 404, time.time() - t0)

def do_POST(self):
    t0 = time.time()
    path = urlparse(self.path).path
    length = int(self.headers.get("Content-Length", "0"))
    data = json.loads(self.rfile.read(length).decode("utf-8") or "{}")
    prompt = data.get("prompt") or data.get("message") or ""
    if path in ("/generate", "/chat", "/api/ai/chat", "/api/ai/generate"):
        try:
            reply = call_ollama(prompt)
            self._send_json(200, {"ok": True, "model": OLLAMA_MODEL, "response": reply})
            self._record(path, 200, time.time() - t0)
        except Exception as exc:
            logger.error(f"ai-gateway error: {exc}")
            self._send_json(502, {"error": str(exc)})
            self._record(path, 502, time.time() - t0)
        return
    self._send_json(404, {"error": "not found"})
    self._record(path, 404, time.time() - t0)

if __name__ == "__main__":
ThreadingHTTPServer(("0.0.0.0", PORT), Handler).serve_forever()
