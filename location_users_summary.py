from dataclasses import dataclass
from typing import Any


MESSAGE_EVENT_NAMES = {
    "whatsapp_reply",
    "whatsapp_outbound_local",
    "whatsapp_outbound_cloud",
}

CONTACT_EVENT_NAMES = MESSAGE_EVENT_NAMES | {"whatsapp_status"}


@dataclass(frozen=True)
class BackupSummary:
    backup_number: str
    contacts_count: int
    messages_count: int


def build_backup_summary(rows: list[dict[str, Any]], user_filter: str) -> BackupSummary:
    clean_filter = str(user_filter or "").strip()
    contact_user_ids: set[str] = set()
    messages_count = 0

    for row in rows:
        event_name = str(row.get("event_name") or "").strip()
        row_user_id = str(row.get("user_id") or "").strip()
        if event_name in CONTACT_EVENT_NAMES and row_user_id and row_user_id != "webhook":
            contact_user_ids.add(row_user_id)
        if event_name in MESSAGE_EVENT_NAMES:
            messages_count += 1

    if clean_filter:
        backup_number = clean_filter
    elif len(contact_user_ids) == 1:
        backup_number = next(iter(contact_user_ids))
    elif len(contact_user_ids) > 1:
        backup_number = "multiple"
    else:
        backup_number = "N/D"

    return BackupSummary(
        backup_number=backup_number,
        contacts_count=len(contact_user_ids),
        messages_count=messages_count,
    )
