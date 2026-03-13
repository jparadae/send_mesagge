from __future__ import annotations

import json
from dataclasses import dataclass
from datetime import date, datetime, timezone
from pathlib import Path
from typing import Any

from chat_backup_data import format_local, normalize_user_id, parse_iso


REAL_EVENT_NAMES = {
    "whatsapp_reply",
    "whatsapp_outbound_local",
    "whatsapp_outbound_cloud",
    "whatsapp_status",
}


@dataclass(frozen=True)
class RespaldoRealSummary:
    numero_respaldo: str
    contactos_respaldo: int
    mensajes_respaldo: int
    respuestas_inbound: int
    envios_outbound: int
    estados_status: int


def _first_non_empty(*values: Any) -> str:
    for value in values:
        text = str(value or "").strip()
        if text:
            return text
    return ""


def _extract_message_text(event_name: str, details: dict[str, Any]) -> str:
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
        message = _first_non_empty(details.get("message_text"), details.get("text"))
        if status and message:
            return f"status: {status} | {message}"
        if status:
            return f"status: {status}"
        return message or "[sin status]"
    return ""


def load_real_chat_events(
    *,
    db_path: Path,
    user_id_filter: str,
    target_tz: timezone,
) -> list[dict[str, Any]]:
    import sqlite3

    where_parts = ["event_name IN ('whatsapp_reply','whatsapp_outbound_local','whatsapp_outbound_cloud','whatsapp_status')"]
    params: list[Any] = []
    clean_filter = normalize_user_id(user_id_filter)
    if clean_filter:
        where_parts.append("user_id = ?")
        params.append(clean_filter)

    query = f"""
        SELECT id, created_at, user_id, event_name, details_json, ip_address
        FROM events
        WHERE {' AND '.join(where_parts)}
        ORDER BY created_at DESC, id DESC
    """

    with sqlite3.connect(db_path) as conn:
        conn.row_factory = sqlite3.Row
        rows = conn.execute(query, params).fetchall()

    items: list[dict[str, Any]] = []
    for row in rows:
        raw_details = row["details_json"] or "{}"
        try:
            details = json.loads(raw_details)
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

        items.append(
            {
                "id": int(row["id"] or 0),
                "created_at_utc": str(row["created_at"] or "").strip(),
                "created_at_local": format_local(str(row["created_at"] or "").strip(), target_tz),
                "user_id": str(row["user_id"] or "").strip(),
                "event_name": event_name,
                "direction": direction,
                "message_text": _extract_message_text(event_name, details),
                "profile_name": str(details.get("profile_name") or "").strip(),
                "message_id": _first_non_empty(details.get("message_id"), details.get("cloud_message_id")),
                "phone": str(details.get("phone") or "").strip(),
                "ip_address": str(row["ip_address"] or "").strip(),
                "status": str(details.get("status") or "").strip(),
                "details_json": json.dumps(details, ensure_ascii=False, separators=(",", ":")),
            }
        )

    # Fill profile_name with latest known per user_id.
    latest_name_by_user: dict[str, str] = {}
    for item in items:
        user_id = str(item.get("user_id") or "").strip()
        name = str(item.get("profile_name") or "").strip()
        if user_id and name and user_id not in latest_name_by_user:
            latest_name_by_user[user_id] = name

    for item in items:
        user_id = str(item.get("user_id") or "").strip()
        if not str(item.get("profile_name") or "").strip():
            item["profile_name"] = latest_name_by_user.get(user_id, "N/D")

    return items


def build_real_contacts(events: list[dict[str, Any]]) -> list[dict[str, Any]]:
    grouped: dict[str, dict[str, Any]] = {}
    for event in events:
        user_id = str(event.get("user_id") or "").strip()
        if not user_id:
            continue

        if user_id not in grouped:
            grouped[user_id] = {
                "user_id": user_id,
                "profile_name": str(event.get("profile_name") or "").strip() or "N/D",
                "messages_count": 0,
                "last_event_utc": str(event.get("created_at_utc") or ""),
                "last_message_preview": str(event.get("message_text") or "")[:180],
            }

        bucket = grouped[user_id]
        bucket["messages_count"] += 1

        name = str(event.get("profile_name") or "").strip()
        if name and name != "N/D":
            bucket["profile_name"] = name

        current_last = parse_iso(str(bucket.get("last_event_utc") or ""))
        new_time = parse_iso(str(event.get("created_at_utc") or ""))
        if new_time >= current_last:
            bucket["last_event_utc"] = str(event.get("created_at_utc") or "")
            bucket["last_message_preview"] = str(event.get("message_text") or "")[:180]

    rows = list(grouped.values())
    rows.sort(key=lambda row: int(row.get("messages_count") or 0), reverse=True)
    return rows


def build_respaldo_real_summary(
    *,
    events: list[dict[str, Any]],
    user_id_filter: str,
) -> RespaldoRealSummary:
    unique_contacts = {
        str(row.get("user_id") or "").strip()
        for row in events
        if str(row.get("user_id") or "").strip()
    }
    clean_filter = normalize_user_id(user_id_filter)
    if clean_filter:
        numero_respaldo = clean_filter
    elif len(unique_contacts) == 1:
        numero_respaldo = next(iter(unique_contacts))
    elif len(unique_contacts) > 1:
        numero_respaldo = "multiple"
    else:
        numero_respaldo = "N/D"

    inbound = 0
    outbound = 0
    status = 0
    for row in events:
        direction = str(row.get("direction") or "")
        if direction == "inbound":
            inbound += 1
        elif direction == "outbound":
            outbound += 1
        else:
            status += 1

    return RespaldoRealSummary(
        numero_respaldo=numero_respaldo,
        contactos_respaldo=len(unique_contacts),
        mensajes_respaldo=len(events),
        respuestas_inbound=inbound,
        envios_outbound=outbound,
        estados_status=status,
    )


def filter_events_by_local_day(
    *,
    events: list[dict[str, Any]],
    target_tz: timezone,
    local_day: date,
) -> list[dict[str, Any]]:
    output: list[dict[str, Any]] = []
    for row in events:
        event_utc = parse_iso(str(row.get("created_at_utc") or ""))
        if event_utc == datetime.min.replace(tzinfo=timezone.utc):
            continue
        if event_utc.astimezone(target_tz).date() == local_day:
            output.append(row)
    return output
