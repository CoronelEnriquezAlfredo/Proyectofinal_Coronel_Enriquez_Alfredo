from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json, os, time
from urllib.parse import urlparse, unquote
import psycopg, redis
from telemetry import setup_logger, get_tracer

SERVICE_NAME = "mail-service"
PORT = int(os.environ.get("PORT", "8003"))
DB_HOST = os.environ.get("POSTGRES_HOST", "10.96.128.6")
DB_PORT = int(os.environ.get("POSTGRES_PORT", "5432"))
DB_NAME = os.environ.get("POSTGRES_DB", "telegram_ai")
DB_USER = os.environ.get("POSTGRES_USER", "ai_admin")
DB_PASS = os.environ.get("POSTGRES_PASSWORD", "")
REDIS_HOST = os.environ.get("REDIS_HOST", "10.99.186.120")
REDIS_PORT = int(os.environ.get("REDIS_PORT", "6379"))

logger = setup_logger(SERVICE_NAME)
tracer = get_tracer(SERVICE_NAME)
HTTP_COUNTS = {}
LATENCY_SUM = 0.0
LATENCY_CNT = 0
MAILS_SENT = {}

def get_db():
    return psycopg.connect(host=DB_HOST, port=DB_PORT, dbname=DB_NAME, user=DB_USER, password=DB_PASS)

def get_redis():
    return redis.Redis(host=REDIS_HOST, port=REDIS_PORT, decode_responses=True)

def init_db():
    with get_db() as conn:
        with conn.cursor() as cur:
            cur.execute("""
                CREATE TABLE IF NOT EXISTS saas_emails (
                    id SERIAL PRIMARY KEY,
                    sender_email TEXT NOT NULL,
                    recipient_email TEXT NOT NULL,
                    subject TEXT NOT NULL,
                    body TEXT NOT NULL,
                    tag TEXT NOT NULL DEFAULT 'enviado',
                    created_at TIMESTAMP DEFAULT NOW()
                );
            """)
        conn.commit()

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
        parsed = urlparse(self.path)
        if parsed.path == "/health":
            self._send_json(200, {"status": "ok", "service": SERVICE_NAME})
            self._record("/health", 200, time.time() - t0)
            return
        if parsed.path == "/metrics":
            lines = ["# HELP http_requests_total Total HTTP requests", "# TYPE http_requests_total counter"]
            for (p, c), v in HTTP_COUNTS.items():
                lines.append(f'http_requests_total{{service="{SERVICE_NAME}",path="{p}",status="{c}"}} {v}')
            lines += [
                "# HELP http_request_duration_seconds_sum Total duration",
                "# TYPE http_request_duration_seconds_sum counter",
                f'http_request_duration_seconds_sum{{service="{SERVICE_NAME}"}} {LATENCY_SUM:.6f}',
                "# HELP http_request_duration_seconds_count Total count",
                "# TYPE http_request_duration_seconds_count counter",
                f'http_request_duration_seconds_count{{service="{SERVICE_NAME}"}} {LATENCY_CNT}',
                "# HELP nubemex_emails_dispatched_total Emails stored by tag",
                "# TYPE nubemex_emails_dispatched_total counter",
            ]
            for tag, v in MAILS_SENT.items():
                lines.append(f'nubemex_emails_dispatched_total{{tag="{tag}"}} {v}')
            raw = ("\n".join(lines) + "\n").encode("utf-8")
            self.send_response(200)
            self.send_header("Content-Type", "text/plain; version=0.0.4")
            self.send_header("Content-Length", str(len(raw)))
            self.end_headers()
            self.wfile.write(raw)
            return
        if parsed.path == "/inbox":
            email = ""
            for part in parsed.query.split("&"):
                if part.startswith("email="):
                    email = unquote(part.split("=", 1)[1]).lower().strip()
            with get_db() as conn:
                with conn.cursor() as cur:
                    cur.execute("SELECT sender_email, recipient_email, subject, body, tag, to_char(created_at, 'HH24:MI ? DD/MM') FROM saas_emails WHERE recipient_email = %s ORDER BY id DESC LIMIT 40", (email,))
                    inbox = [{"sender_email": r[0], "recipient_email": r[1], "subject": r[2], "body": r[3], "tag": r[4], "created_at": r[5]} for r in cur.fetchall()]
                    cur.execute("SELECT sender_email, recipient_email, subject, body, tag, to_char(created_at, 'HH24:MI ? DD/MM') FROM saas_emails WHERE sender_email = %s ORDER BY id DESC LIMIT 40", (email,))
                    sent = [{"sender_email": r[0], "recipient_email": r[1], "subject": r[2], "body": r[3], "tag": r[4], "created_at": r[5]} for r in cur.fetchall()]
                    cur.execute("SELECT full_name, email, company, plan FROM saas_accounts ORDER BY created_at DESC LIMIT 20")
                    directory = [{"full_name": r[0], "email": r[1], "company": r[2], "plan": r[3]} for r in cur.fetchall()]
            self._send_json(200, {"inbox": inbox, "sent": sent, "directory": directory})
            self._record("/inbox", 200, time.time() - t0)
            return
        self._send_json(404, {"error": "Not found"})
        self._record(parsed.path, 404, time.time() - t0)

    def do_POST(self):
        t0 = time.time()
        path = urlparse(self.path).path
        if path != "/send":
            self._send_json(404, {"error": "Not found"})
            self._record(path, 404, time.time() - t0)
            return
        length = int(self.headers.get("Content-Length", "0"))
        body = json.loads(self.rfile.read(length) or b"{}")
        sender = (body.get("sender") or "").lower().strip()
        recipient = (body.get("recipient") or "").lower().strip()
        subject = (body.get("subject") or "").strip()
        msg_body = (body.get("body") or "").strip()
        tag = (body.get("tag") or "enviado").strip()
        if not recipient or "@" not in recipient or not subject or not msg_body:
            self._send_json(400, {"error": "Completa destinatario valido, asunto y mensaje."})
            self._record(path, 400, time.time() - t0)
            return
        with get_db() as conn:
            with conn.cursor() as cur:
                cur.execute("INSERT INTO saas_emails (sender_email, recipient_email, subject, body, tag) VALUES (%s, %s, %s, %s, %s)", (sender, recipient, subject, msg_body, tag))
            conn.commit()
        try:
            get_redis().lpush("mail_events", json.dumps({"from": sender, "to": recipient, "subject": subject}))
        except Exception:
            pass
        MAILS_SENT[tag] = MAILS_SENT.get(tag, 0) + 1
        logger.info(f"Correo guardado de={sender} para={recipient} tag={tag}")
        self._send_json(200, {"ok": True})
        self._record(path, 200, time.time() - t0)

    def log_message(self, format, *args):
        return

if __name__ == "__main__":
    init_db()
    logger.info(f"{SERVICE_NAME} escuchando en puerto {PORT}")
    ThreadingHTTPServer(("0.0.0.0", PORT), Handler).serve_forever()
