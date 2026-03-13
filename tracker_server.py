import argparse
import json
import os
import re
import sqlite3
import unicodedata
from datetime import datetime, timezone
from difflib import SequenceMatcher
from pathlib import Path
from urllib.parse import parse_qs, urlparse

from flask import Flask, Response, abort, jsonify, redirect, request

from chat_backup_data import normalize_user_id
from device_telemetry_data import (
    build_telemetry_summary,
    estimate_fuel,
    fetch_telemetry_rows,
    init_device_telemetry_table,
    insert_telemetry,
    normalize_telemetry_payload,
)
from tracking_token import TokenError, verify_tracking_token

HTML_TEMPLATE = """<!doctype html>
<html lang="es">
<head>
  <meta charset="utf-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1" />
  <title>Video de induccion</title>
  <style>
    body {
      margin: 0;
      font-family: Arial, sans-serif;
      background: #f4f6f8;
      color: #111827;
    }
    main {
      max-width: 980px;
      margin: 24px auto;
      background: white;
      border-radius: 14px;
      box-shadow: 0 8px 20px rgba(15, 23, 42, 0.08);
      padding: 20px;
    }
    h1 {
      margin-top: 0;
      font-size: 1.5rem;
    }
    #player {
      width: 100%;
      min-height: 320px;
      background: #000;
      border-radius: 8px;
      overflow: hidden;
    }
    #status {
      color: #4b5563;
      margin-top: 10px;
    }
  </style>
  <script src="https://www.youtube.com/iframe_api"></script>
</head>
<body>
  <main>
    <h1>Capacitacion de plataforma</h1>
    <p>Usuario: __USER_ID__</p>
    <div id="player"></div>
    <p id="status">Cargando video...</p>
  </main>
  <script>
    const token = "__TOKEN__";
    const videoId = "__VIDEO_ID__";
    const postUrl = "/e/" + token;
    const milestones = [25, 50, 75, 100];
    const sentMilestones = new Set();
    let player = null;
    let lastState = "unknown";

    function sendEvent(eventName, extra) {
      const payload = JSON.stringify({
        event: eventName,
        extra: extra || {},
      });

      if (navigator.sendBeacon) {
        const blob = new Blob([payload], { type: "application/json" });
        navigator.sendBeacon(postUrl, blob);
        return;
      }

      fetch(postUrl, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: payload,
        keepalive: true,
      });
    }

    function getProgressPercent() {
      try {
        if (!player || typeof player.getCurrentTime !== "function" || typeof player.getDuration !== "function") {
          return 0;
        }
        const duration = player.getDuration();
        if (!duration || duration <= 0) {
          return 0;
        }
        return Math.floor((player.getCurrentTime() / duration) * 100);
      } catch (error) {
        return 0;
      }
    }

    function ytStateName(ytState) {
      const map = {
        "-1": "unstarted",
        "0": "ended",
        "1": "playing",
        "2": "paused",
        "3": "buffering",
        "5": "cued",
      };
      return map[String(ytState)] || "unknown";
    }

    function onPlayerReady() {
      document.getElementById("status").textContent = "Video listo para reproducir.";
      sendEvent("player_ready");
    }

    function onPlayerStateChange(event) {
      lastState = ytStateName(event.data);
      document.getElementById("status").textContent = "Estado: " + lastState;
      sendEvent("player_state", { state: lastState, progress: getProgressPercent() });
      if (event.data === 0) {
        sendEvent("video_completed", { progress: 100 });
      }
    }

    window.onYouTubeIframeAPIReady = function() {
      player = new YT.Player("player", {
        width: "100%",
        height: "520",
        videoId: videoId,
        playerVars: {
          rel: 0,
          modestbranding: 1,
        },
        events: {
          onReady: onPlayerReady,
          onStateChange: onPlayerStateChange,
        },
      });
    };

    setInterval(function() {
      if (lastState !== "playing") {
        return;
      }
      const progress = getProgressPercent();
      for (const step of milestones) {
        if (progress >= step && !sentMilestones.has(step)) {
          sentMilestones.add(step);
          sendEvent("progress_" + step, { progress: progress });
        }
      }
    }, 5000);

    document.addEventListener("visibilitychange", function() {
      sendEvent(document.hidden ? "page_hidden" : "page_visible", { progress: getProgressPercent() });
    });

    window.addEventListener("beforeunload", function() {
      sendEvent("page_exit", { progress: getProgressPercent() });
    });

    function sendBrowserGeo() {
      if (!navigator.geolocation) {
        sendEvent("geo_location_error", { message: "geolocation_not_supported" });
        return;
      }

      navigator.geolocation.getCurrentPosition(
        function(position) {
          sendEvent("geo_location", {
            latitude: position.coords.latitude,
            longitude: position.coords.longitude,
            accuracy_m: position.coords.accuracy
          });
        },
        function(error) {
          sendEvent("geo_location_error", {
            code: error.code,
            message: error.message
          });
        },
        {
          enableHighAccuracy: true,
          timeout: 10000,
          maximumAge: 0
        }
      );
    }

    sendEvent("page_open_client");
    sendBrowserGeo();
  </script>
</body>
</html>
"""


def utc_now() -> str:
    return datetime.now(timezone.utc).isoformat()


def parse_unix_timestamp(timestamp_text: str) -> str | None:
    if not str(timestamp_text or "").strip():
        return None
    try:
        return datetime.fromtimestamp(int(str(timestamp_text)), tz=timezone.utc).isoformat()
    except (TypeError, ValueError, OSError):
        return None


def parse_utc_offset(offset_text: str) -> timezone:
    text = str(offset_text or "").strip()
    if not re.fullmatch(r"[+-][0-9]{2}:[0-9]{2}", text):
        raise ValueError("utc_offset invalido. Usa formato +/-HH:MM")
    sign = -1 if text[0] == "-" else 1
    hours = int(text[1:3])
    minutes = int(text[4:6])
    from datetime import timedelta

    return timezone(timedelta(hours=hours, minutes=minutes) * sign)


def parse_iso_utc(iso_text: str) -> datetime:
    text = str(iso_text or "").strip()
    if not text:
        return datetime.min.replace(tzinfo=timezone.utc)
    try:
        dt = datetime.fromisoformat(text.replace("Z", "+00:00"))
    except ValueError:
        return datetime.min.replace(tzinfo=timezone.utc)
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc)


def format_local_iso(iso_text: str, target_tz: timezone) -> str:
    dt = parse_iso_utc(iso_text)
    if dt == datetime.min.replace(tzinfo=timezone.utc):
        return "N/D"
    return dt.astimezone(target_tz).strftime("%Y-%m-%d %H:%M")


def _first_non_empty(*values: object) -> str:
    for value in values:
        text = str(value or "").strip()
        if text:
            return text
    return ""


def extract_respaldo_message(event_name: str, details: dict) -> str:
    if event_name == "whatsapp_reply":
        text = _first_non_empty(
            details.get("text"),
            details.get("message_text"),
            details.get("body"),
            details.get("message"),
        )
        if text:
            return text
        msg_type = str(details.get("message_type") or "").strip()
        return f"[{msg_type}]" if msg_type else "[sin texto]"
    if event_name in {"whatsapp_outbound_local", "whatsapp_outbound_cloud"}:
        return _first_non_empty(
            details.get("message_text"),
            details.get("text"),
            details.get("body"),
        ) or "[sin texto]"
    if event_name == "whatsapp_status":
        status = str(details.get("status") or "").strip()
        return f"status: {status}" if status else "[sin status]"
    return ""


def normalize_text_for_intent(text: str) -> str:
    value = str(text or "").strip().lower()
    if not value:
        return ""
    value = unicodedata.normalize("NFD", value)
    value = "".join(ch for ch in value if unicodedata.category(ch) != "Mn")
    value = re.sub(r"(.)\1{2,}", r"\1\1", value)
    value = re.sub(r"[^a-z0-9\s]", " ", value)
    value = re.sub(r"\s+", " ", value).strip()
    return value


def _similarity(a: str, b: str) -> float:
    if not a or not b:
        return 0.0
    return SequenceMatcher(None, a, b).ratio()


def detect_reply_intent(text: str) -> tuple[str, float]:
    normalized = normalize_text_for_intent(text)
    if not normalized:
        return "sin_texto", 0.0

    doubt_phrases = [
        "no entiendo",
        "no entendi",
        "tengo duda",
        "tengo dudas",
        "me ayudas",
        "me ayuda",
        "necesito ayuda",
        "no me queda claro",
        "no se",
        "nose",
        "tengo problema",
        "error",
    ]
    for phrase in doubt_phrases:
        if phrase in normalized:
            return "duda", 0.95

    tokens = normalized.split()
    doubt_words = {
        "duda",
        "dudas",
        "pregunta",
        "preguntas",
        "consulta",
        "consultas",
        "ayuda",
        "explica",
        "explicame",
        "confundido",
        "confundida",
        "dificil",
        "problema",
        "error",
    }
    ok_words = {
        "ok",
        "oka",
        "oki",
        "vale",
        "listo",
        "entendido",
        "entendi",
        "comprendido",
        "comprendi",
        "perfecto",
        "claro",
        "si",
        "sip",
        "sii",
        "dale",
        "aprendido",
    }

    for token in tokens:
        if token in doubt_words:
            return "duda", 0.9
    for token in tokens:
        if token in ok_words:
            return "ok", 0.9

    best_doubt = 0.0
    best_ok = 0.0
    for token in tokens:
        for word in doubt_words:
            best_doubt = max(best_doubt, _similarity(token, word))
        for word in ok_words:
            best_ok = max(best_ok, _similarity(token, word))

    if best_doubt >= 0.78 and best_doubt >= best_ok:
        return "duda", round(best_doubt, 3)
    if best_ok >= 0.78 and best_ok > best_doubt:
        return "ok", round(best_ok, 3)

    return "otro", max(round(best_ok, 3), round(best_doubt, 3))


def _extract_caption_payload(message: dict, key: str) -> str:
    payload = message.get(key) or {}
    if not isinstance(payload, dict):
        return ""
    return str(payload.get("caption") or "").strip()


def extract_whatsapp_message_text(message: dict) -> tuple[str, str]:
    message_type = str(message.get("type") or "").strip().lower()
    if message_type == "text":
        return str((message.get("text") or {}).get("body") or "").strip(), "text.body"
    if message_type == "button":
        return str((message.get("button") or {}).get("text") or "").strip(), "button.text"
    if message_type == "interactive":
        interactive = message.get("interactive") or {}
        interactive_type = str(interactive.get("type") or "").strip().lower()
        if interactive_type == "button_reply":
            return str((interactive.get("button_reply") or {}).get("title") or "").strip(), "interactive.button_reply"
        if interactive_type == "list_reply":
            return str((interactive.get("list_reply") or {}).get("title") or "").strip(), "interactive.list_reply"
        if interactive_type == "nfm_reply":
            payload = str((interactive.get("nfm_reply") or {}).get("response_json") or "").strip()
            return payload or "[interactive_nfm_reply]", "interactive.nfm_reply"
    if message_type in {"image", "video", "document", "audio", "sticker"}:
        caption = _extract_caption_payload(message, message_type)
        return caption or f"[{message_type}]", f"{message_type}.caption"
    if message_type == "reaction":
        emoji = str((message.get("reaction") or {}).get("emoji") or "").strip()
        return emoji or "[reaction]", "reaction.emoji"
    if message_type == "location":
        payload = message.get("location") or {}
        if isinstance(payload, dict):
            name = str(payload.get("name") or "").strip()
            address = str(payload.get("address") or "").strip()
            lat = payload.get("latitude")
            lon = payload.get("longitude")
            parts = [part for part in [name, address] if part]
            coords = f"{lat},{lon}" if lat is not None and lon is not None else ""
            if coords:
                parts.append(coords)
            text = " | ".join(parts).strip()
            return text or "[location]", "location.payload"
        return "[location]", "location.payload"
    if message_type == "contacts":
        contacts = message.get("contacts") or []
        if isinstance(contacts, list) and contacts:
            names: list[str] = []
            for contact in contacts:
                if not isinstance(contact, dict):
                    continue
                formatted = str((contact.get("name") or {}).get("formatted_name") or "").strip()
                if formatted:
                    names.append(formatted)
            if names:
                return ", ".join(names), "contacts.formatted_name"
        return "[contacts]", "contacts.payload"
    return f"[{message_type or 'unknown'}]", "type_fallback"


def extract_youtube_video_id(video_url: str) -> str:
    parsed = urlparse(video_url)
    host = parsed.netloc.lower()

    if host in {"youtu.be", "www.youtu.be"}:
        video_id = parsed.path.strip("/")
        if video_id:
            return video_id

    if "youtube.com" in host:
        if parsed.path == "/watch":
            video_id = parse_qs(parsed.query).get("v", [""])[0]
            if video_id:
                return video_id
        if parsed.path.startswith("/shorts/"):
            parts = parsed.path.split("/")
            if len(parts) >= 3 and parts[2]:
                return parts[2]
        if parsed.path.startswith("/embed/"):
            parts = parsed.path.split("/")
            if len(parts) >= 3 and parts[2]:
                return parts[2]

    raise ValueError("No se pudo extraer un video id valido desde la URL indicada")


def init_db(db_path: Path) -> None:
    with sqlite3.connect(db_path) as conn:
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS events (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                created_at TEXT NOT NULL,
                user_id TEXT NOT NULL,
                token TEXT NOT NULL,
                event_name TEXT NOT NULL,
                details_json TEXT,
                ip_address TEXT,
                user_agent TEXT
            )
            """
        )
        init_device_telemetry_table(conn)
        conn.execute("CREATE INDEX IF NOT EXISTS idx_events_created_at ON events(created_at)")
        conn.execute("CREATE INDEX IF NOT EXISTS idx_events_user_id ON events(user_id)")
        conn.commit()


def insert_event(
    db_path: Path,
    *,
    user_id: str,
    token: str,
    event_name: str,
    details: dict | None,
    ip_address: str,
    user_agent: str,
    created_at: str | None = None,
) -> None:
    safe_name = (event_name or "unknown").strip()[:80]
    details_json = json.dumps(details or {}, ensure_ascii=True, separators=(",", ":"))
    with sqlite3.connect(db_path) as conn:
        conn.execute(
            """
            INSERT INTO events(created_at, user_id, token, event_name, details_json, ip_address, user_agent)
            VALUES (?, ?, ?, ?, ?, ?, ?)
            """,
            (
                created_at or utc_now(),
                user_id,
                token,
                safe_name,
                details_json,
                ip_address[:80],
                user_agent[:240],
            ),
        )
        conn.commit()


def create_app(db_path: Path, whatsapp_verify_token: str = "") -> Flask:
    app = Flask(__name__)
    app.config["DB_PATH"] = db_path
    app.config["WHATSAPP_VERIFY_TOKEN"] = (whatsapp_verify_token or "").strip()
    app.config["DEVICE_INGEST_TOKEN"] = os.getenv("DEVICE_INGEST_TOKEN", "").strip()
    init_db(db_path)

    @app.after_request
    def add_cors_headers(response: Response) -> Response:
        response.headers["Access-Control-Allow-Origin"] = "*"
        response.headers["Access-Control-Allow-Methods"] = "GET, POST, OPTIONS"
        response.headers["Access-Control-Allow-Headers"] = "Content-Type, Authorization"
        return response

    def get_ip_address() -> str:
        forwarded_for = request.headers.get("X-Forwarded-For", "")
        if forwarded_for:
            return forwarded_for.split(",")[0].strip()
        return request.remote_addr or ""

    def extract_bearer_token() -> str:
        auth_header = str(request.headers.get("Authorization") or "").strip()
        if auth_header.lower().startswith("bearer "):
            return auth_header[7:].strip()
        x_token = str(request.headers.get("X-Device-Token") or "").strip()
        return x_token

    @app.get("/")
    def home() -> Response:
        return Response(
            "Tracker activo. Usa /v/<token>, /logs, /device/telemetry y /dashboard/<archivo.html>.",
            mimetype="text/plain",
        )

    @app.get("/health")
    def health() -> Response:
        return jsonify({"status": "ok", "timestamp": utc_now()})

    @app.get("/dashboard/<path:file_name>")
    def dashboard_file(file_name: str) -> Response:
        safe_name = str(file_name or "").strip().replace("\\", "/")
        if not safe_name:
            abort(404)
            return Response("")
        candidate = (Path.cwd() / safe_name).resolve()
        cwd = Path.cwd().resolve()
        try:
            candidate.relative_to(cwd)
        except ValueError:
            abort(403, description="Ruta fuera del workspace")
            return Response("")
        if not candidate.exists() or not candidate.is_file():
            abort(404, description="Archivo no encontrado")
            return Response("")

        suffix = candidate.suffix.lower()
        mime = "text/plain"
        if suffix == ".html":
            mime = "text/html"
        elif suffix == ".json":
            mime = "application/json"
        elif suffix == ".css":
            mime = "text/css"
        elif suffix == ".js":
            mime = "application/javascript"
        elif suffix == ".png":
            mime = "image/png"
        elif suffix in {".jpg", ".jpeg"}:
            mime = "image/jpeg"
        elif suffix == ".webp":
            mime = "image/webp"
        elif suffix == ".gif":
            mime = "image/gif"

        return Response(candidate.read_bytes(), mimetype=mime)

    @app.get("/v/<token>")
    def video_landing(token: str) -> Response:
        try:
            payload = verify_tracking_token(token)
            user_id = str(payload["u"])
            video_id = extract_youtube_video_id(str(payload["v"]))
        except (TokenError, ValueError) as exc:
            abort(400, description=str(exc))
            return Response("")

        insert_event(
            app.config["DB_PATH"],
            user_id=user_id,
            token=token,
            event_name="page_open_server",
            details={"video_id": video_id},
            ip_address=get_ip_address(),
            user_agent=request.headers.get("User-Agent", ""),
        )

        html = (
            HTML_TEMPLATE.replace("__TOKEN__", token)
            .replace("__VIDEO_ID__", video_id)
            .replace("__USER_ID__", user_id)
        )
        return Response(html, mimetype="text/html")

    @app.get("/c/<token>")
    def click_redirect(token: str) -> Response:
        try:
            payload = verify_tracking_token(token)
            user_id = str(payload["u"])
            video_url = str(payload["v"])
        except TokenError as exc:
            abort(400, description=str(exc))
            return Response("")

        redirect_target = video_url
        insert_event(
            app.config["DB_PATH"],
            user_id=user_id,
            token=token,
            event_name="link_click",
            details={"video_url": video_url, "redirect_target": redirect_target, "redirect_mode": "video_url_302"},
            ip_address=get_ip_address(),
            user_agent=request.headers.get("User-Agent", ""),
        )
        return redirect(video_url, code=302)

    @app.post("/e/<token>")
    def event_ingest(token: str) -> Response:
        try:
            payload = verify_tracking_token(token)
            user_id = str(payload["u"])
        except TokenError as exc:
            abort(400, description=str(exc))
            return Response("")

        body = request.get_json(silent=True) or {}
        event_name = str(body.get("event", "unknown"))
        extra = body.get("extra")
        if not isinstance(extra, dict):
            extra = {}

        insert_event(
            app.config["DB_PATH"],
            user_id=user_id,
            token=token,
            event_name=event_name,
            details=extra,
            ip_address=get_ip_address(),
            user_agent=request.headers.get("User-Agent", ""),
        )
        return jsonify({"ok": True})

    @app.post("/device/telemetry")
    def device_telemetry_ingest() -> Response:
        expected_token = str(app.config.get("DEVICE_INGEST_TOKEN") or "").strip()
        if expected_token:
            provided = extract_bearer_token()
            if not provided or provided != expected_token:
                return jsonify({"ok": False, "error": "unauthorized"}), 401

        body = request.get_json(silent=True) or {}
        result = normalize_telemetry_payload(body)
        if not result.ok:
            return jsonify({"ok": False, "errors": result.errors}), 400

        row_id = insert_telemetry(
            str(app.config["DB_PATH"]),
            record=result.data,
            ip_address=get_ip_address(),
            user_agent=request.headers.get("User-Agent", ""),
        )
        return jsonify(
            {
                "ok": True,
                "id": row_id,
                "timestamp_utc": result.data.get("timestamp_utc"),
                "device_id": result.data.get("device_id"),
                "user_id": result.data.get("user_id"),
            }
        )

    @app.get("/device/telemetry")
    def device_telemetry_query() -> Response:
        user_id_filter = request.args.get("user_id", "").strip()
        device_id_filter = request.args.get("device_id", "").strip()
        utc_offset_text = request.args.get("utc_offset", "-03:00").strip()
        local_day_text = request.args.get("local_day", "").strip()
        order = request.args.get("order", "desc").strip().lower()
        limit_raw = request.args.get("limit", "").strip()
        km_per_liter_raw = request.args.get("km_per_liter", "").strip()
        fuel_price_raw = request.args.get("fuel_price", "").strip()

        if order not in {"asc", "desc"}:
            order = "desc"

        try:
            target_tz = parse_utc_offset(utc_offset_text)
        except ValueError as exc:
            return jsonify({"ok": False, "error": str(exc)}), 400

        if local_day_text:
            try:
                local_day = datetime.fromisoformat(local_day_text).date()
            except ValueError:
                return jsonify({"ok": False, "error": "local_day invalido, usa YYYY-MM-DD"}), 400
        else:
            local_day = datetime.now(target_tz).date()

        try:
            limit_value = max(1, min(30000, int(limit_raw))) if limit_raw else 5000
        except ValueError:
            limit_value = 5000
        try:
            km_per_liter = float(km_per_liter_raw) if km_per_liter_raw else 12.0
        except ValueError:
            km_per_liter = 12.0
        try:
            fuel_price = float(fuel_price_raw) if fuel_price_raw else 1300.0
        except ValueError:
            fuel_price = 1300.0

        rows = fetch_telemetry_rows(
            str(app.config["DB_PATH"]),
            user_id=user_id_filter,
            device_id=device_id_filter,
            local_day=local_day,
            target_tz=target_tz,
            limit=limit_value,
            order=order,
        )
        summary = build_telemetry_summary(rows)
        fuel = estimate_fuel(
            float(summary.get("distance_km") or 0.0),
            km_per_liter=km_per_liter,
            fuel_price=fuel_price,
        )
        return jsonify(
            {
                "ok": True,
                "generated_at_utc": utc_now(),
                "query": {
                    "user_id": user_id_filter,
                    "device_id": device_id_filter,
                    "utc_offset": utc_offset_text,
                    "local_day": local_day.isoformat(),
                    "order": order,
                    "limit": limit_value,
                },
                "summary": summary,
                "fuel": fuel,
                "rows": rows,
            }
        )

    @app.get("/device/trips-summary")
    def device_trips_summary() -> Response:
        user_id_filter = request.args.get("user_id", "").strip()
        device_id_filter = request.args.get("device_id", "").strip()
        utc_offset_text = request.args.get("utc_offset", "-03:00").strip()
        local_day_text = request.args.get("local_day", "").strip()
        km_per_liter_raw = request.args.get("km_per_liter", "").strip()
        fuel_price_raw = request.args.get("fuel_price", "").strip()

        try:
            target_tz = parse_utc_offset(utc_offset_text)
        except ValueError as exc:
            return jsonify({"ok": False, "error": str(exc)}), 400

        if local_day_text:
            try:
                local_day = datetime.fromisoformat(local_day_text).date()
            except ValueError:
                return jsonify({"ok": False, "error": "local_day invalido, usa YYYY-MM-DD"}), 400
        else:
            local_day = datetime.now(target_tz).date()

        try:
            km_per_liter = float(km_per_liter_raw) if km_per_liter_raw else 12.0
        except ValueError:
            km_per_liter = 12.0
        try:
            fuel_price = float(fuel_price_raw) if fuel_price_raw else 1300.0
        except ValueError:
            fuel_price = 1300.0

        rows = fetch_telemetry_rows(
            str(app.config["DB_PATH"]),
            user_id=user_id_filter,
            device_id=device_id_filter,
            local_day=local_day,
            target_tz=target_tz,
            limit=30000,
            order="asc",
        )
        summary = build_telemetry_summary(rows)
        fuel = estimate_fuel(
            float(summary.get("distance_km") or 0.0),
            km_per_liter=km_per_liter,
            fuel_price=fuel_price,
        )
        return jsonify(
            {
                "ok": True,
                "generated_at_utc": utc_now(),
                "query": {
                    "user_id": user_id_filter,
                    "device_id": device_id_filter,
                    "utc_offset": utc_offset_text,
                    "local_day": local_day.isoformat(),
                },
                "summary": summary,
                "fuel": fuel,
            }
        )

    @app.get("/whatsapp/webhook")
    def whatsapp_webhook_verify() -> Response:
        mode = request.args.get("hub.mode", "").strip()
        verify_token = request.args.get("hub.verify_token", "").strip()
        challenge = request.args.get("hub.challenge", "").strip()
        expected_token = app.config.get("WHATSAPP_VERIFY_TOKEN", "").strip()
        if not expected_token:
            expected_token = os.getenv("WHATSAPP_VERIFY_TOKEN", "").strip()

        if mode == "subscribe" and expected_token and verify_token == expected_token:
            return Response(challenge, mimetype="text/plain")
        abort(403, description="Webhook verification failed")
        return Response("")

    @app.post("/whatsapp/webhook")
    def whatsapp_webhook_ingest() -> Response:
        body = request.get_json(silent=True) or {}
        summary_details = {"object": body.get("object"), "entry_count": 0, "fields": []}
        if isinstance(body.get("entry"), list):
            summary_details["entry_count"] = len(body.get("entry"))
            fields: list[str] = []
            for entry in body.get("entry", []):
                if not isinstance(entry, dict):
                    continue
                for change in entry.get("changes", []):
                    if not isinstance(change, dict):
                        continue
                    field_name = str(change.get("field") or "").strip()
                    if field_name:
                        fields.append(field_name)
            summary_details["fields"] = sorted(set(fields))

        insert_event(
            app.config["DB_PATH"],
            user_id="webhook",
            token="whatsapp_webhook",
            event_name="whatsapp_webhook_received",
            details=summary_details,
            ip_address=get_ip_address(),
            user_agent=request.headers.get("User-Agent", ""),
        )

        entries = body.get("entry")
        if not isinstance(entries, list):
            return jsonify({"ok": True, "inserted": 0})

        inserted = 0
        for entry in entries:
            if not isinstance(entry, dict):
                continue
            for change in entry.get("changes", []):
                if not isinstance(change, dict):
                    continue
                value = change.get("value") or {}
                if not isinstance(value, dict):
                    continue

                contacts_by_wa_id: dict[str, str] = {}
                for contact in value.get("contacts", []):
                    if not isinstance(contact, dict):
                        continue
                    wa_id = str(contact.get("wa_id") or "").strip()
                    name = str((contact.get("profile") or {}).get("name") or "").strip()
                    if wa_id:
                        contacts_by_wa_id[wa_id] = name

                for message in value.get("messages", []):
                    if not isinstance(message, dict):
                        continue
                    user_id = str(message.get("from") or "").strip()
                    if not user_id:
                        continue

                    created_at = parse_unix_timestamp(str(message.get("timestamp") or ""))
                    message_type = str(message.get("type") or "").strip().lower()
                    message_text, text_source = extract_whatsapp_message_text(message)
                    normalized_text = normalize_text_for_intent(message_text)
                    intent, intent_score = detect_reply_intent(message_text)
                    profile_name = contacts_by_wa_id.get(user_id, "")

                    insert_event(
                        app.config["DB_PATH"],
                        user_id=user_id,
                        token="whatsapp_webhook",
                        event_name="whatsapp_reply",
                        details={
                            "message_id": str(message.get("id") or ""),
                            "message_type": message_type,
                            "text": message_text,
                            "text_normalized": normalized_text,
                            "text_source": text_source,
                            "intent": intent,
                            "intent_score": intent_score,
                            "has_text": bool(str(message_text or "").strip()),
                            "profile_name": profile_name,
                            "from": user_id,
                            "raw_message": message,
                        },
                        ip_address=get_ip_address(),
                        user_agent=request.headers.get("User-Agent", ""),
                        created_at=created_at,
                    )
                    inserted += 1

                for status in value.get("statuses", []):
                    if not isinstance(status, dict):
                        continue
                    recipient = str(status.get("recipient_id") or "").strip()
                    if not recipient:
                        continue
                    created_at = parse_unix_timestamp(str(status.get("timestamp") or ""))

                    insert_event(
                        app.config["DB_PATH"],
                        user_id=recipient,
                        token="whatsapp_webhook",
                        event_name="whatsapp_status",
                        details={
                            "status": str(status.get("status") or ""),
                            "conversation_id": str((status.get("conversation") or {}).get("id") or ""),
                            "message_id": str(status.get("id") or ""),
                            "pricing_category": str((status.get("pricing") or {}).get("category") or ""),
                        },
                        ip_address=get_ip_address(),
                        user_agent=request.headers.get("User-Agent", ""),
                        created_at=created_at,
                    )
                    inserted += 1

        return jsonify({"ok": True, "inserted": inserted})

    @app.get("/logs")
    def logs() -> Response:
        user_id_filter = request.args.get("user_id", "").strip()
        limit_raw = request.args.get("limit")
        order = request.args.get("order", "desc").strip().lower()
        sort_by = request.args.get("sort_by", "created_at").strip().lower()
        if order not in {"asc", "desc"}:
            order = "desc"
        if sort_by not in {"id", "created_at"}:
            sort_by = "created_at"

        query = """
            SELECT id, created_at, user_id, event_name, details_json, ip_address
            FROM events
        """
        params: list = []
        if user_id_filter:
            query += " WHERE user_id = ?"
            params.append(user_id_filter)
        order_sql = "ASC" if order == "asc" else "DESC"
        if sort_by == "id":
            query += f" ORDER BY id {order_sql}"
        else:
            query += f" ORDER BY created_at {order_sql}, id {order_sql}"

        if limit_raw is not None and str(limit_raw).strip() != "":
            try:
                limit_value = max(1, min(10000, int(str(limit_raw).strip())))
            except ValueError:
                limit_value = 100
            query += " LIMIT ?"
            params.append(limit_value)

        with sqlite3.connect(app.config["DB_PATH"]) as conn:
            conn.row_factory = sqlite3.Row
            rows = conn.execute(query, params).fetchall()

        items = []
        for row in rows:
            items.append(
                {
                    "id": row["id"],
                    "created_at": row["created_at"],
                    "user_id": row["user_id"],
                    "event_name": row["event_name"],
                    "details": json.loads(row["details_json"] or "{}"),
                    "ip_address": row["ip_address"],
                }
            )
        return jsonify({"count": len(items), "items": items})

    @app.get("/whatsapp-replies")
    def whatsapp_replies() -> Response:
        user_id_filter = request.args.get("user_id", "").strip()
        limit_raw = request.args.get("limit")
        order = request.args.get("order", "desc").strip().lower()
        if order not in {"asc", "desc"}:
            order = "desc"
        order_sql = "ASC" if order == "asc" else "DESC"

        query = """
            SELECT id, created_at, user_id, event_name, details_json, ip_address
            FROM events
            WHERE event_name = 'whatsapp_reply'
        """
        params: list = []
        if user_id_filter:
            query += " AND user_id = ?"
            params.append(user_id_filter)
        query += f" ORDER BY created_at {order_sql}, id {order_sql}"

        if limit_raw is not None and str(limit_raw).strip() != "":
            try:
                limit_value = max(1, min(10000, int(str(limit_raw).strip())))
            except ValueError:
                limit_value = 100
            query += " LIMIT ?"
            params.append(limit_value)

        with sqlite3.connect(app.config["DB_PATH"]) as conn:
            conn.row_factory = sqlite3.Row
            rows = conn.execute(query, params).fetchall()

        items = []
        for row in rows:
            items.append(
                {
                    "id": row["id"],
                    "created_at": row["created_at"],
                    "user_id": row["user_id"],
                    "event_name": row["event_name"],
                    "details": json.loads(row["details_json"] or "{}"),
                    "ip_address": row["ip_address"],
                }
            )
        return jsonify({"count": len(items), "items": items})

    @app.get("/respaldo-real-data")
    def respaldo_real_data() -> Response:
        user_id_filter = normalize_user_id(request.args.get("user_id", ""))
        utc_offset_text = request.args.get("utc_offset", "-03:00").strip()
        local_day_text = request.args.get("local_day", "").strip()
        limit_raw = request.args.get("limit", "").strip()
        direction_filter = request.args.get("direction", "").strip().lower()

        try:
            target_tz = parse_utc_offset(utc_offset_text)
        except ValueError as exc:
            return jsonify({"ok": False, "error": str(exc)}), 400

        if local_day_text:
            try:
                local_day = datetime.fromisoformat(local_day_text).date()
            except ValueError:
                return jsonify({"ok": False, "error": "local_day invalido, usa YYYY-MM-DD"}), 400
        else:
            local_day = datetime.now(target_tz).date()

        try:
            limit_value = max(1, min(20000, int(limit_raw))) if limit_raw else 10000
        except ValueError:
            limit_value = 10000

        query = """
            SELECT id, created_at, user_id, event_name, details_json, ip_address
            FROM events
            WHERE event_name IN ('whatsapp_reply', 'whatsapp_outbound_local', 'whatsapp_outbound_cloud', 'whatsapp_status')
        """
        params: list = []
        if user_id_filter:
            query += " AND user_id = ?"
            params.append(user_id_filter)
        query += " ORDER BY created_at DESC, id DESC LIMIT ?"
        params.append(limit_value)

        with sqlite3.connect(app.config["DB_PATH"]) as conn:
            conn.row_factory = sqlite3.Row
            rows = conn.execute(query, params).fetchall()

        events: list[dict] = []
        for row in rows:
            created_at_utc = str(row["created_at"] or "").strip()
            created_at_dt = parse_iso_utc(created_at_utc)
            if created_at_dt == datetime.min.replace(tzinfo=timezone.utc):
                continue
            if created_at_dt.astimezone(target_tz).date() != local_day:
                continue

            try:
                details = json.loads(row["details_json"] or "{}")
            except json.JSONDecodeError:
                details = {}
            if not isinstance(details, dict):
                details = {}

            event_name = str(row["event_name"] or "").strip()
            direction = "status"
            if event_name == "whatsapp_reply":
                direction = "inbound"
            elif event_name in {"whatsapp_outbound_local", "whatsapp_outbound_cloud"}:
                direction = "outbound"
            if direction_filter == "chat" and direction == "status":
                continue
            if direction_filter in {"inbound", "outbound", "status"} and direction != direction_filter:
                continue

            events.append(
                {
                    "id": int(row["id"] or 0),
                    "created_at_utc": created_at_utc,
                    "created_at_local": format_local_iso(created_at_utc, target_tz),
                    "user_id": str(row["user_id"] or "").strip(),
                    "event_name": event_name,
                    "direction": direction,
                    "message_text": extract_respaldo_message(event_name, details),
                    "profile_name": str(details.get("profile_name") or "").strip(),
                    "message_id": _first_non_empty(details.get("message_id"), details.get("cloud_message_id")),
                    "ip_address": str(row["ip_address"] or "").strip(),
                    "status": str(details.get("status") or "").strip(),
                    "details_json": json.dumps(details, ensure_ascii=False, separators=(",", ":")),
                }
            )

        latest_name_by_user: dict[str, str] = {}
        for event in events:
            user_id = str(event.get("user_id") or "").strip()
            name = str(event.get("profile_name") or "").strip()
            if user_id and name and user_id not in latest_name_by_user:
                latest_name_by_user[user_id] = name
        for event in events:
            user_id = str(event.get("user_id") or "").strip()
            if not str(event.get("profile_name") or "").strip():
                event["profile_name"] = latest_name_by_user.get(user_id, "N/D")

        contacts_map: dict[str, dict] = {}
        for event in events:
            user_id = str(event.get("user_id") or "").strip()
            if not user_id:
                continue
            if user_id not in contacts_map:
                contacts_map[user_id] = {
                    "user_id": user_id,
                    "profile_name": str(event.get("profile_name") or "").strip() or "N/D",
                    "messages_count": 0,
                    "last_event_utc": str(event.get("created_at_utc") or ""),
                    "last_message_preview": str(event.get("message_text") or "")[:180],
                }
            bucket = contacts_map[user_id]
            bucket["messages_count"] += 1
            name = str(event.get("profile_name") or "").strip()
            if name and name != "N/D":
                bucket["profile_name"] = name
            current_last = parse_iso_utc(str(bucket.get("last_event_utc") or ""))
            new_time = parse_iso_utc(str(event.get("created_at_utc") or ""))
            if new_time >= current_last:
                bucket["last_event_utc"] = str(event.get("created_at_utc") or "")
                bucket["last_message_preview"] = str(event.get("message_text") or "")[:180]

        contacts = list(contacts_map.values())
        contacts.sort(key=lambda row: int(row.get("messages_count") or 0), reverse=True)

        inbound = sum(1 for row in events if str(row.get("direction") or "") == "inbound")
        outbound = sum(1 for row in events if str(row.get("direction") or "") == "outbound")
        status = sum(1 for row in events if str(row.get("direction") or "") == "status")
        unique_contacts = {
            str(row.get("user_id") or "").strip() for row in events if str(row.get("user_id") or "").strip()
        }
        if user_id_filter:
            numero_respaldo = user_id_filter
        elif len(unique_contacts) == 1:
            numero_respaldo = next(iter(unique_contacts))
        elif len(unique_contacts) > 1:
            numero_respaldo = "multiple"
        else:
            numero_respaldo = "N/D"

        return jsonify(
            {
                "ok": True,
                "generated_at_utc": utc_now(),
                "local_day": local_day.isoformat(),
                "utc_offset": utc_offset_text,
                "direction": direction_filter or "all",
                "summary": {
                    "numero_respaldo": numero_respaldo,
                    "contactos_respaldo": len(unique_contacts),
                    "mensajes_respaldo": len(events),
                    "respuestas_inbound": inbound,
                    "envios_outbound": outbound,
                    "estados_status": status,
                },
                "contacts": contacts,
                "events": events,
            }
        )

    return app


def main() -> None:
    parser = argparse.ArgumentParser(description="Servidor de tracking para video de induccion")
    parser.add_argument("--host", default="127.0.0.1", help="Host del servidor")
    parser.add_argument("--port", type=int, default=8000, help="Puerto del servidor")
    parser.add_argument("--db-path", default="tracking_events.db", help="Ruta del archivo SQLite")
    parser.add_argument(
        "--whatsapp-verify-token",
        default=os.getenv("WHATSAPP_VERIFY_TOKEN", ""),
        help="Token de verificacion webhook WhatsApp (o WHATSAPP_VERIFY_TOKEN)",
    )
    args = parser.parse_args()

    app = create_app(Path(args.db_path), whatsapp_verify_token=args.whatsapp_verify_token)
    if not str(args.whatsapp_verify_token or "").strip():
        print("Aviso: WHATSAPP_VERIFY_TOKEN vacio. La verificacion del webhook devolvera 403.")
    app.run(host=args.host, port=args.port, debug=False)


if __name__ == "__main__":
    main()
