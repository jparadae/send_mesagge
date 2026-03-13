import argparse
import csv
import hashlib
import json
import re
import sqlite3
from collections import defaultdict
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any


CHAT_EVENT_NAMES = {
    "whatsapp_reply",
    "whatsapp_outbound_local",
    "whatsapp_outbound_cloud",
    "whatsapp_status",
}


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


def load_events(db_path: Path, user_id_filter: str) -> list[dict[str, Any]]:
    where_clause = ""
    params: list[Any] = []
    if user_id_filter:
        where_clause = "WHERE user_id = ?"
        params.append(user_id_filter)

    query = f"""
        SELECT id, created_at, user_id, token, event_name, details_json, ip_address, user_agent
        FROM events
        {where_clause}
        ORDER BY created_at ASC, id ASC
    """

    with sqlite3.connect(db_path) as conn:
        conn.row_factory = sqlite3.Row
        rows = conn.execute(query, params).fetchall()

    items: list[dict[str, Any]] = []
    for row in rows:
        details_raw = row["details_json"] or "{}"
        try:
            details = json.loads(details_raw)
        except json.JSONDecodeError:
            details = {}
        if not isinstance(details, dict):
            details = {}
        items.append(
            {
                "id": int(row["id"] or 0),
                "created_at": str(row["created_at"] or ""),
                "user_id": str(row["user_id"] or "").strip(),
                "token": str(row["token"] or "").strip(),
                "event_name": str(row["event_name"] or "").strip(),
                "details": details,
                "ip_address": str(row["ip_address"] or "").strip(),
                "user_agent": str(row["user_agent"] or "").strip(),
            }
        )
    return items


def first_non_empty(*values: Any) -> str:
    for value in values:
        text = str(value or "").strip()
        if text:
            return text
    return ""


def to_chat_row(event: dict[str, Any], target_tz: timezone) -> dict[str, Any] | None:
    event_name = str(event.get("event_name") or "").strip()
    if event_name not in CHAT_EVENT_NAMES:
        return None

    details = event.get("details")
    if not isinstance(details, dict):
        details = {}

    message_text = ""
    message_type = ""
    profile_name = ""
    status = ""
    message_id = ""
    phone = ""
    tracking_url = ""
    direction = ""

    if event_name == "whatsapp_reply":
        direction = "inbound"
        message_type = str(details.get("message_type") or "").strip()
        message_text = first_non_empty(
            details.get("text"),
            details.get("message_text"),
            details.get("body"),
            details.get("message"),
        )
        if not message_text and message_type:
            message_text = f"[{message_type}]"
        if not message_text:
            message_text = "[sin texto]"
        profile_name = str(details.get("profile_name") or "").strip()
        message_id = str(details.get("message_id") or "").strip()
    elif event_name in {"whatsapp_outbound_local", "whatsapp_outbound_cloud"}:
        direction = "outbound"
        message_text = first_non_empty(details.get("message_text"), details.get("text"), details.get("body"))
        message_type = "text"
        message_id = first_non_empty(details.get("cloud_message_id"), details.get("message_id"))
        phone = str(details.get("phone") or "").strip()
        tracking_url = str(details.get("tracking_url") or "").strip()
    elif event_name == "whatsapp_status":
        direction = "status"
        status = str(details.get("status") or "").strip()
        message_id = str(details.get("message_id") or "").strip()
        message_text = f"status: {status}" if status else "[sin status]"

    created_at_utc = str(event.get("created_at") or "").strip()
    return {
        "event_id": int(event.get("id") or 0),
        "created_at_utc": created_at_utc,
        "created_at_local": format_local(created_at_utc, target_tz),
        "user_id": str(event.get("user_id") or "").strip(),
        "direction": direction,
        "event_name": event_name,
        "message_text": message_text,
        "status": status,
        "message_type": message_type,
        "message_id": message_id,
        "profile_name": profile_name,
        "phone": phone,
        "tracking_url": tracking_url,
        "ip_address": str(event.get("ip_address") or "").strip(),
        "token": str(event.get("token") or "").strip(),
        "details_json": json.dumps(details, ensure_ascii=False, separators=(",", ":")),
    }


def build_contacts(chat_rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    grouped: dict[str, dict[str, Any]] = {}
    for row in chat_rows:
        user_id = str(row.get("user_id") or "").strip()
        if not user_id:
            continue
        if user_id not in grouped:
            grouped[user_id] = {
                "user_id": user_id,
                "latest_profile_name": "",
                "first_event_utc": row.get("created_at_utc"),
                "last_event_utc": row.get("created_at_utc"),
                "inbound_count": 0,
                "outbound_count": 0,
                "status_count": 0,
                "last_message_preview": "",
            }

        bucket = grouped[user_id]
        row_dt = parse_iso(str(row.get("created_at_utc") or ""))
        first_dt = parse_iso(str(bucket.get("first_event_utc") or ""))
        last_dt = parse_iso(str(bucket.get("last_event_utc") or ""))

        if row_dt < first_dt:
            bucket["first_event_utc"] = row.get("created_at_utc")
        if row_dt >= last_dt:
            bucket["last_event_utc"] = row.get("created_at_utc")
            bucket["last_message_preview"] = str(row.get("message_text") or "")[:200]

        profile_name = str(row.get("profile_name") or "").strip()
        if profile_name:
            bucket["latest_profile_name"] = profile_name

        direction = str(row.get("direction") or "").strip()
        if direction == "inbound":
            bucket["inbound_count"] += 1
        elif direction == "outbound":
            bucket["outbound_count"] += 1
        elif direction == "status":
            bucket["status_count"] += 1

    output: list[dict[str, Any]] = []
    for contact in grouped.values():
        output.append(
            {
                "user_id": contact["user_id"],
                "latest_profile_name": contact["latest_profile_name"] or "N/D",
                "first_event_utc": contact["first_event_utc"],
                "last_event_utc": contact["last_event_utc"],
                "inbound_count": contact["inbound_count"],
                "outbound_count": contact["outbound_count"],
                "status_count": contact["status_count"],
                "total_chat_events": contact["inbound_count"] + contact["outbound_count"] + contact["status_count"],
                "last_message_preview": contact["last_message_preview"],
            }
        )
    output.sort(key=lambda row: row["total_chat_events"], reverse=True)
    return output


def build_devices(events: list[dict[str, Any]]) -> list[dict[str, Any]]:
    grouped: dict[tuple[str, str, str], dict[str, Any]] = {}
    for event in events:
        event_name = str(event.get("event_name") or "").strip()
        user_agent = str(event.get("user_agent") or "").strip()
        if not user_agent:
            continue
        if event_name.startswith("whatsapp_"):
            continue

        user_id = str(event.get("user_id") or "").strip()
        ip_address = str(event.get("ip_address") or "").strip()
        key = (user_id, ip_address, user_agent)
        if key not in grouped:
            grouped[key] = {
                "user_id": user_id,
                "ip_address": ip_address,
                "user_agent": user_agent,
                "first_seen_utc": event.get("created_at"),
                "last_seen_utc": event.get("created_at"),
                "event_count": 0,
                "last_event_name": "",
            }
        bucket = grouped[key]
        bucket["event_count"] += 1

        event_dt = parse_iso(str(event.get("created_at") or ""))
        first_dt = parse_iso(str(bucket.get("first_seen_utc") or ""))
        last_dt = parse_iso(str(bucket.get("last_seen_utc") or ""))
        if event_dt < first_dt:
            bucket["first_seen_utc"] = event.get("created_at")
        if event_dt >= last_dt:
            bucket["last_seen_utc"] = event.get("created_at")
            bucket["last_event_name"] = event_name

    output: list[dict[str, Any]] = []
    for row in grouped.values():
        raw = f"{row['user_id']}|{row['ip_address']}|{row['user_agent']}"
        fingerprint = hashlib.sha1(raw.encode("utf-8")).hexdigest()[:12]
        output.append(
            {
                "user_id": row["user_id"],
                "ip_address": row["ip_address"],
                "device_fingerprint": fingerprint,
                "first_seen_utc": row["first_seen_utc"],
                "last_seen_utc": row["last_seen_utc"],
                "event_count": row["event_count"],
                "last_event_name": row["last_event_name"],
                "user_agent": row["user_agent"],
            }
        )
    output.sort(key=lambda row: row["event_count"], reverse=True)
    return output


def write_csv(path: Path, rows: list[dict[str, Any]], fieldnames: list[str]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8-sig", newline="") as file:
        writer = csv.DictWriter(file, fieldnames=fieldnames)
        writer.writeheader()
        for row in rows:
            writer.writerow({name: row.get(name, "") for name in fieldnames})


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Exporta respaldo de chats/contactos/equipos desde tracking_events.db"
    )
    parser.add_argument("--db-path", default="tracking_events.db", help="Ruta de base SQLite")
    parser.add_argument("--user-id", default="", help="Filtra por user_id/telefono (sin +)")
    parser.add_argument("--output-dir", default="chat_backup", help="Carpeta de salida")
    parser.add_argument("--utc-offset", default="-03:00", help="Offset para columna local, ej: -03:00")
    return parser


def main() -> None:
    args = build_parser().parse_args()
    target_tz = parse_utc_offset(args.utc_offset.strip())
    db_path = Path(args.db_path).resolve()
    output_dir = Path(args.output_dir).resolve()
    user_id_filter = args.user_id.strip()

    events = load_events(db_path, user_id_filter)
    chat_rows = []
    for event in events:
        row = to_chat_row(event, target_tz)
        if row is not None:
            chat_rows.append(row)

    contacts = build_contacts(chat_rows)
    devices = build_devices(events)

    chat_csv = output_dir / "chat_messages.csv"
    contacts_csv = output_dir / "contacts.csv"
    devices_csv = output_dir / "devices.csv"
    summary_json = output_dir / "summary.json"
    conversations_dir = output_dir / "conversations"

    write_csv(
        chat_csv,
        chat_rows,
        [
            "event_id",
            "created_at_utc",
            "created_at_local",
            "user_id",
            "direction",
            "event_name",
            "message_text",
            "status",
            "message_type",
            "message_id",
            "profile_name",
            "phone",
            "tracking_url",
            "ip_address",
            "token",
            "details_json",
        ],
    )
    write_csv(
        contacts_csv,
        contacts,
        [
            "user_id",
            "latest_profile_name",
            "first_event_utc",
            "last_event_utc",
            "inbound_count",
            "outbound_count",
            "status_count",
            "total_chat_events",
            "last_message_preview",
        ],
    )
    write_csv(
        devices_csv,
        devices,
        [
            "user_id",
            "ip_address",
            "device_fingerprint",
            "first_seen_utc",
            "last_seen_utc",
            "event_count",
            "last_event_name",
            "user_agent",
        ],
    )

    grouped_conversations: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for row in chat_rows:
        grouped_conversations[str(row.get("user_id") or "sin_user")].append(row)

    conversations_dir.mkdir(parents=True, exist_ok=True)
    for user_id, rows in grouped_conversations.items():
        safe_name = re.sub(r"[^0-9A-Za-z._-]+", "_", user_id) or "sin_user"
        out_file = conversations_dir / f"{safe_name}.json"
        with out_file.open("w", encoding="utf-8") as file:
            json.dump(rows, file, ensure_ascii=False, indent=2)

    summary = {
        "generated_at_utc": datetime.now(timezone.utc).isoformat(),
        "db_path": str(db_path),
        "filter_user_id": user_id_filter or "all",
        "events_loaded": len(events),
        "chat_messages": len(chat_rows),
        "contacts": len(contacts),
        "device_fingerprints": len(devices),
        "files": {
            "chat_messages_csv": str(chat_csv),
            "contacts_csv": str(contacts_csv),
            "devices_csv": str(devices_csv),
            "conversations_dir": str(conversations_dir),
        },
    }
    with summary_json.open("w", encoding="utf-8") as file:
        json.dump(summary, file, ensure_ascii=False, indent=2)

    print(f"Respaldo generado en: {output_dir}")
    print(f"- chat_messages.csv: {len(chat_rows)} filas")
    print(f"- contacts.csv: {len(contacts)} filas")
    print(f"- devices.csv: {len(devices)} filas")
    print(f"- conversaciones JSON: {len(grouped_conversations)} archivos")


if __name__ == "__main__":
    main()
