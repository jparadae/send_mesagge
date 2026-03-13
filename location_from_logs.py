import argparse
import ipaddress
import json
import os
from dataclasses import dataclass
from typing import Any
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode
from urllib.request import Request, urlopen

DEFAULT_LOGS_URL = "http://127.0.0.1:8000/logs"


@dataclass
class IpLocation:
    ip_address: str
    country: str
    region: str
    city: str
    latitude: float | None
    longitude: float | None
    provider: str
    provider_error: str | None
    google_address: str | None
    google_error: str | None


def http_get_json(url: str, timeout: int = 15) -> dict[str, Any]:
    req = Request(url, headers={"User-Agent": "send-message-location/1.0"})
    with urlopen(req, timeout=timeout) as response:
        return json.loads(response.read().decode("utf-8"))


def is_public_ip(ip_text: str) -> bool:
    try:
        ip_obj = ipaddress.ip_address(ip_text)
    except ValueError:
        return False
    return not (
        ip_obj.is_private
        or ip_obj.is_loopback
        or ip_obj.is_reserved
        or ip_obj.is_link_local
        or ip_obj.is_multicast
        or ip_obj.is_unspecified
    )


def fetch_logs(
    logs_url: str,
    user_id: str,
    limit: int | None = None,
    order: str = "desc",
    sort_by: str = "created_at",
) -> list[dict[str, Any]]:
    params: dict[str, str] = {}
    if user_id:
        params["user_id"] = user_id
    if limit is not None and limit > 0:
        params["limit"] = str(limit)
    normalized_order = (order or "").strip().lower()
    if normalized_order in {"asc", "desc"}:
        params["order"] = normalized_order
    normalized_sort = (sort_by or "").strip().lower()
    if normalized_sort in {"id", "created_at"}:
        params["sort_by"] = normalized_sort
    query = urlencode(params)
    url = logs_url if not query else f"{logs_url}?{query}"
    payload = http_get_json(url)
    items = payload.get("items", [])
    if not isinstance(items, list):
        raise ValueError("Respuesta invalida del endpoint /logs: falta campo 'items'")
    return items


def lookup_ip_basic(ip_address: str) -> tuple[dict[str, Any], str | None]:
    # ipapi.co returns approximate geo data for an IP without credentials.
    # We later use Google Geocoding to normalize it into an address.
    try:
        payload = http_get_json(f"https://ipapi.co/{ip_address}/json/")
    except (HTTPError, URLError, TimeoutError) as exc:
        return {}, f"ipapi error: {exc}"

    if payload.get("error"):
        return payload, str(payload.get("reason", "unknown error"))
    return payload, None


def reverse_geocode_google(latitude: float, longitude: float, google_api_key: str) -> tuple[str | None, str | None]:
    params = urlencode(
        {
            "latlng": f"{latitude},{longitude}",
            "key": google_api_key,
            "language": "es",
        }
    )
    url = f"https://maps.googleapis.com/maps/api/geocode/json?{params}"

    try:
        payload = http_get_json(url)
    except (HTTPError, URLError, TimeoutError) as exc:
        return None, f"google geocode error: {exc}"

    status = str(payload.get("status", "UNKNOWN"))
    if status != "OK":
        error_message = payload.get("error_message", "")
        return None, f"{status} {error_message}".strip()

    results = payload.get("results", [])
    if not results:
        return None, "Sin resultados de reverse geocoding"
    return str(results[0].get("formatted_address", "")).strip() or None, None


def to_float(value: Any) -> float | None:
    try:
        return float(value)
    except (TypeError, ValueError):
        return None


def locate_ip(ip_address: str, google_api_key: str) -> IpLocation:
    payload, provider_error = lookup_ip_basic(ip_address)
    latitude = to_float(payload.get("latitude"))
    longitude = to_float(payload.get("longitude"))
    if latitude is None:
        latitude = to_float(payload.get("lat"))
    if longitude is None:
        longitude = to_float(payload.get("lon"))

    country = str(payload.get("country_name") or payload.get("country") or "").strip()
    region = str(payload.get("region") or payload.get("region_name") or "").strip()
    city = str(payload.get("city") or "").strip()

    google_address = None
    google_error = None
    if google_api_key and latitude is not None and longitude is not None:
        google_address, google_error = reverse_geocode_google(latitude, longitude, google_api_key)

    return IpLocation(
        ip_address=ip_address,
        country=country,
        region=region,
        city=city,
        latitude=latitude,
        longitude=longitude,
        provider="ipapi.co",
        provider_error=provider_error,
        google_address=google_address,
        google_error=google_error,
    )


def build_summary(items: list[dict[str, Any]]) -> dict[str, dict[str, Any]]:
    summary: dict[str, dict[str, Any]] = {}
    for item in items:
        ip = str(item.get("ip_address") or "").strip()
        if not ip:
            continue

        record = summary.setdefault(
            ip,
            {
                "events_count": 0,
                "last_event_at": "",
                "user_ids": set(),
                "event_names": set(),
            },
        )
        record["events_count"] += 1
        created_at = str(item.get("created_at") or "")
        if created_at and (not record["last_event_at"] or created_at > record["last_event_at"]):
            record["last_event_at"] = created_at
        user_id = str(item.get("user_id") or "").strip()
        if user_id:
            record["user_ids"].add(user_id)
        event_name = str(item.get("event_name") or "").strip()
        if event_name:
            record["event_names"].add(event_name)
    return summary


def as_sorted_list(summary: dict[str, dict[str, Any]]) -> list[tuple[str, dict[str, Any]]]:
    return sorted(
        summary.items(),
        key=lambda row: (row[1]["last_event_at"], row[0]),
        reverse=True,
    )


def run(logs_url: str, user_id: str, limit: int, google_api_key: str) -> dict[str, Any]:
    logs = fetch_logs(logs_url=logs_url, user_id=user_id, limit=limit)
    summary = build_summary(logs)
    ip_locations: dict[str, IpLocation] = {}

    for ip in summary:
        if not is_public_ip(ip):
            ip_locations[ip] = IpLocation(
                ip_address=ip,
                country="",
                region="",
                city="",
                latitude=None,
                longitude=None,
                provider="local-check",
                provider_error="IP privada/local/no valida",
                google_address=None,
                google_error=None,
            )
            continue
        ip_locations[ip] = locate_ip(ip, google_api_key)

    rows = []
    for ip, row in as_sorted_list(summary):
        location = ip_locations[ip]
        rows.append(
            {
                "ip_address": ip,
                "events_count": row["events_count"],
                "last_event_at": row["last_event_at"],
                "user_ids": sorted(row["user_ids"]),
                "event_names": sorted(row["event_names"]),
                "location": {
                    "country": location.country,
                    "region": location.region,
                    "city": location.city,
                    "latitude": location.latitude,
                    "longitude": location.longitude,
                    "google_address": location.google_address,
                    "google_maps_url": (
                        f"https://www.google.com/maps?q={location.latitude},{location.longitude}"
                        if location.latitude is not None and location.longitude is not None
                        else None
                    ),
                    "provider": location.provider,
                    "provider_error": location.provider_error,
                    "google_error": location.google_error,
                },
            }
        )

    return {
        "logs_count": len(logs),
        "unique_ips": len(rows),
        "rows": rows,
    }


def print_human_report(report: dict[str, Any]) -> None:
    print(f"Eventos analizados: {report['logs_count']}")
    print(f"IPs unicas: {report['unique_ips']}")
    print("")

    for row in report["rows"]:
        loc = row["location"]
        city_line = ", ".join(part for part in [loc["city"], loc["region"], loc["country"]] if part) or "N/D"
        print(f"IP: {row['ip_address']}")
        print(f"  Eventos: {row['events_count']}  Ultimo: {row['last_event_at'] or 'N/D'}")
        print(f"  Usuarios: {', '.join(row['user_ids']) or 'N/D'}")
        print(f"  Zona aproximada: {city_line}")
        print(f"  Coordenadas: {loc['latitude']}, {loc['longitude']}")
        if loc["google_address"]:
            print(f"  Direccion Google: {loc['google_address']}")
        if loc["google_maps_url"]:
            print(f"  Maps: {loc['google_maps_url']}")
        if loc["provider_error"]:
            print(f"  Aviso proveedor IP: {loc['provider_error']}")
        if loc["google_error"]:
            print(f"  Aviso Google: {loc['google_error']}")
        print("")


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Muestra ubicacion aproximada de IPs usando datos de /logs y Google Geocoding",
    )
    parser.add_argument("--logs-url", default=DEFAULT_LOGS_URL, help="Endpoint /logs del tracker")
    parser.add_argument("--user-id", default="", help="Filtra por user_id")
    parser.add_argument("--limit", type=int, default=100, help="Cantidad de eventos a consultar")
    parser.add_argument(
        "--google-api-key",
        default=os.getenv("GOOGLE_MAPS_API_KEY", ""),
        help="Google API key para reverse geocoding (o usa GOOGLE_MAPS_API_KEY)",
    )
    parser.add_argument("--out-json", default="", help="Archivo opcional para guardar reporte JSON")
    return parser


def main() -> None:
    args = build_parser().parse_args()
    report = run(
        logs_url=args.logs_url.strip(),
        user_id=args.user_id.strip(),
        limit=max(1, min(500, args.limit)),
        google_api_key=args.google_api_key.strip(),
    )
    print_human_report(report)

    if args.out_json:
        with open(args.out_json, "w", encoding="utf-8") as file:
            json.dump(report, file, indent=2, ensure_ascii=False)
        print(f"Reporte JSON guardado en: {args.out_json}")


if __name__ == "__main__":
    main()
