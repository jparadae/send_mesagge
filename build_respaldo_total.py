import argparse
from datetime import datetime, timezone
import json
from pathlib import Path
from urllib.parse import urlencode

from chat_backup_data import (
    build_backup_summary,
    build_contacts_summary,
    load_chat_events,
    normalize_user_id,
    parse_utc_offset,
)
from chat_backup_imports import load_imported_chat_rows
from chat_backup_renderer import render_chat_backup_dashboard
from chat_imports_renderer import render_chat_imports_dashboard
from device_telemetry_data import (
    build_telemetry_summary,
    estimate_fuel,
    fetch_telemetry_rows,
)
from device_telemetry_renderer import render_device_telemetry_dashboard
from respaldo_real_data import (
    build_real_contacts,
    build_respaldo_real_summary,
    filter_events_by_local_day,
    load_real_chat_events,
)
from respaldo_real_renderer import render_respaldo_real
from respaldo_total_renderer import render_respaldo_total
from whatsapp_media_gallery_data import collect_whatsapp_media
from whatsapp_media_gallery_renderer import render_whatsapp_media_gallery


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
        description="Genera respaldo_total.html con webhook + imports texto + galeria imagenes"
    )
    parser.add_argument("--db-path", default="tracking_events.db", help="Ruta SQLite")
    parser.add_argument("--user-id", default="", help="Filtro por user_id en vista webhook")
    parser.add_argument("--utc-offset", default="-03:00", help="Offset de hora para mostrar en HTML")
    parser.add_argument("--local-day", default="today", help="Dia local para chats del dia y telemetria")
    parser.add_argument("--api-base-url", default="http://127.0.0.1:8000", help="Base URL tracker para listeners")
    parser.add_argument("--auto-refresh-seconds", type=int, default=15, help="Auto-refresh en paginas realtime")
    parser.add_argument("--imports-dir", default="imports_whatsapp", help="Carpeta con exports/zip de WhatsApp")
    parser.add_argument(
        "--owner-names",
        default="",
        help="Nombres del propietario para clasificar outbound en imports de texto",
    )
    parser.add_argument(
        "--imports-user-id",
        default="",
        help="Forzar user_id unico en imports de texto (ej: 56935281354)",
    )
    parser.add_argument(
        "--imports-day-first",
        choices=["yes", "no"],
        default="yes",
        help="Interpreta fechas imports como DD/MM/AA (yes) o MM/DD/AA (no)",
    )
    parser.add_argument("--webhook-page-size", type=int, default=30, help="Tamano pagina vista webhook")
    parser.add_argument("--day-chat-page-size", type=int, default=30, help="Tamano pagina chat del dia")
    parser.add_argument("--telemetry-page-size", type=int, default=40, help="Tamano pagina telemetria")
    parser.add_argument("--telemetry-limit", type=int, default=5000, help="Max puntos telemetria por dia")
    parser.add_argument("--km-per-liter", type=float, default=12.0, help="Rendimiento km/l")
    parser.add_argument("--fuel-price", type=float, default=1300.0, help="Precio combustible")
    parser.add_argument("--imports-page-size", type=int, default=80, help="Tamano pagina vista imports texto")
    parser.add_argument("--media-page-size", type=int, default=60, help="Tamano pagina vista galeria")
    parser.add_argument("--output-dir", default=".", help="Carpeta de salida HTML")
    parser.add_argument("--total-output", default="respaldo_total.html", help="Archivo HTML principal")
    parser.add_argument("--webhook-output", default="chat_backup_dashboard.html", help="Archivo vista webhook")
    parser.add_argument("--day-chat-output", default="respaldo_real.html", help="Archivo vista chats del dia")
    parser.add_argument(
        "--telemetry-output",
        default="device_telemetry_dashboard.html",
        help="Archivo vista telemetria GPS",
    )
    parser.add_argument("--location-output", default="location_users.html", help="Archivo vista ubicacion")
    parser.add_argument("--imports-output", default="chat_imports_dashboard.html", help="Archivo vista imports texto")
    parser.add_argument("--media-output", default="whatsapp_media_gallery.html", help="Archivo vista galeria")
    parser.add_argument(
        "--open-session-output",
        default="whatsapp_open_session_backup.html",
        help="Archivo vista chats extraidos desde sesion abierta",
    )
    parser.add_argument(
        "--open-session-json",
        default="whatsapp_open_session_backup.json",
        help="JSON de respaldo chats sesion abierta (para mostrar contador)",
    )
    parser.add_argument("--media-assets-dir", default="whatsapp_media_assets", help="Carpeta assets de galeria")
    return parser


def main() -> None:
    args = build_parser().parse_args()
    now_utc = datetime.now(timezone.utc).isoformat()
    target_tz = parse_utc_offset(args.utc_offset.strip())
    local_day = _parse_local_day(str(args.local_day), target_tz)
    user_filter = normalize_user_id(args.user_id)
    db_path = Path(args.db_path).resolve()
    imports_dir = Path(args.imports_dir).resolve()
    output_dir = Path(args.output_dir).resolve()
    output_dir.mkdir(parents=True, exist_ok=True)

    webhook_output = output_dir / args.webhook_output
    day_chat_output = output_dir / args.day_chat_output
    telemetry_output = output_dir / args.telemetry_output
    location_output = output_dir / args.location_output
    imports_output = output_dir / args.imports_output
    media_output = output_dir / args.media_output
    open_session_output = output_dir / args.open_session_output
    open_session_json = output_dir / args.open_session_json
    total_output = output_dir / args.total_output
    media_assets_dir = output_dir / args.media_assets_dir

    # 1) Dashboard webhook
    webhook_events = load_chat_events(db_path, user_filter, target_tz)
    webhook_contacts = build_contacts_summary(webhook_events)
    webhook_summary = build_backup_summary(webhook_events, user_filter)
    webhook_html = render_chat_backup_dashboard(
        summary=webhook_summary,
        contacts=webhook_contacts,
        events=webhook_events,
        generated_at_utc=now_utc,
        utc_offset=args.utc_offset.strip(),
        user_filter=user_filter,
        page_size=max(1, int(args.webhook_page_size or 30)),
    )
    webhook_output.write_text(webhook_html, encoding="utf-8")

    # 1.1) Dashboard chats del dia (realtime webhook)
    all_real_events = load_real_chat_events(
        db_path=db_path,
        user_id_filter=user_filter,
        target_tz=target_tz,
    )
    day_real_events = filter_events_by_local_day(
        events=all_real_events,
        target_tz=target_tz,
        local_day=local_day,
    )
    day_real_events = [
        row
        for row in day_real_events
        if str(row.get("direction") or "").strip().lower() in {"inbound", "outbound"}
    ]
    day_real_contacts = build_real_contacts(day_real_events)
    day_real_summary = build_respaldo_real_summary(
        events=day_real_events,
        user_id_filter=user_filter,
    )
    api_base = str(args.api_base_url or "").strip().rstrip("/")
    day_query = {
        "utc_offset": args.utc_offset.strip(),
        "local_day": local_day.isoformat(),
        "direction": "chat",
    }
    if user_filter:
        day_query["user_id"] = user_filter
    day_endpoint = f"{api_base}/respaldo-real-data?{urlencode(day_query)}" if api_base else ""
    day_chat_html = render_respaldo_real(
        summary=day_real_summary,
        contacts=day_real_contacts,
        events=day_real_events,
        generated_at_utc=now_utc,
        utc_offset=args.utc_offset.strip(),
        local_day_text=local_day.isoformat(),
        user_filter=user_filter,
        page_size=max(1, int(args.day_chat_page_size or 30)),
        auto_refresh_seconds=max(0, int(args.auto_refresh_seconds or 0)),
        endpoint_url=day_endpoint,
    )
    day_chat_output.write_text(day_chat_html, encoding="utf-8")

    # 1.2) Dashboard telemetria GPS exacta
    telemetry_rows = fetch_telemetry_rows(
        str(db_path),
        user_id=user_filter,
        device_id="",
        local_day=local_day,
        target_tz=target_tz,
        limit=max(1, int(args.telemetry_limit or 5000)),
        order="desc",
    )
    telemetry_summary = build_telemetry_summary(telemetry_rows)
    telemetry_fuel = estimate_fuel(
        float(telemetry_summary.get("distance_km") or 0.0),
        km_per_liter=float(args.km_per_liter or 12.0),
        fuel_price=float(args.fuel_price or 1300.0),
    )
    telemetry_query = {
        "utc_offset": args.utc_offset.strip(),
        "local_day": local_day.isoformat(),
        "order": "desc",
        "limit": str(max(1, int(args.telemetry_limit or 5000))),
        "km_per_liter": str(float(args.km_per_liter or 12.0)),
        "fuel_price": str(float(args.fuel_price or 1300.0)),
    }
    if user_filter:
        telemetry_query["user_id"] = user_filter
    telemetry_endpoint = f"{api_base}/device/telemetry?{urlencode(telemetry_query)}" if api_base else ""
    telemetry_seed = {
        "ok": True,
        "generated_at_utc": now_utc,
        "summary": telemetry_summary,
        "fuel": telemetry_fuel,
        "rows": telemetry_rows,
    }
    telemetry_html = render_device_telemetry_dashboard(
        seed_payload=telemetry_seed,
        endpoint_url=telemetry_endpoint,
        generated_at_utc=now_utc,
        utc_offset=args.utc_offset.strip(),
        local_day=local_day.isoformat(),
        page_size=max(1, int(args.telemetry_page_size or 40)),
        auto_refresh_seconds=max(0, int(args.auto_refresh_seconds or 0)),
    )
    telemetry_output.write_text(telemetry_html, encoding="utf-8")

    # 2) Dashboard imports texto
    imports_rows = load_imported_chat_rows(
        imports_dir=imports_dir,
        target_tz=target_tz,
        forced_user_id=args.imports_user_id.strip(),
        day_first=args.imports_day_first.strip().lower() != "no",
    )
    owner_names = {part.strip().lower() for part in args.owner_names.split(",") if part.strip()}
    for row in imports_rows:
        author = str(row.get("author") or "").strip().lower()
        row["direction"] = "outbound" if owner_names and author in owner_names else "inbound"
    imports_html = render_chat_imports_dashboard(
        rows=imports_rows,
        imports_dir=str(imports_dir),
        generated_at_utc=now_utc,
        utc_offset=args.utc_offset.strip(),
        owner_names_label=args.owner_names.strip(),
        page_size=max(1, int(args.imports_page_size or 80)),
    )
    imports_output.write_text(imports_html, encoding="utf-8")

    # 3) Galeria de imagenes desde ZIP
    media_items = collect_whatsapp_media(
        source_dir=imports_dir,
        assets_dir=media_assets_dir,
        output_base_dir=output_dir,
        clean_assets=True,
    )
    media_html = render_whatsapp_media_gallery(
        items=media_items,
        generated_at_utc=now_utc,
        source_dir=str(imports_dir),
        output_assets_dir=str(media_assets_dir),
        page_size=max(1, int(args.media_page_size or 60)),
    )
    media_output.write_text(media_html, encoding="utf-8")

    open_session_chats = 0
    if open_session_json.exists():
        try:
            payload = json.loads(open_session_json.read_text(encoding="utf-8"))
            open_session_chats = int(payload.get("count") or 0)
        except (json.JSONDecodeError, ValueError, OSError):
            open_session_chats = 0

    location_rows = 0
    location_json = output_dir / "location_users.json"
    if location_json.exists():
        try:
            payload = json.loads(location_json.read_text(encoding="utf-8"))
            location_rows = len(payload.get("rows") or [])
        except (json.JSONDecodeError, OSError, TypeError):
            location_rows = 0

    # 4) Vista principal unificada
    total_html = render_respaldo_total(
        generated_at_utc=now_utc,
        imports_dir=str(imports_dir),
        webhook_contacts=webhook_summary.contacts_count,
        webhook_messages=webhook_summary.messages_count,
        imports_messages=len(imports_rows),
        media_images=len(media_items),
        open_session_chats=open_session_chats,
        day_chat_messages=int(day_real_summary.mensajes_respaldo),
        telemetry_points=int(telemetry_summary.get("points_count") or 0),
        location_rows=location_rows,
        webhook_page=webhook_output.name,
        day_chat_page=day_chat_output.name,
        telemetry_page=telemetry_output.name,
        location_page=location_output.name,
        imports_page=imports_output.name,
        media_page=media_output.name,
        open_session_page=open_session_output.name,
    )
    total_output.write_text(total_html, encoding="utf-8")

    print(f"HTML principal: {total_output}")
    print(f"- webhook: {webhook_output} (mensajes={webhook_summary.messages_count}, contactos={webhook_summary.contacts_count})")
    print(f"- chats dia: {day_chat_output} (mensajes={day_real_summary.mensajes_respaldo})")
    print(f"- telemetria: {telemetry_output} (puntos={telemetry_summary.get('points_count', 0)})")
    print(f"- ubicacion: {location_output} (filas={location_rows})")
    print(f"- imports texto: {imports_output} (mensajes={len(imports_rows)})")
    print(f"- galeria: {media_output} (imagenes={len(media_items)})")
    print(f"- sesion abierta: {open_session_output} (chats={open_session_chats})")


if __name__ == "__main__":
    main()
