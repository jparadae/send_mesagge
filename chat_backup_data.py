import json
import re
import sqlite3
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any


MESSAGE_EVENT_NAMES = {
    "whatsapp_reply",
    "whatsapp_outbound_local",
    "whatsapp_outbound_cloud",
    "whatsapp_imported_inbound",
    "whatsapp_imported_outbound",
}


@dataclass(frozen=True)
class ChatBackupSummary:
    backup_number: str
    contacts_count: int
    messages_count: int


def normalize_user_id(user_id_text: str) -> str:
    text = str(user_id_text or "").strip()
    if not text:
        return ""
    digits_only = re.sub(r"\D+", "", text)
    return digits_only or text


def parse_utc_offset(offset_text: str) -> timezone:
    text = (offset_text or "").strip()
    if not re.fullmatch(r"[+-][0-9]{2}:[0-9]{2}", text):
        raise ValueError("utc_offset invalido. Usa formato +/-HH:MM, por ejemplo -03:00")
    sign = -1 if text[0] == "-" else 1
    hours = int(text[1:3])
    minutes = int(text[4:6])
    delta = timedelta(hours=hours, minutes=minutes) * sign
    return timezone(delta)


def parse_iso(iso_text: str) -> datetime:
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


def format_local(iso_text: str, target_tz: timezone) -> str:
    dt = parse_iso(iso_text)
    if dt == datetime.min.replace(tzinfo=timezone.utc):
        return "N/D"
    return dt.astimezone(target_tz).strftime("%Y-%m-%d %H:%M")


def _first_non_empty(*values: Any) -> str:
    for value in values:
        text = str(value or "").strip()
        if text:
            return text
    return ""


def _message_text(event_name: str, details: dict[str, Any]) -> str:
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
        return _first_non_empty(details.get("message_text"), details.get("text"), details.get("body")) or "[sin texto]"
    if event_name == "whatsapp_status":
        status = str(details.get("status") or "").strip()
        return f"status: {status}" if status else "[sin status]"
    return ""


def load_chat_events(db_path: Path, user_id_filter: str, target_tz: timezone) -> list[dict[str, Any]]:
    clean_filter = normalize_user_id(user_id_filter)
    base_query = """
        SELECT id, created_at, user_id, event_name, details_json, ip_address
        FROM events
        WHERE event_name IN ('whatsapp_reply', 'whatsapp_outbound_local', 'whatsapp_outbound_cloud')
    """
    params: list[Any] = []
    if clean_filter:
        base_query += " AND user_id = ?"
        params.append(clean_filter)
    base_query += " ORDER BY created_at DESC, id DESC"

    with sqlite3.connect(db_path) as conn:
        conn.row_factory = sqlite3.Row
        rows = conn.execute(base_query, params).fetchall()

    items: list[dict[str, Any]] = []
    for row in rows:
        details_raw = row["details_json"] or "{}"
        try:
            details = json.loads(details_raw)
        except json.JSONDecodeError:
            details = {}
        if not isinstance(details, dict):
            details = {}

        event_name = str(row["event_name"] or "").strip()
        items.append(
            {
                "id": int(row["id"] or 0),
                "created_at_utc": str(row["created_at"] or "").strip(),
                "created_at_local": format_local(str(row["created_at"] or "").strip(), target_tz),
                "user_id": str(row["user_id"] or "").strip(),
                "event_name": event_name,
                "direction": (
                    "inbound"
                    if event_name == "whatsapp_reply"
                    else "outbound"
                    if event_name in {"whatsapp_outbound_local", "whatsapp_outbound_cloud"}
                    else "status"
                ),
                "message_text": _message_text(event_name, details),
                "status": str(details.get("status") or "").strip(),
                "profile_name": str(details.get("profile_name") or "").strip(),
                "message_id": _first_non_empty(details.get("message_id"), details.get("cloud_message_id")),
                "phone": str(details.get("phone") or "").strip(),
                "tracking_url": str(details.get("tracking_url") or "").strip(),
                "ip_address": str(row["ip_address"] or "").strip(),
                "details_json": json.dumps(details, ensure_ascii=False, separators=(",", ":")),
            }
        )

    # Completa profile_name con el ultimo nombre conocido por user_id.
    latest_name_by_user: dict[str, str] = {}
    for item in items:
        user_id = str(item.get("user_id") or "").strip()
        profile_name = str(item.get("profile_name") or "").strip()
        if user_id and profile_name and user_id not in latest_name_by_user:
            latest_name_by_user[user_id] = profile_name

    for item in items:
        user_id = str(item.get("user_id") or "").strip()
        profile_name = str(item.get("profile_name") or "").strip()
        if not profile_name and user_id:
            item["profile_name"] = latest_name_by_user.get(user_id, "N/D")
        elif not profile_name:
            item["profile_name"] = "N/D"

    return items


def build_contacts_summary(events: list[dict[str, Any]]) -> list[dict[str, Any]]:
    grouped: dict[str, dict[str, Any]] = {}
    for event in events:
        user_id = str(event.get("user_id") or "").strip()
        if not user_id or user_id == "webhook":
            continue
        if user_id not in grouped:
            grouped[user_id] = {
                "user_id": user_id,
                "profile_name": "",
                "last_seen_utc": event.get("created_at_utc"),
                "messages_count": 0,
            }
        bucket = grouped[user_id]
        bucket["messages_count"] += 1
        profile_name = str(event.get("profile_name") or "").strip()
        if profile_name:
            bucket["profile_name"] = profile_name
        current_last = parse_iso(str(bucket.get("last_seen_utc") or ""))
        new_time = parse_iso(str(event.get("created_at_utc") or ""))
        if new_time > current_last:
            bucket["last_seen_utc"] = event.get("created_at_utc")

    contacts = list(grouped.values())
    contacts.sort(key=lambda row: row["messages_count"], reverse=True)
    return contacts


def build_backup_summary(events: list[dict[str, Any]], user_id_filter: str) -> ChatBackupSummary:
    contacts = {
        str(event.get("user_id") or "").strip()
        for event in events
        if str(event.get("user_id") or "").strip() and str(event.get("user_id") or "").strip() != "webhook"
    }
    clean_filter = normalize_user_id(user_id_filter)
    if clean_filter:
        backup_number = clean_filter
    elif len(contacts) == 1:
        backup_number = next(iter(contacts))
    elif len(contacts) > 1:
        backup_number = "multiple"
    else:
        backup_number = "N/D"

    return ChatBackupSummary(
        backup_number=backup_number,
        contacts_count=len(contacts),
        messages_count=sum(
            1 for event in events if str(event.get("event_name") or "").strip() in MESSAGE_EVENT_NAMES
        ),
    )
