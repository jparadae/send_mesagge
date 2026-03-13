from __future__ import annotations

import argparse
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import urlencode

from chat_backup_data import parse_utc_offset
from device_telemetry_data import build_telemetry_summary, estimate_fuel, fetch_telemetry_rows
from device_telemetry_renderer import render_device_telemetry_dashboard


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
        description="Genera dashboard HTML de telemetria GPS para terreno/bencina"
    )
    parser.add_argument("--db-path", default="tracking_events.db", help="Ruta SQLite")
    parser.add_argument("--user-id", default="", help="Filtro user_id")
    parser.add_argument("--device-id", default="", help="Filtro device_id")
    parser.add_argument("--utc-offset", default="-03:00", help="Offset local mostrado")
    parser.add_argument("--local-day", default="today", help="Dia local (YYYY-MM-DD o today)")
    parser.add_argument("--order", choices=["asc", "desc"], default="desc", help="Orden de filas")
    parser.add_argument("--limit", type=int, default=5000, help="Max filas del dia")
    parser.add_argument("--page-size", type=int, default=40, help="Tamano de pagina")
    parser.add_argument("--auto-refresh-seconds", type=int, default=15, help="Auto-refresh HTML")
    parser.add_argument("--km-per-liter", type=float, default=12.0, help="Rendimiento km/l")
    parser.add_argument("--fuel-price", type=float, default=1300.0, help="Precio litro")
    parser.add_argument("--api-base-url", default="http://127.0.0.1:8000", help="Base URL tracker")
    parser.add_argument("--output", default="device_telemetry_dashboard.html", help="Archivo de salida")
    return parser


def main() -> None:
    args = build_parser().parse_args()
    db_path = Path(args.db_path).resolve()
    target_tz = parse_utc_offset(str(args.utc_offset).strip())
    local_day = _parse_local_day(str(args.local_day), target_tz)
    order = str(args.order or "desc").strip().lower()
    limit = max(1, min(30000, int(args.limit or 5000)))

    rows = fetch_telemetry_rows(
        str(db_path),
        user_id=str(args.user_id or "").strip(),
        device_id=str(args.device_id or "").strip(),
        local_day=local_day,
        target_tz=target_tz,
        limit=limit,
        order=order,
    )
    summary = build_telemetry_summary(rows)
    fuel = estimate_fuel(
        float(summary.get("distance_km") or 0.0),
        km_per_liter=float(args.km_per_liter or 12.0),
        fuel_price=float(args.fuel_price or 1300.0),
    )

    query_params = {
        "utc_offset": str(args.utc_offset).strip(),
        "local_day": local_day.isoformat(),
        "order": order,
        "limit": str(limit),
        "km_per_liter": str(float(args.km_per_liter or 12.0)),
        "fuel_price": str(float(args.fuel_price or 1300.0)),
    }
    if str(args.user_id or "").strip():
        query_params["user_id"] = str(args.user_id).strip()
    if str(args.device_id or "").strip():
        query_params["device_id"] = str(args.device_id).strip()

    api_base = str(args.api_base_url or "").strip().rstrip("/")
    endpoint_url = f"{api_base}/device/telemetry?{urlencode(query_params)}" if api_base else ""

    seed_payload = {
        "ok": True,
        "generated_at_utc": datetime.now(timezone.utc).isoformat(),
        "summary": summary,
        "fuel": fuel,
        "rows": rows,
    }

    html = render_device_telemetry_dashboard(
        seed_payload=seed_payload,
        endpoint_url=endpoint_url,
        generated_at_utc=datetime.now(timezone.utc).isoformat(),
        utc_offset=str(args.utc_offset).strip(),
        local_day=local_day.isoformat(),
        page_size=max(1, int(args.page_size or 40)),
        auto_refresh_seconds=max(0, int(args.auto_refresh_seconds or 0)),
    )

    output = Path(args.output).resolve()
    output.write_text(html, encoding="utf-8")
    print(f"HTML generado: {output}")
    print(f"Registros telemetry: {len(rows)}")
    print(f"Distancia km: {summary.get('distance_km', 0)}")
    print(f"Costo estimado: {fuel.get('fuel_cost_est', 0)}")
    print(f"Endpoint listener: {endpoint_url or 'desactivado'}")


if __name__ == "__main__":
    main()
