from __future__ import annotations

import argparse
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import urlencode

from chat_backup_data import normalize_user_id, parse_utc_offset
from respaldo_real_data import (
    build_real_contacts,
    build_respaldo_real_summary,
    filter_events_by_local_day,
    load_real_chat_events,
)
from respaldo_real_renderer import render_respaldo_real


def _parse_local_day(value: str, target_tz: timezone) -> datetime.date:
    text = str(value or "").strip().lower()
    if not text or text in {"today", "hoy"}:
        return datetime.now(target_tz).date()
    try:
        return datetime.strptime(text, "%Y-%m-%d").date()
    except ValueError as exc:
        raise ValueError("local-day invalido, usa YYYY-MM-DD o 'today'") from exc


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Genera respaldo_real.html con mensajes reales del webhook (sin OCR)"
    )
    parser.add_argument("--db-path", default="tracking_events.db", help="Ruta SQLite")
    parser.add_argument("--user-id", default="", help="Filtro por user_id")
    parser.add_argument("--utc-offset", default="-03:00", help="Offset de hora local mostrado")
    parser.add_argument("--local-day", default="today", help="Dia local a mostrar (YYYY-MM-DD o today)")
    parser.add_argument("--page-size", type=int, default=40, help="Tamano de pagina de mensajes")
    parser.add_argument(
        "--auto-refresh-seconds",
        type=int,
        default=15,
        help="Listener auto-refresh (segundos). 0 desactiva",
    )
    parser.add_argument("--api-base-url", default="http://127.0.0.1:8000", help="Base URL del tracker_server")
    parser.add_argument("--output", default="respaldo_real.html", help="Archivo HTML de salida")
    return parser


def main() -> None:
    args = build_parser().parse_args()
    db_path = Path(args.db_path).resolve()
    target_tz = parse_utc_offset(str(args.utc_offset).strip())
    local_day = _parse_local_day(str(args.local_day), target_tz)
    user_filter = normalize_user_id(args.user_id)

    all_events = load_real_chat_events(
        db_path=db_path,
        user_id_filter=user_filter,
        target_tz=target_tz,
    )
    events = filter_events_by_local_day(
        events=all_events,
        target_tz=target_tz,
        local_day=local_day,
    )
    contacts = build_real_contacts(events)
    summary = build_respaldo_real_summary(events=events, user_id_filter=user_filter)

    api_base = str(args.api_base_url or "").strip().rstrip("/")
    query = {
        "utc_offset": str(args.utc_offset).strip(),
        "local_day": local_day.isoformat(),
    }
    if user_filter:
        query["user_id"] = user_filter
    endpoint_url = f"{api_base}/respaldo-real-data?{urlencode(query)}" if api_base else ""

    html = render_respaldo_real(
        summary=summary,
        contacts=contacts,
        events=events,
        generated_at_utc=datetime.now(timezone.utc).isoformat(),
        utc_offset=str(args.utc_offset).strip(),
        local_day_text=local_day.isoformat(),
        user_filter=user_filter,
        page_size=max(1, int(args.page_size or 40)),
        auto_refresh_seconds=max(0, int(args.auto_refresh_seconds or 0)),
        endpoint_url=endpoint_url,
    )

    output = Path(args.output).resolve()
    output.write_text(html, encoding="utf-8")

    print(f"HTML generado: {output}")
    print(f"Dia local filtrado: {local_day.isoformat()}")
    print(f"Mensajes: {len(events)}")
    print(f"Contactos: {len(contacts)}")
    print(f"Endpoint listener: {endpoint_url or 'desactivado'}")


if __name__ == "__main__":
    main()
