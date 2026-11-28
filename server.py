#!/usr/bin/env python3
"""StikaMafia landing page server.

A dependency-free HTTP server for the static landing page, lead capture,
local conversion analytics, protected lead export and SEO endpoints.

Run:
    python server.py
    set ADMIN_TOKEN=replace-me && python server.py
"""
from __future__ import annotations

import csv
import hashlib
import hmac
import html
import io
import ipaddress
import json
import mimetypes
import os
import re
import secrets
import smtplib
import sqlite3
import ssl
import socket
import threading
import time
import urllib.parse
import urllib.request
from collections import defaultdict, deque
from contextlib import closing
from datetime import datetime
from email.message import EmailMessage
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from zoneinfo import ZoneInfo

ROOT = Path(__file__).resolve().parent
ASSETS = ROOT / "assets"
DATA_DIR = ROOT / "data"
DB_PATH = DATA_DIR / "leads.db"
MAX_BODY = 32 * 1024
ALLOWED_SERVICES = {
    "custom-stickers",
    "business-branding",
    "event-stickers",
    "reseller",
    "fabric-applications",
    "other",
}
ALLOWED_CONTACT_METHODS = {"whatsapp", "call"}

mimetypes.add_type("image/avif", ".avif")
mimetypes.add_type("image/webp", ".webp")
mimetypes.add_type("text/javascript", ".js")
mimetypes.add_type("text/markdown", ".md")

DEFAULT_LINKS = {
    "mapDirections": "https://www.google.com/maps/place/Plugshop/@-0.4425862,37.43635,17z/data=!3m1!4b1!4m6!3m5!1s0x1827d3606cf2620f:0xae8dcb54687e589a!8m2!3d-0.4425862!4d37.43635!16s%2Fg%2F11zgt4tr0d?hl=en&entry=ttu&g_ep=EgoyMDI2MTEyMy4wIKXMDSoASAFQAw%3D%3D",
    "mapEmbed": "https://www.google.com/maps?q=-0.4425862,37.43635&z=17&output=embed",
    "facebook": "https://web.facebook.com/profile.php?id=61593673655466",
    "instagram": "https://www.instagram.com/stika_mafia/",
    "tiktok": "https://www.tiktok.com/@stikamafia",
    "whatsappChannel": "https://whatsapp.com/channel/0029Vb7lYCg77qVXRjonda1z",
    "googleReviews": "https://g.page/r/CZpYfmhUy42uECE/review",
}


def load_config() -> dict:
    path = ROOT / "config.json"
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return {}


CONFIG = load_config()
SITE_URL = re.sub(r"[\"'<>\r\n]", "", str(os.getenv("STIKAMAFIA_SITE_URL") or CONFIG.get("siteUrl") or "https://stikamafia.co.ke")).rstrip("/")
GA_MEASUREMENT_ID = str(os.getenv("GA_MEASUREMENT_ID") or CONFIG.get("gaMeasurementId") or "").strip()
GOOGLE_SITE_VERIFICATION = str(os.getenv("GOOGLE_SITE_VERIFICATION") or CONFIG.get("googleSiteVerification") or "").strip()
WHATSAPP_NUMBER = re.sub(r"[^0-9]", "", str(CONFIG.get("whatsappNumber") or "254714929896"))
ADMIN_TOKEN = str(os.getenv("ADMIN_TOKEN") or CONFIG.get("adminToken") or "").strip()
LEAD_WEBHOOK_URL = str(os.getenv("LEAD_WEBHOOK_URL") or CONFIG.get("leadWebhookUrl") or "").strip()
CONFIG_LINKS = {**DEFAULT_LINKS, **(CONFIG.get("links") or {})}


def smtp_port() -> int:
    raw = str(os.getenv("SMTP_PORT") or (CONFIG.get("smtp") or {}).get("port") or 587)
    try:
        port = int(raw)
    except (TypeError, ValueError) as exc:
        raise RuntimeError(f"SMTP_PORT must be a whole number, received {raw!r}.") from exc
    if not 1 <= port <= 65535:
        raise RuntimeError("SMTP_PORT must be between 1 and 65535.")
    return port


SMTP_CONFIG = {
    "host": str(os.getenv("SMTP_HOST") or (CONFIG.get("smtp") or {}).get("host") or "").strip(),
    "port": smtp_port(),
    "username": str(os.getenv("SMTP_USERNAME") or (CONFIG.get("smtp") or {}).get("username") or "").strip(),
    "password": str(os.getenv("SMTP_PASSWORD") or (CONFIG.get("smtp") or {}).get("password") or ""),
    "from": str(os.getenv("SMTP_FROM") or (CONFIG.get("smtp") or {}).get("from") or "").strip(),
    "to": str(os.getenv("SMTP_TO") or (CONFIG.get("smtp") or {}).get("to") or "").strip(),
}
PUBLIC_CONFIG = {
    "siteUrl": SITE_URL,
    "gaMeasurementId": GA_MEASUREMENT_ID,
    "whatsappNumber": WHATSAPP_NUMBER,
    "business": CONFIG.get("business") or {},
    "links": CONFIG_LINKS,
}

_RATE_LOCK = threading.Lock()
_RATE_BUCKETS: defaultdict[tuple[str, str], deque[float]] = defaultdict(deque)


def local_now() -> datetime:
    try:
        return datetime.now(ZoneInfo("Africa/Nairobi"))
    except Exception:
        return datetime.now().astimezone()


def clean(value, max_len: int) -> str:
    if value is None:
        text = ""
    elif isinstance(value, str):
        text = value
    elif isinstance(value, bool):
        text = "true" if value else "false"
    else:
        text = str(value)
    text = re.sub(r"[\x00-\x08\x0b\x0c\x0e-\x1f]", "", text).strip()
    return text[:max_len]


def normalize_ke_phone(value) -> str | None:
    raw = clean(value, 30).replace(" ", "").replace("-", "").replace("(", "").replace(")", "")
    if raw.startswith("+"):
        raw = raw[1:]
    if raw.startswith("254"):
        raw = f"0{raw[3:]}"
    if not re.fullmatch(r"0(?:7|1)\d{8}", raw):
        return None
    return f"254{raw[1:]}"


def rate_limit(kind: str, key: str) -> bool:
    limits = {"lead": (5, 600), "event": (80, 60), "admin": (5, 900)}
    limit, window = limits[kind]
    now = time.time()
    bucket_key = (kind, key)
    with _RATE_LOCK:
        bucket = _RATE_BUCKETS[bucket_key]
        while bucket and bucket[0] <= now - window:
            bucket.popleft()
        if len(bucket) >= limit:
            return False
        bucket.append(now)
        if len(_RATE_BUCKETS) > 2000:
            for stale_key in list(_RATE_BUCKETS.keys())[:500]:
                _RATE_BUCKETS.pop(stale_key, None)
        return True


def db_connection() -> sqlite3.Connection:
    conn = sqlite3.connect(DB_PATH, timeout=10)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA busy_timeout=5000")
    return conn


def init_db() -> None:
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    with closing(db_connection()) as conn:
        with conn:
            conn.execute("PRAGMA journal_mode=WAL")
            conn.execute("""
                CREATE TABLE IF NOT EXISTS leads (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    reference TEXT NOT NULL UNIQUE,
                    created_at TEXT NOT NULL,
                    created_ts INTEGER NOT NULL,
                    day TEXT NOT NULL,
                    full_name TEXT NOT NULL,
                    phone TEXT NOT NULL,
                    service TEXT NOT NULL,
                    quantity TEXT,
                    description TEXT NOT NULL,
                    preferred_contact TEXT NOT NULL,
                    consent INTEGER NOT NULL,
                    source TEXT,
                    utm_source TEXT,
                    utm_medium TEXT,
                    utm_campaign TEXT,
                    referrer TEXT,
                    page_url TEXT,
                    user_agent TEXT,
                    fingerprint TEXT NOT NULL,
                    idempotency_key TEXT UNIQUE,
                    delivery_status TEXT NOT NULL DEFAULT 'stored',
                    delivery_error TEXT
                )
            """)
            conn.execute("CREATE INDEX IF NOT EXISTS idx_leads_created_ts ON leads(created_ts DESC)")
            conn.execute("CREATE INDEX IF NOT EXISTS idx_leads_fingerprint ON leads(fingerprint, created_ts)")
            conn.execute("CREATE INDEX IF NOT EXISTS idx_leads_day ON leads(day)")
            conn.execute("""
                CREATE TABLE IF NOT EXISTS events (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    created_at TEXT NOT NULL,
                    created_ts INTEGER NOT NULL,
                    day TEXT NOT NULL,
                    label TEXT NOT NULL,
                    category TEXT,
                    whatsapp INTEGER NOT NULL DEFAULT 0,
                    source TEXT,
                    path TEXT
                )
            """)
            conn.execute("CREATE INDEX IF NOT EXISTS idx_events_created_ts ON events(created_ts DESC)")
            conn.execute("CREATE INDEX IF NOT EXISTS idx_events_label ON events(label)")


def make_reference() -> str:
    return f"SM-{local_now().strftime('%Y%m%d')}-{secrets.token_hex(3).upper()}"


def validate_lead(payload: dict) -> tuple[dict | None, str | None]:
    honeypot = clean(payload.get("companyWebsite"), 100)
    if honeypot:
        return None, "Invalid submission."
    full_name = clean(payload.get("fullName"), 80)
    phone = normalize_ke_phone(payload.get("whatsappNumber"))
    service = clean(payload.get("service"), 60)
    quantity = clean(payload.get("quantity"), 40)
    description = clean(payload.get("description"), 1000)
    preferred_contact = clean(payload.get("preferredContact"), 20).lower()
    consent_raw = payload.get("consent")
    consent = consent_raw is True or clean(consent_raw, 10).lower() in {"on", "true", "1", "yes"}

    if len(full_name) < 2:
        return None, "Enter a full name of at least 2 characters."
    if not phone:
        return None, "Enter a valid Kenyan WhatsApp number."
    if service not in ALLOWED_SERVICES:
        return None, "Select a valid product or service."
    if len(description) < 10:
        return None, "Describe your project in at least 10 characters."
    if preferred_contact not in ALLOWED_CONTACT_METHODS:
        return None, "Select a valid preferred contact method."
    if not consent:
        return None, "Consent is required before submitting."

    return {
        "full_name": full_name,
        "phone": phone,
        "service": service,
        "quantity": quantity,
        "description": description,
        "preferred_contact": preferred_contact,
        "consent": 1 if consent else 0,
        "source": clean(payload.get("source"), 120) or "website",
        "utm_source": clean(payload.get("utmSource"), 120),
        "utm_medium": clean(payload.get("utmMedium"), 120),
        "utm_campaign": clean(payload.get("utmCampaign"), 120),
        "referrer": clean(payload.get("referrer"), 300),
        "page_url": clean(payload.get("pageUrl"), 300),
        "idempotency_key": clean(payload.get("idempotencyKey"), 100) or None,
        "fingerprint": hashlib.sha256(f"{phone}|{service}|{description.lower()}".encode("utf-8")).hexdigest(),
    }, None


def set_delivery_status(reference: str, status: str, error: str = "") -> None:
    with closing(db_connection()) as conn:
        with conn:
            conn.execute(
                "UPDATE leads SET delivery_status=?, delivery_error=? WHERE reference=?",
                (clean(status, 40), clean(error, 500), reference),
            )


def validate_webhook_url(url: str) -> urllib.parse.ParseResult:
    parsed = urllib.parse.urlparse(url)
    if parsed.scheme != "https":
        raise ValueError("Webhook URL must use HTTPS.")
    if not parsed.hostname:
        raise ValueError("Webhook URL must include a hostname.")
    try:
        addresses = {item[4][0] for item in socket.getaddrinfo(parsed.hostname, 443, type=socket.SOCK_STREAM)}
    except socket.gaierror as exc:
        raise ValueError("Webhook hostname could not be resolved.") from exc
    if not addresses:
        raise ValueError("Webhook hostname could not be resolved.")
    for address in addresses:
        ip = ipaddress.ip_address(address)
        if ip.is_private or ip.is_loopback or ip.is_link_local or ip.is_reserved or ip.is_unspecified:
            raise ValueError("Webhook URL must not target a private or local network.")
    return parsed


class NoRedirectHandler(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


def deliver_lead_async(lead: dict) -> None:
    successes: list[str] = []
    errors: list[str] = []

    if LEAD_WEBHOOK_URL:
        try:
            validate_webhook_url(LEAD_WEBHOOK_URL)
            body = json.dumps(lead, ensure_ascii=False, default=str).encode("utf-8")
            request = urllib.request.Request(
                LEAD_WEBHOOK_URL,
                data=body,
                headers={"Content-Type": "application/json", "User-Agent": "StikaMafia-Leads/1.0"},
                method="POST",
            )
            opener = urllib.request.build_opener(NoRedirectHandler())
            with opener.open(request, timeout=7) as response:
                if response.status >= 400:
                    raise RuntimeError(f"Webhook returned {response.status}")
            successes.append("webhook")
        except Exception as exc:
            errors.append(f"webhook: {clean(str(exc), 180)}")

    if SMTP_CONFIG["host"] and SMTP_CONFIG["from"] and SMTP_CONFIG["to"]:
        try:
            message = EmailMessage()
            message["Subject"] = f"New StikaMafia lead {clean(lead.get('reference'), 40)}"
            message["From"] = SMTP_CONFIG["from"]
            message["To"] = SMTP_CONFIG["to"]
            lines = [
                "A new quotation request was submitted on the StikaMafia website.",
                "",
                f"Reference: {lead.get('reference', '')}",
                f"Submitted: {lead.get('created_at', '')}",
                f"Name: {lead.get('full_name', '')}",
                f"WhatsApp: {lead.get('phone', '')}",
                f"Service: {lead.get('service', '')}",
                f"Quantity: {lead.get('quantity', '')}",
                f"Preferred contact: {lead.get('preferred_contact', '')}",
                f"Source: {lead.get('source', '')}",
                "",
                "Project description:",
                str(lead.get("description", "")),
            ]
            message.set_content("\n".join(lines))
            context = ssl.create_default_context()
            if SMTP_CONFIG["port"] == 465:
                server = smtplib.SMTP_SSL(SMTP_CONFIG["host"], SMTP_CONFIG["port"], timeout=8, context=context)
            else:
                server = smtplib.SMTP(SMTP_CONFIG["host"], SMTP_CONFIG["port"], timeout=8)
                server.ehlo()
                server.starttls(context=context)
                server.ehlo()
            with server:
                if SMTP_CONFIG["username"] and SMTP_CONFIG["password"]:
                    server.login(SMTP_CONFIG["username"], SMTP_CONFIG["password"])
                server.send_message(message)
            successes.append("email")
        except Exception as exc:
            errors.append(f"email: {clean(str(exc), 180)}")

    if errors:
        status = "delivered_partial" if successes else "stored_with_errors"
    elif successes:
        status = "delivered"
    else:
        status = "stored"
    set_delivery_status(str(lead.get("reference", "")), status, "; ".join(errors))


def save_lead(cleaned: dict, user_agent: str) -> dict:
    now = local_now()
    created_at = now.isoformat(timespec="seconds")
    created_ts = int(time.time())
    day = now.strftime("%Y-%m-%d")
    with closing(db_connection()) as conn:
        with conn:
            if cleaned["idempotency_key"]:
                existing = conn.execute(
                    "SELECT reference, created_at FROM leads WHERE idempotency_key=?",
                    (cleaned["idempotency_key"],),
                ).fetchone()
                if existing:
                    return {"reference": existing["reference"], "duplicate": True, "created_at": existing["created_at"]}
            duplicate = conn.execute(
                "SELECT reference, created_at FROM leads WHERE fingerprint=? AND created_ts > ? ORDER BY created_ts DESC LIMIT 1",
                (cleaned["fingerprint"], created_ts - 600),
            ).fetchone()
            if duplicate:
                return {"reference": duplicate["reference"], "duplicate": True, "created_at": duplicate["created_at"]}

            reference = make_reference()
            for _ in range(5):
                try:
                    conn.execute("""
                        INSERT INTO leads (
                            reference, created_at, created_ts, day, full_name, phone, service,
                            quantity, description, preferred_contact, consent, source,
                            utm_source, utm_medium, utm_campaign, referrer, page_url,
                            user_agent, fingerprint, idempotency_key, delivery_status
                        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 'stored')
                    """, (
                        reference, created_at, created_ts, day, cleaned["full_name"], cleaned["phone"],
                        cleaned["service"], cleaned["quantity"], cleaned["description"],
                        cleaned["preferred_contact"], cleaned["consent"], cleaned["source"],
                        cleaned["utm_source"], cleaned["utm_medium"], cleaned["utm_campaign"],
                        cleaned["referrer"], cleaned["page_url"], clean(user_agent, 300),
                        cleaned["fingerprint"], cleaned["idempotency_key"],
                    ))
                    break
                except sqlite3.IntegrityError:
                    if cleaned["idempotency_key"]:
                        existing = conn.execute(
                            "SELECT reference, created_at FROM leads WHERE idempotency_key=?",
                            (cleaned["idempotency_key"],),
                        ).fetchone()
                        if existing:
                            return {"reference": existing["reference"], "duplicate": True, "created_at": existing["created_at"]}
                    reference = make_reference()
            else:
                raise RuntimeError("Could not allocate a unique lead reference.")

    delivered_lead = {**cleaned, "reference": reference, "created_at": created_at}
    if LEAD_WEBHOOK_URL or (SMTP_CONFIG["host"] and SMTP_CONFIG["from"] and SMTP_CONFIG["to"]):
        threading.Thread(target=deliver_lead_async, args=(delivered_lead,), daemon=True).start()
    return {"reference": reference, "duplicate": False, "created_at": created_at}


def validate_event(payload: dict) -> dict:
    label = clean(payload.get("label"), 80) or "site_click"
    category = clean(payload.get("category"), 80)
    source = clean(payload.get("source"), 120) or "website"
    path = clean(payload.get("path"), 160) or "/"
    whatsapp_value = payload.get("whatsapp")
    whatsapp = whatsapp_value is True or clean(whatsapp_value, 10).lower() in {"true", "1", "yes"}
    return {"label": label, "category": category, "source": source, "path": path, "whatsapp": 1 if whatsapp else 0}


def save_event(cleaned: dict) -> None:
    now = local_now()
    with closing(db_connection()) as conn:
        with conn:
            conn.execute(
                "INSERT INTO events (created_at, created_ts, day, label, category, whatsapp, source, path) VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
                (now.isoformat(timespec="seconds"), int(time.time()), now.strftime("%Y-%m-%d"), cleaned["label"], cleaned["category"], cleaned["whatsapp"], cleaned["source"], cleaned["path"]),
            )


def leads_payload(limit: int = 100) -> dict:
    today = local_now().strftime("%Y-%m-%d")
    columns = "reference, created_at, full_name, phone, service, quantity, description, preferred_contact, source, utm_source, utm_medium, utm_campaign, referrer, page_url, delivery_status, delivery_error"
    with closing(db_connection()) as conn:
        total = conn.execute("SELECT COUNT(*) AS n FROM leads").fetchone()["n"]
        today_count = conn.execute("SELECT COUNT(*) AS n FROM leads WHERE day=?", (today,)).fetchone()["n"]
        rows = conn.execute(f"SELECT {columns} FROM leads ORDER BY created_ts DESC LIMIT ?", (limit,)).fetchall()
    return {"count": total, "today": today_count, "items": [dict(row) for row in rows]}


def events_payload() -> dict:
    today = local_now().strftime("%Y-%m-%d")
    with closing(db_connection()) as conn:
        total = conn.execute("SELECT COUNT(*) AS n FROM events").fetchone()["n"]
        today_count = conn.execute("SELECT COUNT(*) AS n FROM events WHERE day=?", (today,)).fetchone()["n"]
        whatsapp_count = conn.execute("SELECT COUNT(*) AS n FROM events WHERE whatsapp=1").fetchone()["n"]
        by_label = conn.execute("SELECT label, COUNT(*) AS n FROM events GROUP BY label ORDER BY n DESC, label LIMIT 15").fetchall()
        recent = conn.execute("SELECT label, category, whatsapp, source, path, created_at FROM events ORDER BY created_ts DESC LIMIT 20").fetchall()
    return {
        "total": total,
        "today": today_count,
        "whatsapp": whatsapp_count,
        "by_label": [dict(row) for row in by_label],
        "items": [dict(row) for row in recent],
    }


def leads_csv() -> bytes:
    output = io.StringIO(newline="")
    output.write("\ufeff")
    writer = csv.writer(output)
    writer.writerow([
        "Reference", "Created at", "Full name", "WhatsApp", "Service", "Estimated quantity",
        "Description", "Preferred contact", "Source", "UTM source", "UTM medium",
        "UTM campaign", "Referrer", "Page URL", "Delivery status", "Delivery error",
    ])
    with closing(db_connection()) as conn:
        rows = conn.execute("""
            SELECT reference, created_at, full_name, phone, service, quantity, description,
                   preferred_contact, source, utm_source, utm_medium, utm_campaign,
                   referrer, page_url, delivery_status, delivery_error
            FROM leads ORDER BY created_ts DESC
        """).fetchall()
    for row in rows:
        writer.writerow([row[key] for key in row.keys()])
    return output.getvalue().encode("utf-8")


def csp(nonce: str) -> str:
    return "; ".join([
        "default-src 'self'",
        f"script-src 'self' 'nonce-{nonce}' https://www.googletagmanager.com https://www.google-analytics.com",
        "style-src 'self' 'unsafe-inline' https://fonts.googleapis.com",
        "font-src 'self' https://fonts.gstatic.com data:",
        "img-src 'self' data: https://www.google-analytics.com https://*.google-analytics.com https://www.gstatic.com https://maps.gstatic.com",
        "connect-src 'self' https://www.google-analytics.com https://*.google-analytics.com https://www.googletagmanager.com",
        "frame-src https://www.google.com https://maps.google.com https://www.google.com/maps",
        "base-uri 'self'",
        "form-action 'self'",
        "object-src 'none'",
    ])


def render_html(path: Path, nonce: str) -> bytes:
    text = path.read_text(encoding="utf-8")
    verification_meta = ""
    if GOOGLE_SITE_VERIFICATION:
        verification_meta = f'<meta name="google-site-verification" content="{html.escape(GOOGLE_SITE_VERIFICATION, quote=True)}">'
    replacements = {
        "__SITE_URL__": SITE_URL,
        "__GOOGLE_VERIFICATION_META__": verification_meta,
        "__CSP_NONCE__": html.escape(nonce, quote=True),
    }
    for token, value in replacements.items():
        text = text.replace(token, value)
    return text.encode("utf-8")


def config_js() -> bytes:
    serialized = json.dumps(PUBLIC_CONFIG, ensure_ascii=False, separators=(",", ":")).replace("</", "<\\/")
    return f"/* Generated by server.py from public config.json fields. */\nwindow.STIKAMAFIA_CONFIG = {serialized};\n".encode("utf-8")


def robots_txt() -> bytes:
    return f"User-agent: *\nAllow: /\nSitemap: {SITE_URL}/sitemap.xml\n".encode("utf-8")


def sitemap_xml() -> bytes:
    loc = html.escape(f"{SITE_URL}/", quote=True)
    return f"""<?xml version="1.0" encoding="UTF-8"?>
<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">
  <url><loc>{loc}</loc><changefreq>weekly</changefreq><priority>1.0</priority></url>
</urlset>
""".encode("utf-8")


STATIC_FILES = {
    "/styles.css": ROOT / "styles.css",
    "/app.js": ROOT / "app.js",
    "/admin.js": ROOT / "admin.js",
    "/README.md": ROOT / "README.md",
    "/privacy.html": ROOT / "privacy.html",
    "/setup.html": ROOT / "setup.html",
    "/admin.html": ROOT / "admin.html",
    "/admin": ROOT / "admin.html",
    "/favicon.svg": ASSETS / "favicon.svg",
    "/favicon.png": ASSETS / "favicon.png",
}


def resolve_static(path: str) -> tuple[Path | None, bool]:
    clean_path = urllib.parse.unquote(path)
    if clean_path in {"/", "/index.html"}:
        return ROOT / "index.html", True
    if clean_path in STATIC_FILES:
        target = STATIC_FILES[clean_path]
        return (target, target.suffix == ".html") if target.is_file() else (None, False)
    if clean_path.startswith("/assets/"):
        target = (ROOT / clean_path.lstrip("/")).resolve()
        if ASSETS.resolve() in target.parents and target.is_file():
            return target, False
    return None, False


class Handler(BaseHTTPRequestHandler):
    server_version = "StikaMafia/1.0"

    def client_key(self) -> str:
        return self.client_address[0] if self.client_address else "unknown"

    def respond(self, status: int, body: bytes, content_type: str, extra: dict | None = None, cache: str = "no-store", nonce: str | None = None) -> None:
        headers = {
            "Content-Type": content_type,
            "Content-Length": str(len(body)),
            "Cache-Control": cache,
            "X-Content-Type-Options": "nosniff",
            "Referrer-Policy": "strict-origin-when-cross-origin",
            "Permissions-Policy": "geolocation=(), microphone=(), camera=()",
            "Content-Security-Policy": csp(nonce or secrets.token_urlsafe(12)),
        }
        if extra:
            headers.update(extra)
        self.send_response(status)
        for key, value in headers.items():
            self.send_header(key, value)
        self.end_headers()
        if self.command != "HEAD":
            try:
                self.wfile.write(body)
            except (BrokenPipeError, ConnectionResetError):
                pass

    def json(self, status: int, payload: dict, extra: dict | None = None) -> None:
        self.respond(status, json.dumps(payload, ensure_ascii=False).encode("utf-8"), "application/json; charset=utf-8", extra=extra)

    def read_payload(self) -> dict:
        raw_length = self.headers.get("Content-Length", "0")
        try:
            length = int(raw_length)
        except ValueError:
            raise ValueError("Invalid Content-Length.")
        if length < 0:
            raise ValueError("Invalid Content-Length.")
        if length > MAX_BODY:
            raise ValueError("Payload too large.")
        raw = self.rfile.read(length) if length else b"{}"
        content_type = self.headers.get("Content-Type", "").split(";", 1)[0].strip().lower()
        if content_type in {"", "application/json", "text/json"}:
            try:
                value = json.loads(raw.decode("utf-8") or "{}")
                if not isinstance(value, dict):
                    raise ValueError("JSON body must be an object.")
                return value
            except (UnicodeDecodeError, json.JSONDecodeError) as exc:
                raise ValueError("Invalid JSON body.") from exc
        if content_type == "application/x-www-form-urlencoded":
            parsed = urllib.parse.parse_qs(raw.decode("utf-8", errors="replace"), keep_blank_values=True)
            return {key: values[-1] for key, values in parsed.items()}
        raise ValueError("Unsupported content type.")

    def require_admin(self) -> bool:
        if not ADMIN_TOKEN:
            self.json(503, {"error": "Admin dashboard is disabled. Set ADMIN_TOKEN on the server."})
            return False
        if not rate_limit("admin", self.client_key()):
            self.json(429, {"error": "Too many failed admin attempts. Try again later."})
            return False
        authorization = self.headers.get("Authorization", "")
        supplied = authorization[7:].strip() if authorization.startswith("Bearer ") else ""
        if not hmac.compare_digest(supplied, ADMIN_TOKEN):
            self.json(401, {"error": "Unauthorized."}, extra={"WWW-Authenticate": "Bearer"})
            return False
        with _RATE_LOCK:
            _RATE_BUCKETS.pop(("admin", self.client_key()), None)
        return True

    def handle_lead(self) -> None:
        if not rate_limit("lead", self.client_key()):
            self.json(429, {"error": "Too many requests. Please wait a few minutes and try again."})
            return
        try:
            payload = self.read_payload()
            cleaned, error = validate_lead(payload)
            if error:
                self.json(400, {"error": error})
                return
            result = save_lead(cleaned, self.headers.get("User-Agent", ""))
            self.json(200 if result["duplicate"] else 201, {
                "ok": True,
                "reference": result["reference"],
                "duplicate": result["duplicate"],
                "message": "Inquiry saved." if not result["duplicate"] else "Duplicate inquiry recognized.",
            })
        except ValueError as exc:
            self.json(400, {"error": str(exc)})
        except Exception as exc:
            self.json(500, {"error": f"Could not save the inquiry: {clean(str(exc), 180)}"})

    def handle_event(self) -> None:
        if not rate_limit("event", self.client_key()):
            self.json(200, {"ok": True, "throttled": True})
            return
        try:
            payload = self.read_payload()
            save_event(validate_event(payload))
            self.json(202, {"ok": True})
        except ValueError as exc:
            self.json(400, {"error": str(exc)})
        except Exception:
            self.json(202, {"ok": True, "ignored": True})

    def do_HEAD(self) -> None:
        self.do_GET()

    def do_GET(self) -> None:
        path = urllib.parse.urlparse(self.path).path
        if path == "/health":
            self.json(200, {"ok": True, "service": "stikamafia", "leadStorage": str(DB_PATH.name)})
            return
        if path == "/config.js":
            self.respond(200, config_js(), "text/javascript; charset=utf-8", cache="no-store")
            return
        if path == "/robots.txt":
            self.respond(200, robots_txt(), "text/plain; charset=utf-8", cache="public, max-age=3600")
            return
        if path == "/sitemap.xml":
            self.respond(200, sitemap_xml(), "application/xml; charset=utf-8", cache="public, max-age=3600")
            return
        if path == "/admin/api/leads":
            if self.require_admin():
                self.json(200, leads_payload())
            return
        if path == "/admin/api/leads.csv":
            if self.require_admin():
                self.respond(200, leads_csv(), "text/csv; charset=utf-8", extra={"Content-Disposition": 'attachment; filename="stikamafia-leads.csv"'})
            return
        if path == "/admin/api/events":
            if self.require_admin():
                self.json(200, events_payload())
            return
        if path.startswith("/api/"):
            self.json(404, {"error": "Endpoint not found."})
            return

        target, is_html = resolve_static(path)
        if not target:
            self.respond(404, b"<h1>Not found</h1>", "text/html; charset=utf-8")
            return
        nonce = secrets.token_urlsafe(16)
        if is_html:
            body = render_html(target, nonce)
            self.respond(200, body, "text/html; charset=utf-8", cache="no-cache", nonce=nonce)
            return
        content_type = mimetypes.guess_type(str(target))[0] or "application/octet-stream"
        if content_type.startswith("text/") or content_type in {"application/javascript", "text/javascript"}:
            content_type += "; charset=utf-8"
        cache = "public, max-age=86400" if path.startswith("/assets/") else "public, max-age=3600"
        self.respond(200, target.read_bytes(), content_type, cache=cache)

    def do_POST(self) -> None:
        path = urllib.parse.urlparse(self.path).path
        if path == "/api/leads":
            self.handle_lead()
        elif path == "/api/events":
            self.handle_event()
        else:
            self.json(404, {"error": "Endpoint not found."})

    def log_message(self, fmt: str, *args) -> None:
        # Compact request log, without query strings that could contain campaign data.
        print(f"[{self.log_date_time_string()}] {self.address_string()} {fmt % args}")


class Server(ThreadingHTTPServer):
    allow_reuse_address = True
    daemon_threads = True


def main() -> None:
    init_db()
    host = os.getenv("HOST", "0.0.0.0")
    port = int(os.getenv("PORT", "3000"))
    server = Server((host, port), Handler)
    print(f"StikaMafia landing page running at http://{host}:{port}")
    print(f"Lead database: {DB_PATH}")
    print("Admin dashboard: /admin (requires ADMIN_TOKEN)")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nShutting down.")
    finally:
        server.server_close()


if __name__ == "__main__":
    main()
