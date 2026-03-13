import argparse
from datetime import datetime, timezone
from pathlib import Path

from chat_backup_data import (
    build_backup_summary,
    build_contacts_summary,
    load_chat_events,
    parse_utc_offset,
    parse_iso,
)
from chat_backup_imports import load_imported_chat_events
from chat_backup_renderer import render_chat_backup_dashboard


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Genera HTML dashboard de respaldo de chats capturados por webhook"
    )
    parser.add_argument("--db-path", default="tracking_events.db", help="Ruta SQLite")
    parser.add_argument("--user-id", default="", help="Filtro por user_id/telefono (sin +)")
    parser.add_argument("--utc-offset", default="-03:00", help="Offset de hora para mostrar en HTML")
    parser.add_argument("--page-size", type=int, default=30, help="Tamano de pagina de la tabla de mensajes")
    parser.add_argument(
        "--imports-dir",
        default="",
        help="Carpeta opcional con exports .txt de WhatsApp (uno o varios chats)",
    )
    parser.add_argument(
        "--imports-owner-names",
        default="",
        help="Nombres del propietario para detectar mensajes salientes en imports (separados por coma)",
    )
    parser.add_argument(
        "--imports-user-id",
        default="",
        help="Forzar user_id para todos los mensajes importados (ej: 56935281354)",
    )
    parser.add_argument(
        "--imports-day-first",
        choices=["yes", "no"],
        default="yes",
        help="Interpreta fechas en imports como DD/MM/AA (yes) o MM/DD/AA (no)",
    )
    parser.add_argument("--output", default="chat_backup_dashboard.html", help="Archivo HTML de salida")
    return parser


def main() -> None:
    args = build_parser().parse_args()
    target_tz = parse_utc_offset(args.utc_offset.strip())
    db_path = Path(args.db_path).resolve()
    user_filter = args.user_id.strip()

    events = load_chat_events(db_path, user_filter, target_tz)
    imports_dir = args.imports_dir.strip()
    if imports_dir:
        owner_names = {part.strip() for part in args.imports_owner_names.split(",") if part.strip()}
        imported_events = load_imported_chat_events(
            imports_dir=Path(imports_dir),
            target_tz=target_tz,
            owner_names=owner_names,
            forced_user_id=args.imports_user_id.strip(),
            day_first=args.imports_day_first.strip().lower() != "no",
        )
        if user_filter:
            imported_events = [row for row in imported_events if str(row.get("user_id") or "").strip() == user_filter]
        events.extend(imported_events)
        events.sort(
            key=lambda row: (
                parse_iso(str(row.get("created_at_utc") or "")),
                int(row.get("id") or 0),
            ),
            reverse=True,
        )

    contacts = build_contacts_summary(events)
    summary = build_backup_summary(events, user_filter)

    html = render_chat_backup_dashboard(
        summary=summary,
        contacts=contacts,
        events=events,
        generated_at_utc=datetime.now(timezone.utc).isoformat(),
        utc_offset=args.utc_offset.strip(),
        user_filter=user_filter,
        page_size=max(1, int(args.page_size or 30)),
    )

    output = Path(args.output)
    output.write_text(html, encoding="utf-8")
    print(f"HTML generado: {output}")
    print(f"Mensajes: {len(events)}")
    print(f"Contactos: {len(contacts)}")


if __name__ == "__main__":
    main()
