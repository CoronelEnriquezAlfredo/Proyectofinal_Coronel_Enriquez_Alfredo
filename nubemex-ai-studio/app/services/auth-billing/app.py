from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import hashlib, json, os, time
from urllib.parse import urlparse
import psycopg, redis
from telemetry import setup_logger, get_tracer

SERVICE_NAME = "auth-billing-service"
PORT = int(os.environ.get("PORT", "8001"))
DB_HOST = os.environ.get("POSTGRES_HOST", "postgres.ai-apps.svc.cluster.local")
DB_PORT = int(os.environ.get("POSTGRES_PORT", "5432"))
DB_NAME = os.environ.get("POSTGRES_DB", "telegram_ai")
DB_USER = os.environ.get("POSTGRES_USER", "ai_admin")
DB_PASS = os.environ.get("POSTGRES_PASSWORD", "")
REDIS_HOST = os.environ.get("REDIS_HOST", "redis.ai-apps.svc.cluster.local")
REDIS_PORT = int(os.environ.get("REDIS_PORT", "6379"))

logger = setup_logger(SERVICE_NAME)
tracer = get_tracer(SERVICE_NAME)
HTTP_COUNTS = {}
LATENCY_SUM = 0.0
LATENCY_CNT = 0

PLANS = {
"Starter": {"credits": 10, "price": "Gratis"},
"Pro": {"credits": 50, "price": "$299/mes"},
"Enterprise": {"credits": 200, "price": "$899/mes"},
}

def get_db():
return psycopg.connect(host=DB_HOST, port=DB_PORT, dbname=DB_NAME, user=DB_USER, password=DB_PASS)

def get_redis():
return redis.Redis(host=REDIS_HOST, port=REDIS_PORT, decode_responses=True)

def init_db():
with get_db() as conn:
    with conn.cursor() as cur:
        cur.execute("""
            CREATE TABLE IF NOT EXISTS saas_users (
                id SERIAL PRIMARY KEY,
                email TEXT UNIQUE NOT NULL,
                password_hash TEXT NOT NULL,
                plan TEXT NOT NULL DEFAULT 'Starter',
                credits INT NOT NULL DEFAULT 10,
                created_at TIMESTAMP DEFAULT NOW()
            );
        """)
    conn.commit()

def hash_pw(pw: str) -> str:
return hashlib.sha256(pw.encode("utf-8")).hexdigest()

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
        self._send_json(200, {"status": "ok", "service": SERVICE_NAME})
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
    email = (data.get("email") or "").strip().lower()
    pw = data.get("password") or ""
    try:
        if path == "/register":
            if not email or not pw:
                self._send_json(400, {"error": "email and password required"})
                self._record(path, 400, time.time() - t0)
                return
            with get_db() as conn:
                with conn.cursor() as cur:
                    cur.execute(
                        "INSERT INTO saas_users (email, password_hash, plan, credits) VALUES (%s, %s, 'Starter', 10) RETURNING id, email, plan, credits",
                        (email, hash_pw(pw)),
                    )
                    row = cur.fetchone()
                conn.commit()
            self._send_json(200, {"ok": True, "user": {"id": row[0], "email": row[1], "plan": row[2], "credits": row[3]}})
            self._record(path, 200, time.time() - t0)
            return
        if path == "/login":
            with get_db() as conn:
                with conn.cursor() as cur:
                    cur.execute("SELECT id, email, password_hash, plan, credits FROM saas_users WHERE email = %s", (email,))
                    row = cur.fetchone()
            if not row or row[2] != hash_pw(pw):
                self._send_json(401, {"error": "invalid credentials"})
                self._record(path, 401, time.time() - t0)
                return
            self._send_json(200, {"ok": True, "user": {"id": row[0], "email": row[1], "plan": row[3], "credits": row[4]}})
            self._record(path, 200, time.time() - t0)
            return
        if path == "/plan":
            plan = data.get("plan") or "Starter"
            info = PLANS.get(plan, PLANS["Starter"])
            with get_db() as conn:
                with conn.cursor() as cur:
                    cur.execute(
                        "UPDATE saas_users SET plan = %s, credits = %s WHERE email = %s RETURNING email, plan, credits",
                        (plan, info["credits"], email),
                    )
                    row = cur.fetchone()
                conn.commit()
            if not row:
                self._send_json(404, {"error": "user not found"})
                self._record(path, 404, time.time() - t0)
                return
            self._send_json(200, {"ok": True, "user": {"email": row[0], "plan": row[1], "credits": row[2]}})
            self._record(path, 200, time.time() - t0)
            return
    except Exception as exc:
        logger.error(f"auth-billing error: {exc}")
        self._send_json(500, {"error": str(exc)})
        self._record(path, 500, time.time() - t0)
        return
    self._send_json(404, {"error": "not found"})
    self._record(path, 404, time.time() - t0)

if __name__ == "__main__":
for _ in range(15):
    try:
        init_db()
        break
    except Exception:
        time.sleep(2)
ThreadingHTTPServer(("0.0.0.0", PORT), Handler).serve_forever()
