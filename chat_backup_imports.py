from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone
import json
import re
from pathlib import Path
import zipfile


LINE_PATTERNS = [
    re.compile(
        r"^\[(?P<date>\d{1,2}[/-]\d{1,2}[/-]\d{2,4}),\s*(?P<time>[0-9:\sAPMapm\.\u00a0]+)\]\s*(?P<author>[^:]+):\s*(?P<text>.*)$"
    ),
    re.compile(
        r"^(?P<date>\d{1,2}[/-]\d{1,2}[/-]\d{2,4}),\s*(?P<time>[0-9:\sAPMapm\.\u00a0]+)\s*-\s*(?P<author>[^:]+):\s*(?P<text>.*)$"
    ),
]


@dataclass
class ParsedMessage:
    dt_local: datetime
    author: str
    text: str


def _read_text_with_fallback(path: Path) -> str:
    encodings = ["utf-8-sig", "utf-16", "latin-1"]
    for encoding in encodings:
        try:
            return path.read_text(encoding=encoding)
        except UnicodeError:
            continue
    return path.read_text(encoding="utf-8", errors="ignore")


def _decode_bytes_with_fallback(payload: bytes) -> str:
    encodings = ["utf-8-sig", "utf-16", "latin-1"]
    for encoding in encodings:
        try:
            return payload.decode(encoding)
        except UnicodeError:
            continue
    return payload.decode("utf-8", errors="ignore")


def _normalize_ampm(time_text: str) -> str:
    text = str(time_text or "").strip().replace("\u00a0", " ")
    text = text.replace(".", "").replace(" ", "")
    return text.lower()


def _parse_local_datetime(date_text: str, time_text: str, day_first: bool) -> datetime | None:
    date_raw = str(date_text or "").strip().replace("-", "/")
    time_raw = str(time_text or "").strip()
    date_parts = date_raw.split("/")
    if len(date_parts) != 3:
        return None

    try:
        p1 = int(date_parts[0])
        p2 = int(date_parts[1])
        year = int(date_parts[2])
        if year < 100:
            year += 2000
    except ValueError:
        return None

    if day_first:
        day = p1
        month = p2
    else:
        month = p1
        day = p2

    ampm = _normalize_ampm(time_raw)
    has_ampm = ampm.endswith("am") or ampm.endswith("pm")

    try:
        if has_ampm:
            if ampm.count(":") == 1:
                clock = datetime.strptime(ampm, "%I:%M%p").time()
            else:
                clock = datetime.strptime(ampm, "%I:%M:%S%p").time()
        else:
            plain = time_raw.strip()
            if plain.count(":") == 1:
                clock = datetime.strptime(plain, "%H:%M").time()
            else:
                clock = datetime.strptime(plain, "%H:%M:%S").time()
        return datetime(year, month, day, clock.hour, clock.minute, clock.second)
    except ValueError:
        return None


def _extract_chat_id(file_path: Path) -> str:
    stem = file_path.stem.strip()
    digits = re.sub(r"\D+", "", stem)
    if len(digits) >= 8:
        return digits
    slug = re.sub(r"[^0-9A-Za-z._-]+", "_", stem).strip("_")
    return slug or "chat_import"


def _extract_chat_id_from_name(name: str) -> str:
    stem = Path(str(name or "")).stem.strip()
    digits = re.sub(r"\D+", "", stem)
    if len(digits) >= 8:
        return digits
    slug = re.sub(r"[^0-9A-Za-z._-]+", "_", stem).strip("_")
    return slug or "chat_import"


def _parse_export_text(content: str, day_first: bool) -> list[ParsedMessage]:
    messages: list[ParsedMessage] = []
    current: ParsedMessage | None = None

    for raw_line in content.splitlines():
        line = raw_line.rstrip("\n\r")
        matched = None
        for pattern in LINE_PATTERNS:
            found = pattern.match(line)
            if found:
                matched = found
                break

        if matched is not None:
            dt_local = _parse_local_datetime(matched.group("date"), matched.group("time"), day_first=day_first)
            if dt_local is None:
                continue
            if current is not None:
                messages.append(current)
            current = ParsedMessage(
                dt_local=dt_local,
                author=str(matched.group("author") or "").strip(),
                text=str(matched.group("text") or "").strip(),
            )
            continue

        if current is not None:
            extra = line.strip()
            if extra:
                if current.text:
                    current.text += "\n" + extra
                else:
                    current.text = extra

    if current is not None:
        messages.append(current)
    return messages


def load_imported_chat_rows(
    *,
    imports_dir: Path,
    target_tz: timezone,
    forced_user_id: str,
    day_first: bool,
) -> list[dict]:
    root = Path(imports_dir)
    if not root.exists() or not root.is_dir():
        return []

    output: list[dict] = []
    synthetic_id = 1

    for txt_file in sorted(root.rglob("*.txt")):
        content = _read_text_with_fallback(txt_file)
        parsed_messages = _parse_export_text(content, day_first=day_first)
        chat_id = forced_user_id.strip() or _extract_chat_id(txt_file)
        source_name = txt_file.name
        source_path = str(txt_file)

        for message in parsed_messages:
            dt_local = message.dt_local.replace(tzinfo=target_tz)
            dt_utc = dt_local.astimezone(timezone.utc)
            output.append(
                {
                    "id": -synthetic_id,
                    "created_at_utc": dt_utc.isoformat(),
                    "created_at_local": dt_local.strftime("%Y-%m-%d %H:%M"),
                    "user_id": chat_id,
                    "author": message.author.strip() or "N/D",
                    "message_text": message.text or "[sin texto]",
                    "source_file": source_name,
                    "source_path": source_path,
                }
            )
            synthetic_id += 1

    for zip_file in sorted(root.rglob("*.zip")):
        lower_name = zip_file.name.lower()
        if "whatsapp" not in lower_name and "chat" not in lower_name:
            continue
        try:
            with zipfile.ZipFile(zip_file, "r") as zf:
                members = [member for member in zf.infolist() if not member.is_dir() and member.filename.lower().endswith(".txt")]
                for member in members:
                    raw = zf.read(member)
                    content = _decode_bytes_with_fallback(raw)
                    parsed_messages = _parse_export_text(content, day_first=day_first)
                    if not parsed_messages:
                        continue
                    chat_id = forced_user_id.strip() or _extract_chat_id_from_name(member.filename)
                    source_name = f"{zip_file.name}!{Path(member.filename).name}"
                    source_path = f"{zip_file}!{member.filename}"

                    for message in parsed_messages:
                        dt_local = message.dt_local.replace(tzinfo=target_tz)
                        dt_utc = dt_local.astimezone(timezone.utc)
                        output.append(
                            {
                                "id": -synthetic_id,
                                "created_at_utc": dt_utc.isoformat(),
                                "created_at_local": dt_local.strftime("%Y-%m-%d %H:%M"),
                                "user_id": chat_id,
                                "author": message.author.strip() or "N/D",
                                "message_text": message.text or "[sin texto]",
                                "source_file": source_name,
                                "source_path": source_path,
                            }
                        )
                        synthetic_id += 1
        except (OSError, zipfile.BadZipFile):
            continue

    output.sort(key=lambda row: (row.get("created_at_utc") or "", row.get("id") or 0), reverse=True)
    return output


def load_imported_chat_events(
    *,
    imports_dir: Path,
    target_tz: timezone,
    owner_names: set[str],
    forced_user_id: str,
    day_first: bool,
) -> list[dict]:
    raw_rows = load_imported_chat_rows(
        imports_dir=imports_dir,
        target_tz=target_tz,
        forced_user_id=forced_user_id,
        day_first=day_first,
    )
    normalized_owner_names = {name.strip().lower() for name in owner_names if name.strip()}
    output: list[dict] = []
    for row in raw_rows:
        author = str(row.get("author") or "").strip()
        source_name = str(row.get("source_file") or "").strip()
        source_path = str(row.get("source_path") or "").strip()
        synthetic_id = int(abs(int(row.get("id") or 0)) or 1)
        direction = "outbound" if author.lower() in normalized_owner_names else "inbound"
        event_name = "whatsapp_imported_outbound" if direction == "outbound" else "whatsapp_imported_inbound"

        output.append(
            {
                "id": int(row.get("id") or 0),
                "created_at_utc": str(row.get("created_at_utc") or "").strip(),
                "created_at_local": str(row.get("created_at_local") or "").strip(),
                "user_id": str(row.get("user_id") or "").strip(),
                "event_name": event_name,
                "direction": direction,
                "message_text": str(row.get("message_text") or "[sin texto]"),
                "status": "",
                "profile_name": author or "N/D",
                "message_id": f"import:{source_name}:{synthetic_id}",
                "phone": "",
                "tracking_url": "",
                "ip_address": "imported",
                "details_json": json.dumps(
                    {
                        "source": "whatsapp_export_txt",
                        "source_file": source_name,
                        "source_path": source_path,
                        "author": author,
                        "imported": True,
                    },
                    ensure_ascii=False,
                    separators=(",", ":"),
                ),
            }
        )

    output.sort(key=lambda row: (row.get("created_at_utc") or "", row.get("id") or 0), reverse=True)
    return output
