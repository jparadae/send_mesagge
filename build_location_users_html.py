import argparse
from collections import Counter
import html
import json
import os
import re
from datetime import datetime, timedelta, timezone
from typing import Any
from urllib.parse import urlparse, urlunparse

from location_from_logs import (
    fetch_logs,
    is_public_ip,
    locate_ip,
    reverse_geocode_google,
)


def now_utc() -> str:
    return datetime.now(timezone.utc).isoformat()


def parse_utc_offset(offset_text: str) -> timezone:
    text = (offset_text or "").strip()
    if not re.fullmatch(r"[+-][0-9]{2}:[0-9]{2}", text):
        raise ValueError("utc_offset invalido. Usa formato +/-HH:MM, por ejemplo -03:00")
    sign = -1 if text[0] == "-" else 1
    hours = int(text[1:3])
    minutes = int(text[4:6])
    delta = timedelta(hours=hours, minutes=minutes) * sign
    return timezone(delta)


def utc_offset_minutes(offset_text: str) -> int:
    tz = parse_utc_offset(offset_text)
    delta = tz.utcoffset(None) or timedelta(0)
    return int(delta.total_seconds() // 60)


def build_replies_api_url(logs_url: str) -> str:
    parsed = urlparse((logs_url or "").strip())
    path = parsed.path or ""
    if path.endswith("/logs"):
        path = path[: -len("/logs")] + "/whatsapp-replies"
    elif path:
        path = path.rstrip("/") + "/whatsapp-replies"
    else:
        path = "/whatsapp-replies"
    return urlunparse((parsed.scheme, parsed.netloc, path, "", "", ""))


def json_for_script(value: Any) -> str:
    return json.dumps(value, ensure_ascii=False).replace("</", "<\\/")


def format_event_time(iso_text: str, target_tz: timezone) -> str:
    raw = (iso_text or "").strip()
    if not raw:
        return "N/D"
    try:
        dt = datetime.fromisoformat(raw.replace("Z", "+00:00"))
    except ValueError:
        return raw
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(target_tz).strftime("%Y-%m-%d %H:%M")


def parse_sort_datetime(iso_text: str) -> datetime:
    raw = (iso_text or "").strip()
    if not raw:
        return datetime.min.replace(tzinfo=timezone.utc)
    try:
        dt = datetime.fromisoformat(raw.replace("Z", "+00:00"))
    except ValueError:
        return datetime.min.replace(tzinfo=timezone.utc)
    if dt.tzinfo is None:
        return dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc)


def try_float(value: Any) -> float | None:
    try:
        return float(value)
    except (TypeError, ValueError):
        return None


def normalize_text(value: Any) -> str:
    text = "" if value is None else str(value)
    if "Ã" in text:
        try:
            return text.encode("latin1").decode("utf-8")
        except UnicodeError:
            return text
    return text


def extract_state(item: dict[str, Any]) -> str:
    details = item.get("details")
    if isinstance(details, dict):
        state = details.get("state")
        if state:
            return str(state).strip()

    event_name = str(item.get("event_name") or "").strip()
    if event_name == "whatsapp_reply":
        return "reply_received"
    if event_name in {"link_click", "page_open_server"}:
        return "clicked"
    return ""


def extract_lat_lon(details: dict[str, Any]) -> tuple[float | None, float | None]:
    lat_keys = ["latitude", "lat", "geo_latitude"]
    lon_keys = ["longitude", "lon", "lng", "geo_longitude"]

    latitude = None
    longitude = None
    for key in lat_keys:
        latitude = try_float(details.get(key))
        if latitude is not None:
            break
    for key in lon_keys:
        longitude = try_float(details.get(key))
        if longitude is not None:
            break
    return latitude, longitude


def to_maps_url(latitude: float | None, longitude: float | None) -> str:
    if latitude is None or longitude is None:
        return ""
    return f"https://www.google.com/maps?q={latitude},{longitude}"


def extract_reply_text(event_name: str, details: dict[str, Any]) -> str:
    if event_name == "whatsapp_reply":
        candidates = [
            details.get("text"),
            details.get("message_text"),
            details.get("body"),
            details.get("message"),
        ]
        for value in candidates:
            text = str(value or "").strip()
            if text:
                return text
        message_type = str(details.get("message_type") or "").strip()
        return f"[{message_type}]" if message_type else "[sin texto]"
    if event_name == "whatsapp_outbound_local":
        return str(details.get("message_text") or "[mensaje enviado]").strip()
    if event_name == "whatsapp_outbound_cloud":
        return str(details.get("message_text") or "[mensaje enviado cloud]").strip()
    if event_name == "whatsapp_status":
        status = str(details.get("status") or "").strip()
        return f"status: {status}" if status else "[sin status]"
    return ""


def resolve_location(
    *,
    ip_address: str,
    details: dict[str, Any],
    google_api_key: str,
    ip_cache: dict[str, dict[str, Any]],
    coord_cache: dict[str, str],
) -> dict[str, Any]:
    latitude, longitude = extract_lat_lon(details)
    if latitude is not None and longitude is not None:
        maps_url = to_maps_url(latitude, longitude)
        coord_key = f"{latitude},{longitude}"
        google_address = ""

        if coord_key in coord_cache:
            google_address = coord_cache[coord_key]
        elif google_api_key:
            google_address, _ = reverse_geocode_google(latitude, longitude, google_api_key)
            google_address = normalize_text(google_address or "")
            coord_cache[coord_key] = google_address

        return {
            "latitude": latitude,
            "longitude": longitude,
            "google_address": google_address,
            "google_maps_url": maps_url,
            "location_source": "browser_coords",
        }

    if ip_address not in ip_cache:
        if is_public_ip(ip_address):
            location = locate_ip(ip_address, google_api_key)
            ip_cache[ip_address] = {
                "latitude": location.latitude,
                "longitude": location.longitude,
                "google_address": normalize_text(location.google_address or ""),
                "google_maps_url": to_maps_url(location.latitude, location.longitude),
                "location_source": "ip_approx",
            }
        else:
            ip_cache[ip_address] = {
                "latitude": None,
                "longitude": None,
                "google_address": "IP privada/local/no valida",
                "google_maps_url": "",
                "location_source": "ip_private",
            }

    return ip_cache[ip_address]


def build_ordered_rows(
    logs: list[dict[str, Any]],
    google_api_key: str,
    target_tz: timezone,
    order: str,
) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    ip_cache: dict[str, dict[str, Any]] = {}
    coord_cache: dict[str, str] = {}

    for item in logs:
        user_id = str(item.get("user_id") or "").strip()
        ip_address = str(item.get("ip_address") or "").strip()
        created_at = str(item.get("created_at") or "").strip()
        event_name = str(item.get("event_name") or "").strip()
        details = item.get("details")
        if not isinstance(details, dict):
            details = {}

        location = resolve_location(
            ip_address=ip_address,
            details=details,
            google_api_key=google_api_key,
            ip_cache=ip_cache,
            coord_cache=coord_cache,
        )

        rows.append(
            {
                "event_id": int(item.get("id") or 0),
                "created_at_utc": created_at,
                "created_at_local": format_event_time(created_at, target_tz),
                "created_at": created_at,
                "user_id": user_id,
                "ip_address": ip_address,
                "event_name": event_name,
                "state": extract_state(item) or "N/D",
                "reply_text": extract_reply_text(event_name, details),
                "latitude": location["latitude"],
                "longitude": location["longitude"],
                "google_address": location["google_address"],
                "google_maps_url": location["google_maps_url"],
                "location_source": location["location_source"],
                "details": details,
                "details_json": json.dumps(details, ensure_ascii=False, separators=(",", ":")),
            }
        )

    normalized_order = (order or "").strip().lower()
    reverse_sort = normalized_order != "asc"
    rows.sort(
        key=lambda row: (parse_sort_datetime(str(row.get("created_at_utc") or "")), int(row.get("event_id") or 0)),
        reverse=reverse_sort,
    )
    return rows


def build_reply_rows(logs: list[dict[str, Any]], target_tz: timezone, order: str) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    for item in logs:
        event_name = str(item.get("event_name") or "").strip()
        if event_name != "whatsapp_reply":
            continue
        details = item.get("details")
        if not isinstance(details, dict):
            details = {}

        user_id = str(item.get("user_id") or "").strip()
        created_at = str(item.get("created_at") or "").strip()
        message_id = str(details.get("message_id") or "").strip()
        text = str(details.get("text") or details.get("message_text") or "").strip()
        profile_name = str(details.get("profile_name") or "").strip()
        message_type = str(details.get("message_type") or "").strip()
        if not text:
            text = f"[{message_type}]" if message_type else "[sin texto]"

        rows.append(
            {
                "event_id": int(item.get("id") or 0),
                "created_at_utc": created_at,
                "created_at_local": format_event_time(created_at, target_tz),
                "user_id": user_id,
                "profile_name": profile_name,
                "text": text,
                "text_normalized": str(details.get("text_normalized") or "").strip(),
                "intent": str(details.get("intent") or "").strip(),
                "intent_score": details.get("intent_score"),
                "message_id": message_id,
                "ip_address": str(item.get("ip_address") or "").strip(),
                "details_json": json.dumps(details, ensure_ascii=False, separators=(",", ":")),
            }
        )

    normalized_order = (order or "").strip().lower()
    reverse_sort = normalized_order != "asc"
    rows.sort(
        key=lambda row: (parse_sort_datetime(str(row.get("created_at_utc") or "")), int(row.get("event_id") or 0)),
        reverse=reverse_sort,
    )
    return rows


def html_cell(value: Any) -> str:
    return html.escape("" if value is None else str(value))


def compact_text(value: str, max_len: int = 180) -> str:
    text = str(value or "").replace("\r", " ").replace("\n", " ").strip()
    if len(text) <= max_len:
        return text
    return text[: max_len - 1] + "..."


def render_html(
    rows: list[dict[str, Any]],
    reply_rows: list[dict[str, Any]],
    *,
    generated_at: str,
    logs_url: str,
    replies_api_url: str,
    user_filter: str,
    replies_user_scope: str,
    utc_offset: str,
    utc_offset_mins: int,
    reply_refresh_seconds: int,
    reply_page_size: int,
    order: str,
    sort_by: str,
) -> str:
    event_counts = Counter((row.get("event_name") or "N/D") for row in rows)
    counts_line = ", ".join(f"{name}: {count}" for name, count in event_counts.most_common()) if event_counts else "N/D"
    whatsapp_events = {
        "whatsapp_reply",
        "whatsapp_status",
        "whatsapp_outbound_local",
        "whatsapp_outbound_cloud",
    }

    def whatsapp_text(row: dict[str, Any]) -> str:
        event_name = str(row.get("event_name") or "").strip()
        details = row.get("details")
        if not isinstance(details, dict):
            details = {}
        if event_name == "whatsapp_reply":
            return compact_text(str(row.get("reply_text") or "[sin texto]").strip(), max_len=220)
        if event_name == "whatsapp_outbound_local":
            message_text = str(details.get("message_text") or "[sin texto]").strip()
            return compact_text(message_text, max_len=220)
        if event_name == "whatsapp_outbound_cloud":
            message_text = str(details.get("message_text") or "[sin texto]").strip()
            return compact_text(message_text, max_len=220)
        if event_name == "whatsapp_status":
            status = str(details.get("status") or "").strip()
            return f"status: {status}" if status else "[sin status]"
        return ""

    body_rows = []
    for row in rows:
        maps_ref = row["google_maps_url"] or ""
        maps_text = row["google_address"] or maps_ref or "N/D"
        maps_html = (
            f'<a href="{html_cell(maps_ref)}" target="_blank" rel="noopener noreferrer">{html_cell(maps_text)}</a>'
            if maps_ref
            else html_cell(maps_text)
        )
        body_rows.append(
            "<tr>"
            f"<td>{html_cell(row['created_at_local'])}</td>"
            f"<td>{html_cell(row['user_id'] or 'N/D')}</td>"
            f"<td>{html_cell(row['ip_address'] or 'N/D')}</td>"
            f"<td>{html_cell(row['event_name'] or 'N/D')}</td>"
            f"<td>{html_cell(row['state'])}</td>"
            f"<td>{html_cell(row['reply_text'])}</td>"
            f"<td>{html_cell(row['latitude'])}</td>"
            f"<td>{html_cell(row['longitude'])}</td>"
            f"<td>{maps_html}</td>"
            f"<td>{html_cell(row['location_source'])}</td>"
            f"<td>{html_cell(row['details_json'])}</td>"
            "</tr>"
        )

    if not body_rows:
        body_rows.append('<tr><td colspan="11">Sin datos para los filtros indicados.</td></tr>')

    whatsapp_rows = []
    for row in rows:
        event_name = str(row.get("event_name") or "").strip()
        if event_name not in whatsapp_events:
            continue
        whatsapp_rows.append(
            "<tr>"
            f"<td>{html_cell(row['created_at_local'])}</td>"
            f"<td>{html_cell(row['user_id'] or 'N/D')}</td>"
            f"<td>{html_cell(event_name)}</td>"
            f"<td>{html_cell(whatsapp_text(row))}</td>"
            f"<td>{html_cell(row['details_json'])}</td>"
            "</tr>"
        )
    if not whatsapp_rows:
        whatsapp_rows.append('<tr><td colspan="5">Sin eventos de WhatsApp en la base.</td></tr>')

    reply_table_rows = []
    for row in reply_rows:
        reply_table_rows.append(
            "<tr>"
            f"<td>{html_cell(row['created_at_local'])}</td>"
            f"<td>{html_cell(row['user_id'] or 'N/D')}</td>"
            f"<td>{html_cell(row['profile_name'] or 'N/D')}</td>"
            f"<td>{html_cell(row['text'])}</td>"
            f"<td>{html_cell(row['text_normalized'] or 'N/D')}</td>"
            f"<td>{html_cell(row['intent'] or 'N/D')}</td>"
            f"<td>{html_cell(row['intent_score'] if row['intent_score'] is not None else 'N/D')}</td>"
            f"<td>{html_cell(row['message_id'] or 'N/D')}</td>"
            f"<td>{html_cell(row['ip_address'] or 'N/D')}</td>"
            f"<td>{html_cell(row['details_json'])}</td>"
            "</tr>"
        )
    if not reply_table_rows:
        reply_table_rows.append('<tr><td colspan="10">Sin eventos whatsapp_reply en la base.</td></tr>')

    user_label = user_filter or "todos"
    order_label = "ascendente" if (order or "").strip().lower() == "asc" else "descendente"
    sort_label = "created_at" if (sort_by or "").strip().lower() == "created_at" else "id"
    replies_scope_label = "todos los usuarios" if replies_user_scope == "all" else f"user_id={user_label}"
    refresh_seconds = max(5, int(reply_refresh_seconds or 30))
    page_size = max(1, int(reply_page_size or 10))
    seed_rows_json = json_for_script(reply_rows)
    replies_api_url_json = json_for_script(replies_api_url)
    user_filter_json = json_for_script(user_filter.strip())
    replies_scope_json = json_for_script(replies_user_scope.strip())
    order_json = json_for_script(order.strip().lower())
    return f"""<!doctype html>
<html lang="es">
<head>
  <meta charset="utf-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1" />
  <title>location_users</title>
  <style>
    :root {{
      --bg: #f7fafc;
      --fg: #0f172a;
      --muted: #475569;
      --table-border: #dbe3ec;
      --header-bg: #0b4a6f;
      --header-fg: #ffffff;
      --row-alt: #f9fcff;
    }}
    body {{
      margin: 0;
      background: var(--bg);
      color: var(--fg);
      font-family: "Segoe UI", Tahoma, sans-serif;
      padding: 24px;
    }}
    h1 {{
      margin: 0 0 8px 0;
      font-size: 1.4rem;
    }}
    .meta {{
      color: var(--muted);
      margin-bottom: 16px;
      line-height: 1.4;
    }}
    .note {{
      color: #7c2d12;
      background: #fff7ed;
      border: 1px solid #fed7aa;
      border-radius: 8px;
      padding: 10px;
      margin-bottom: 16px;
    }}
    .table-wrap {{
      overflow-x: auto;
      border: 1px solid var(--table-border);
      background: white;
      border-radius: 10px;
    }}
    table {{
      border-collapse: collapse;
      width: 100%;
    }}
    .main-table {{
      min-width: 1700px;
    }}
    .wa-table {{
      min-width: 1100px;
      table-layout: fixed;
    }}
    .reply-table {{
      min-width: 1400px;
      table-layout: fixed;
      margin-bottom: 16px;
    }}
    thead th {{
      background: var(--header-bg);
      color: var(--header-fg);
      text-align: left;
      padding: 10px;
      font-size: 0.9rem;
      position: sticky;
      top: 0;
    }}
    tbody td {{
      border-top: 1px solid var(--table-border);
      padding: 10px;
      font-size: 0.86rem;
      vertical-align: top;
      white-space: nowrap;
    }}
    tbody td:last-child {{
      max-width: 420px;
      white-space: normal;
      word-break: break-word;
      font-family: Consolas, monospace;
      font-size: 0.8rem;
    }}
    .wa-table tbody td {{
      white-space: normal;
      word-break: break-word;
    }}
    .wa-table tbody td:nth-child(1),
    .wa-table tbody td:nth-child(2),
    .wa-table tbody td:nth-child(3) {{
      white-space: nowrap;
      width: 150px;
    }}
    .wa-table tbody td:nth-child(4) {{
      width: 360px;
      font-family: "Segoe UI", Tahoma, sans-serif;
      font-size: 0.86rem;
    }}
    .wa-table tbody td:nth-child(5) {{
      width: 430px;
      font-family: Consolas, monospace;
      font-size: 0.8rem;
    }}
    .reply-table tbody td {{
      white-space: normal;
      word-break: break-word;
    }}
    .reply-table tbody td:nth-child(1),
    .reply-table tbody td:nth-child(2),
    .reply-table tbody td:nth-child(3),
    .reply-table tbody td:nth-child(6),
    .reply-table tbody td:nth-child(7),
    .reply-table tbody td:nth-child(8),
    .reply-table tbody td:nth-child(9) {{
      white-space: nowrap;
    }}
    .reply-table tbody td:nth-child(4) {{
      width: 300px;
      font-family: "Segoe UI", Tahoma, sans-serif;
      font-size: 0.86rem;
    }}
    .reply-table tbody td:nth-child(5) {{
      width: 280px;
      font-family: "Segoe UI", Tahoma, sans-serif;
      font-size: 0.86rem;
    }}
    .reply-table tbody td:nth-child(10) {{
      width: 380px;
      font-family: Consolas, monospace;
      font-size: 0.8rem;
    }}
    tbody tr:nth-child(even) {{
      background: var(--row-alt);
    }}
    a {{
      color: #0a66c2;
    }}
    .reply-toolbar {{
      display: flex;
      gap: 12px;
      align-items: center;
      flex-wrap: wrap;
      margin: 0 0 10px 0;
      color: var(--muted);
      font-size: 0.9rem;
    }}
    .reply-toolbar button {{
      border: 1px solid #93c5fd;
      background: #eff6ff;
      color: #1d4ed8;
      border-radius: 8px;
      padding: 6px 12px;
      cursor: pointer;
      font-size: 0.86rem;
    }}
    .reply-toolbar button:disabled {{
      opacity: 0.5;
      cursor: not-allowed;
    }}
  </style>
</head>
<body>
  <h1>location_users - eventos ordenados</h1>
  <div class="meta">
    Generado (UTC): {html_cell(generated_at)}<br/>
    Hora mostrada en UTC offset: {html_cell(utc_offset)}<br/>
    Endpoint logs: {html_cell(logs_url)}<br/>
    Filtro user_id: {html_cell(user_label)}<br/>
    Campo de orden: {html_cell(sort_label)}<br/>
    Orden de traza por hora_evento: {html_cell(order_label)}<br/>
    Eventos por tipo: {html_cell(counts_line)}<br/>
    Registros: {len(rows)}
  </div>
  <div class="note">
    La ubicacion por IP es aproximada y puede variar varios kilometros.
    Si hay coordenadas en los eventos (browser_coords), se usa esa ubicacion.
    La traza WhatsApp incluye: respuestas/status por webhook y envios locales guardados por send_message.py.
    Las respuestas se guardan completas; ademas se calcula una intencion tolerante a faltas (ok/duda/otro).
  </div>
  <h1>Todas las whatsapp_reply</h1>
  <div class="meta">
    Alcance respuestas: {html_cell(replies_scope_label)} |
    Registros whatsapp_reply: <span id="replyCountLabel">{len(reply_rows)}</span> |
    Endpoint respuestas: {html_cell(replies_api_url)}
  </div>
  <div class="reply-toolbar">
    <button id="replyPrevBtn" type="button">Anterior</button>
    <button id="replyNextBtn" type="button">Siguiente</button>
    <span id="replyPageInfo">Pagina 1/1</span>
    <span id="replyRefreshInfo">Auto-actualizacion cada {refresh_seconds}s</span>
  </div>
  <div class="table-wrap">
    <table class="reply-table">
      <thead>
        <tr>
          <th>hora_evento</th>
          <th>user_id</th>
          <th>profile_name</th>
          <th>texto_respuesta</th>
          <th>texto_normalizado</th>
          <th>intencion_detectada</th>
          <th>score_intencion</th>
          <th>message_id</th>
          <th>ip_address</th>
          <th>details</th>
        </tr>
      </thead>
      <tbody id="replyTableBody">
        {"".join(reply_table_rows)}
      </tbody>
    </table>
  </div>
  <h1>Traza WhatsApp</h1>
  <div class="table-wrap" style="margin-bottom:16px;">
    <table class="wa-table">
      <thead>
        <tr>
          <th>hora_evento</th>
          <th>user_id</th>
          <th>event_name</th>
          <th>mensaje_o_estado_whatsapp</th>
          <th>details</th>
        </tr>
      </thead>
      <tbody>
        {"".join(whatsapp_rows)}
      </tbody>
    </table>
  </div>
  <div class="table-wrap">
    <table class="main-table">
      <thead>
        <tr>
          <th>hora_evento</th>
          <th>user_id</th>
          <th>ip_address</th>
          <th>event_name</th>
          <th>state</th>
          <th>respuesta_whatsapp</th>
          <th>latitud</th>
          <th>longitud</th>
          <th>referencia_ubicacion_google_maps</th>
          <th>fuente_ubicacion</th>
          <th>details</th>
        </tr>
      </thead>
      <tbody>
        {"".join(body_rows)}
      </tbody>
    </table>
  </div>
  <script>
    const replySeedRows = {seed_rows_json};
    const repliesApiUrl = {replies_api_url_json};
    const repliesUserScope = {replies_scope_json};
    const replyUserFilter = {user_filter_json};
    const repliesOrder = {order_json} === "asc" ? "asc" : "desc";
    const displayOffsetMinutes = {utc_offset_mins};
    const replyRefreshMs = {refresh_seconds} * 1000;
    const replyPageSize = {page_size};

    let replyRowsData = Array.isArray(replySeedRows) ? [...replySeedRows] : [];
    let replyPage = 1;
    let isReplyLoading = false;

    function escapeHtml(value) {{
      const text = value === null || value === undefined ? "" : String(value);
      return text
        .replaceAll("&", "&amp;")
        .replaceAll("<", "&lt;")
        .replaceAll(">", "&gt;")
        .replaceAll('"', "&quot;")
        .replaceAll("'", "&#39;");
    }}

    function formatIsoWithOffset(isoText) {{
      const raw = String(isoText || "").trim();
      if (!raw) {{
        return "N/D";
      }}
      const dt = new Date(raw);
      if (Number.isNaN(dt.getTime())) {{
        return raw;
      }}
      const shifted = new Date(dt.getTime() + (displayOffsetMinutes * 60000));
      const yyyy = shifted.getUTCFullYear();
      const mm = String(shifted.getUTCMonth() + 1).padStart(2, "0");
      const dd = String(shifted.getUTCDate()).padStart(2, "0");
      const hh = String(shifted.getUTCHours()).padStart(2, "0");
      const min = String(shifted.getUTCMinutes()).padStart(2, "0");
      return `${{yyyy}}-${{mm}}-${{dd}} ${{hh}}:${{min}}`;
    }}

    function safeJsonString(value) {{
      try {{
        return JSON.stringify(value ?? {{}});
      }} catch (_error) {{
        return "{{}}";
      }}
    }}

    function normalizeReply(item) {{
      const details = (item && typeof item.details === "object" && item.details) ? item.details : {{}};
      const messageType = String(details.message_type || "").trim();
      const replyText = String(details.text || details.message_text || "").trim();
      let text = replyText;
      if (!text) {{
        text = messageType ? `[${{messageType}}]` : "[sin texto]";
      }}
      return {{
        event_id: Number(item && item.id ? item.id : 0),
        created_at_utc: String(item && item.created_at ? item.created_at : "").trim(),
        created_at_local: formatIsoWithOffset(item && item.created_at ? item.created_at : ""),
        user_id: String(item && item.user_id ? item.user_id : "").trim(),
        profile_name: String(details.profile_name || "").trim(),
        text: text,
        text_normalized: String(details.text_normalized || "").trim(),
        intent: String(details.intent || "").trim(),
        intent_score: details.intent_score,
        message_id: String(details.message_id || "").trim(),
        ip_address: String(item && item.ip_address ? item.ip_address : "").trim(),
        details_json: safeJsonString(details),
      }};
    }}

    function compareRows(a, b) {{
      const aTime = Date.parse(String(a.created_at_utc || "")) || 0;
      const bTime = Date.parse(String(b.created_at_utc || "")) || 0;
      const aId = Number(a.event_id || 0);
      const bId = Number(b.event_id || 0);
      const cmp = (aTime - bTime) || (aId - bId);
      return repliesOrder === "asc" ? cmp : -cmp;
    }}

    function applyReplyFilter(items) {{
      if (repliesUserScope !== "filtered") {{
        return items;
      }}
      const filterId = String(replyUserFilter || "").trim();
      if (!filterId) {{
        return items;
      }}
      return items.filter((row) => String(row.user_id || "").trim() === filterId);
    }}

    function getTotalPages() {{
      const total = replyRowsData.length;
      if (!total) {{
        return 1;
      }}
      return Math.max(1, Math.ceil(total / replyPageSize));
    }}

    function getCurrentPageRows() {{
      const start = (replyPage - 1) * replyPageSize;
      const end = start + replyPageSize;
      return replyRowsData.slice(start, end);
    }}

    function renderReplyRows() {{
      const body = document.getElementById("replyTableBody");
      const pageInfo = document.getElementById("replyPageInfo");
      const refreshInfo = document.getElementById("replyRefreshInfo");
      const prevBtn = document.getElementById("replyPrevBtn");
      const nextBtn = document.getElementById("replyNextBtn");
      const countLabel = document.getElementById("replyCountLabel");
      if (!body || !pageInfo || !refreshInfo || !prevBtn || !nextBtn || !countLabel) {{
        return;
      }}

      const totalPages = getTotalPages();
      if (replyPage > totalPages) {{
        replyPage = totalPages;
      }}
      if (replyPage < 1) {{
        replyPage = 1;
      }}
      const pageRows = getCurrentPageRows();

      if (!replyRowsData.length) {{
        body.innerHTML = '<tr><td colspan="10">Sin eventos whatsapp_reply en la base.</td></tr>';
      }} else {{
        body.innerHTML = pageRows.map((row) => (
          "<tr>"
          + `<td>${{escapeHtml(row.created_at_local || "N/D")}}</td>`
          + `<td>${{escapeHtml(row.user_id || "N/D")}}</td>`
          + `<td>${{escapeHtml(row.profile_name || "N/D")}}</td>`
          + `<td>${{escapeHtml(row.text || "[sin texto]")}}</td>`
          + `<td>${{escapeHtml(row.text_normalized || "N/D")}}</td>`
          + `<td>${{escapeHtml(row.intent || "N/D")}}</td>`
          + `<td>${{escapeHtml(row.intent_score ?? "N/D")}}</td>`
          + `<td>${{escapeHtml(row.message_id || "N/D")}}</td>`
          + `<td>${{escapeHtml(row.ip_address || "N/D")}}</td>`
          + `<td>${{escapeHtml(row.details_json || "{{}}")}}</td>`
          + "</tr>"
        )).join("");
      }}

      pageInfo.textContent = `Pagina ${{replyPage}}/${{totalPages}}`;
      countLabel.textContent = String(replyRowsData.length);
      prevBtn.disabled = replyPage <= 1;
      nextBtn.disabled = replyPage >= totalPages;
      if (!isReplyLoading) {{
        refreshInfo.textContent = `Auto-actualizacion cada {refresh_seconds}s`;
      }}
    }}

    async function refreshReplies() {{
      if (isReplyLoading) {{
        return;
      }}
      const refreshInfo = document.getElementById("replyRefreshInfo");
      isReplyLoading = true;
      if (refreshInfo) {{
        refreshInfo.textContent = "Actualizando respuestas...";
      }}
      try {{
        const response = await fetch(repliesApiUrl, {{ cache: "no-store" }});
        if (!response.ok) {{
          throw new Error(`HTTP ${{response.status}}`);
        }}
        const payload = await response.json();
        const items = Array.isArray(payload && payload.items) ? payload.items : [];
        let normalized = items.map((item) => normalizeReply(item));
        normalized = applyReplyFilter(normalized);
        normalized.sort(compareRows);
        replyRowsData = normalized;
        renderReplyRows();
        if (refreshInfo) {{
          refreshInfo.textContent = `Ultima actualizacion: ${{new Date().toLocaleTimeString()}} | cada {refresh_seconds}s`;
        }}
      }} catch (error) {{
        if (refreshInfo) {{
          const errText = error && error.message ? error.message : String(error);
          refreshInfo.textContent = `Error al actualizar: ${{errText}}`;
        }}
      }} finally {{
        isReplyLoading = false;
      }}
    }}

    function bootstrapReplies() {{
      replyRowsData = applyReplyFilter(replyRowsData).sort(compareRows);
      renderReplyRows();

      const prevBtn = document.getElementById("replyPrevBtn");
      const nextBtn = document.getElementById("replyNextBtn");
      if (prevBtn) {{
        prevBtn.addEventListener("click", () => {{
          if (replyPage > 1) {{
            replyPage -= 1;
            renderReplyRows();
          }}
        }});
      }}
      if (nextBtn) {{
        nextBtn.addEventListener("click", () => {{
          const totalPages = getTotalPages();
          if (replyPage < totalPages) {{
            replyPage += 1;
            renderReplyRows();
          }}
        }});
      }}

      refreshReplies();
      window.setInterval(refreshReplies, replyRefreshMs);
    }}

    bootstrapReplies();
  </script>
</body>
</html>
"""


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Genera location_users.html con eventos ordenados de /logs")
    parser.add_argument("--logs-url", default="http://127.0.0.1:8000/logs", help="Endpoint de logs")
    parser.add_argument("--user-id", default="", help="Filtra por user_id")
    parser.add_argument(
        "--replies-user-scope",
        choices=["all", "filtered"],
        default="all",
        help="Alcance de tabla whatsapp_reply: all=todos, filtered=solo user-id",
    )
    parser.add_argument("--limit", type=int, default=0, help="0 = sin limit, >0 aplica limit")
    parser.add_argument("--sort-by", choices=["created_at", "id"], default="created_at", help="Campo usado para ordenar eventos")
    parser.add_argument("--order", choices=["asc", "desc"], default="desc", help="Orden por hora_evento para la tabla")
    parser.add_argument("--utc-offset", default="-03:00", help="Offset de hora para mostrar en HTML, ej: -03:00")
    parser.add_argument(
        "--reply-refresh-seconds",
        type=int,
        default=30,
        help="Intervalo de auto-actualizacion de whatsapp_reply en segundos",
    )
    parser.add_argument(
        "--reply-page-size",
        type=int,
        default=10,
        help="Tamano de pagina para la tabla de whatsapp_reply",
    )
    parser.add_argument(
        "--google-api-key",
        default=os.getenv("GOOGLE_MAPS_API_KEY", ""),
        help="Google API key para reverse geocoding (o GOOGLE_MAPS_API_KEY)",
    )
    parser.add_argument("--output", default="location_users.html", help="Archivo HTML de salida")
    parser.add_argument("--output-json", default="", help="Archivo opcional con datos JSON")
    return parser


def main() -> None:
    args = build_parser().parse_args()
    limit_value = args.limit if args.limit and args.limit > 0 else None
    target_tz = parse_utc_offset(args.utc_offset.strip())
    offset_mins = utc_offset_minutes(args.utc_offset.strip())
    refresh_seconds = max(5, int(args.reply_refresh_seconds or 30))
    page_size = max(1, int(args.reply_page_size or 10))
    logs_url = args.logs_url.strip()
    replies_api_url = build_replies_api_url(logs_url)

    logs = fetch_logs(
        logs_url=logs_url,
        user_id=args.user_id.strip(),
        limit=limit_value,
        order=args.order.strip(),
        sort_by=args.sort_by.strip(),
    )
    rows = build_ordered_rows(logs, args.google_api_key.strip(), target_tz, args.order.strip())

    replies_user_scope = args.replies_user_scope.strip()
    replies_user_id = args.user_id.strip() if replies_user_scope == "filtered" else ""
    reply_logs = fetch_logs(
        logs_url=logs_url,
        user_id=replies_user_id,
        limit=limit_value,
        order=args.order.strip(),
        sort_by=args.sort_by.strip(),
    )
    reply_rows = build_reply_rows(reply_logs, target_tz, args.order.strip())

    html_content = render_html(
        rows,
        reply_rows,
        generated_at=now_utc(),
        logs_url=logs_url,
        replies_api_url=replies_api_url,
        user_filter=args.user_id.strip(),
        replies_user_scope=replies_user_scope,
        utc_offset=args.utc_offset.strip(),
        utc_offset_mins=offset_mins,
        reply_refresh_seconds=refresh_seconds,
        reply_page_size=page_size,
        order=args.order.strip(),
        sort_by=args.sort_by.strip(),
    )
    with open(args.output, "w", encoding="utf-8") as file:
        file.write(html_content)
    print(f"HTML generado: {args.output}")
    print(f"Registros: {len(rows)}")

    if args.output_json:
        payload = {"generated_at": now_utc(), "rows": rows, "reply_rows": reply_rows}
        with open(args.output_json, "w", encoding="utf-8") as file:
            json.dump(payload, file, indent=2, ensure_ascii=False)
        print(f"JSON generado: {args.output_json}")


if __name__ == "__main__":
    main()
