from __future__ import annotations

import json
import math
import sqlite3
from dataclasses import dataclass
from datetime import date, datetime, time, timedelta, timezone
from typing import Any


TRIP_STATES = {"start", "move", "stop"}


@dataclass(frozen=True)
class TelemetryValidationResult:
    ok: bool
    data: dict[str, Any]
    errors: list[str]


def init_device_telemetry_table(conn: sqlite3.Connection) -> None:
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS device_telemetry (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            timestamp_utc TEXT NOT NULL,
            device_id TEXT NOT NULL,
            user_id TEXT NOT NULL,
            lat REAL,
            lon REAL,
            accuracy_m REAL,
            speed_kmh REAL,
            battery REAL,
            trip_state TEXT NOT NULL,
            source TEXT,
            details_json TEXT,
            ip_address TEXT,
            user_agent TEXT,
            created_at TEXT NOT NULL
        )
        """
    )
    conn.execute("CREATE INDEX IF NOT EXISTS idx_device_telemetry_ts ON device_telemetry(timestamp_utc)")
    conn.execute("CREATE INDEX IF NOT EXISTS idx_device_telemetry_user ON device_telemetry(user_id)")
    conn.execute("CREATE INDEX IF NOT EXISTS idx_device_telemetry_device ON device_telemetry(device_id)")
    conn.execute("CREATE INDEX IF NOT EXISTS idx_device_telemetry_trip_state ON device_telemetry(trip_state)")


def utc_now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def parse_iso_utc(value: str) -> datetime:
    raw = str(value or "").strip()
    if not raw:
        return datetime.min.replace(tzinfo=timezone.utc)
    try:
        dt = datetime.fromisoformat(raw.replace("Z", "+00:00"))
    except ValueError:
        return datetime.min.replace(tzinfo=timezone.utc)
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc)


def format_local(iso_text: str, target_tz: timezone) -> str:
    dt = parse_iso_utc(iso_text)
    if dt == datetime.min.replace(tzinfo=timezone.utc):
        return "N/D"
    return dt.astimezone(target_tz).strftime("%Y-%m-%d %H:%M:%S")


def _as_float(value: Any) -> float | None:
    if value is None:
        return None
    try:
        return float(value)
    except (TypeError, ValueError):
        return None


def _safe_text(value: Any, max_len: int) -> str:
    text = str(value or "").strip()
    if len(text) > max_len:
        return text[:max_len]
    return text


def _normalize_trip_state(value: Any) -> str:
    state = str(value or "").strip().lower()
    if state in TRIP_STATES:
        return state
    if not state:
        return "move"
    return "move"


def normalize_telemetry_payload(payload: dict[str, Any]) -> TelemetryValidationResult:
    errors: list[str] = []
    data: dict[str, Any] = {}

    if not isinstance(payload, dict):
        return TelemetryValidationResult(ok=False, data={}, errors=["payload debe ser JSON objeto"])

    device_id = _safe_text(payload.get("device_id"), 120)
    user_id = _safe_text(payload.get("user_id"), 80)
    if not device_id:
        errors.append("device_id es requerido")
    if not user_id:
        errors.append("user_id es requerido")
    data["device_id"] = device_id
    data["user_id"] = user_id

    timestamp_utc_raw = str(payload.get("timestamp_utc") or "").strip()
    if timestamp_utc_raw:
        parsed = parse_iso_utc(timestamp_utc_raw)
        if parsed == datetime.min.replace(tzinfo=timezone.utc):
            errors.append("timestamp_utc invalido, usa ISO8601")
        else:
            data["timestamp_utc"] = parsed.isoformat()
    else:
        data["timestamp_utc"] = utc_now_iso()

    lat = _as_float(payload.get("lat"))
    lon = _as_float(payload.get("lon"))
    if lat is None:
        lat = _as_float(payload.get("latitude"))
    if lon is None:
        lon = _as_float(payload.get("lng"))
    if lon is None:
        lon = _as_float(payload.get("longitude"))
    if lat is None or lon is None:
        errors.append("lat y lon son requeridos")
    else:
        if lat < -90 or lat > 90:
            errors.append("lat fuera de rango [-90,90]")
        if lon < -180 or lon > 180:
            errors.append("lon fuera de rango [-180,180]")
    data["lat"] = lat
    data["lon"] = lon

    accuracy_m = _as_float(payload.get("accuracy_m"))
    speed_kmh = _as_float(payload.get("speed_kmh"))
    battery = _as_float(payload.get("battery"))

    if accuracy_m is not None and accuracy_m < 0:
        errors.append("accuracy_m debe ser >= 0")
    if speed_kmh is not None and speed_kmh < 0:
        errors.append("speed_kmh debe ser >= 0")
    if battery is not None and (battery < 0 or battery > 100):
        errors.append("battery debe estar entre 0 y 100")

    data["accuracy_m"] = accuracy_m
    data["speed_kmh"] = speed_kmh
    data["battery"] = battery
    data["trip_state"] = _normalize_trip_state(payload.get("trip_state"))
    data["source"] = _safe_text(payload.get("source") or "custom_app", 120)

    details = payload.get("details")
    if details is None:
        details = {}
    if not isinstance(details, dict):
        errors.append("details debe ser objeto JSON si se envia")
        details = {}
    data["details_json"] = json.dumps(details, ensure_ascii=False, separators=(",", ":"))

    return TelemetryValidationResult(ok=not errors, data=data, errors=errors)


def insert_telemetry(
    db_path: str,
    *,
    record: dict[str, Any],
    ip_address: str,
    user_agent: str,
) -> int:
    with sqlite3.connect(db_path) as conn:
        conn.execute(
            """
            INSERT INTO device_telemetry(
                timestamp_utc, device_id, user_id, lat, lon, accuracy_m, speed_kmh,
                battery, trip_state, source, details_json, ip_address, user_agent, created_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                str(record.get("timestamp_utc") or utc_now_iso()),
                str(record.get("device_id") or ""),
                str(record.get("user_id") or ""),
                record.get("lat"),
                record.get("lon"),
                record.get("accuracy_m"),
                record.get("speed_kmh"),
                record.get("battery"),
                str(record.get("trip_state") or "move"),
                str(record.get("source") or "custom_app"),
                str(record.get("details_json") or "{}"),
                str(ip_address or "")[:80],
                str(user_agent or "")[:240],
                utc_now_iso(),
            ),
        )
        row_id = int(conn.execute("SELECT last_insert_rowid()").fetchone()[0])
        conn.commit()
    return row_id


def _local_day_bounds(local_day: date, target_tz: timezone) -> tuple[str, str]:
    start_local = datetime.combine(local_day, time.min, tzinfo=target_tz)
    end_local = start_local + timedelta(days=1)
    return start_local.astimezone(timezone.utc).isoformat(), end_local.astimezone(timezone.utc).isoformat()


def fetch_telemetry_rows(
    db_path: str,
    *,
    user_id: str,
    device_id: str,
    local_day: date,
    target_tz: timezone,
    limit: int,
    order: str,
) -> list[dict[str, Any]]:
    start_utc, end_utc = _local_day_bounds(local_day, target_tz)
    order_sql = "ASC" if str(order or "").strip().lower() == "asc" else "DESC"
    cap_limit = max(1, min(30000, int(limit or 5000)))

    where_parts = ["timestamp_utc >= ?", "timestamp_utc < ?"]
    params: list[Any] = [start_utc, end_utc]

    clean_user = str(user_id or "").strip()
    clean_device = str(device_id or "").strip()
    if clean_user:
        where_parts.append("user_id = ?")
        params.append(clean_user)
    if clean_device:
        where_parts.append("device_id = ?")
        params.append(clean_device)

    query = f"""
        SELECT id, timestamp_utc, device_id, user_id, lat, lon, accuracy_m, speed_kmh,
               battery, trip_state, source, details_json, ip_address, user_agent
        FROM device_telemetry
        WHERE {" AND ".join(where_parts)}
        ORDER BY timestamp_utc {order_sql}, id {order_sql}
        LIMIT ?
    """
    params.append(cap_limit)

    with sqlite3.connect(db_path) as conn:
        conn.row_factory = sqlite3.Row
        rows = conn.execute(query, params).fetchall()

    output: list[dict[str, Any]] = []
    for row in rows:
        raw_details = row["details_json"] or "{}"
        try:
            details = json.loads(raw_details)
        except json.JSONDecodeError:
            details = {}
        if not isinstance(details, dict):
            details = {}

        lat = row["lat"]
        lon = row["lon"]
        maps_url = ""
        if lat is not None and lon is not None:
            maps_url = f"https://www.google.com/maps?q={lat},{lon}"

        output.append(
            {
                "id": int(row["id"] or 0),
                "timestamp_utc": str(row["timestamp_utc"] or ""),
                "timestamp_local": format_local(str(row["timestamp_utc"] or ""), target_tz),
                "device_id": str(row["device_id"] or ""),
                "user_id": str(row["user_id"] or ""),
                "lat": row["lat"],
                "lon": row["lon"],
                "accuracy_m": row["accuracy_m"],
                "speed_kmh": row["speed_kmh"],
                "battery": row["battery"],
                "trip_state": str(row["trip_state"] or ""),
                "source": str(row["source"] or ""),
                "details_json": json.dumps(details, ensure_ascii=False, separators=(",", ":")),
                "ip_address": str(row["ip_address"] or ""),
                "user_agent": str(row["user_agent"] or ""),
                "maps_url": maps_url,
            }
        )
    return output


def _haversine_km(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    radius = 6371.0088
    dlat = math.radians(lat2 - lat1)
    dlon = math.radians(lon2 - lon1)
    a = (
        math.sin(dlat / 2) ** 2
        + math.cos(math.radians(lat1)) * math.cos(math.radians(lat2)) * math.sin(dlon / 2) ** 2
    )
    c = 2 * math.atan2(math.sqrt(a), math.sqrt(1 - a))
    return radius * c


def build_telemetry_summary(rows: list[dict[str, Any]]) -> dict[str, Any]:
    if not rows:
        return {
            "points_count": 0,
            "devices_count": 0,
            "users_count": 0,
            "distance_km": 0.0,
            "trips_count": 0,
            "avg_speed_kmh": 0.0,
            "start_count": 0,
            "move_count": 0,
            "stop_count": 0,
            "per_device": [],
        }

    users = {str(r.get("user_id") or "").strip() for r in rows if str(r.get("user_id") or "").strip()}
    devices = {str(r.get("device_id") or "").strip() for r in rows if str(r.get("device_id") or "").strip()}

    start_count = sum(1 for r in rows if str(r.get("trip_state") or "") == "start")
    move_count = sum(1 for r in rows if str(r.get("trip_state") or "") == "move")
    stop_count = sum(1 for r in rows if str(r.get("trip_state") or "") == "stop")
    trips_count = start_count if start_count > 0 else (1 if rows else 0)

    speed_values = [float(r["speed_kmh"]) for r in rows if r.get("speed_kmh") is not None]
    avg_speed = (sum(speed_values) / len(speed_values)) if speed_values else 0.0

    grouped: dict[tuple[str, str], list[dict[str, Any]]] = {}
    for row in rows:
        key = (str(row.get("user_id") or "").strip(), str(row.get("device_id") or "").strip())
        grouped.setdefault(key, []).append(row)

    distance_total = 0.0
    per_device: list[dict[str, Any]] = []
    for (user_id, device_id), values in grouped.items():
        ordered = sorted(values, key=lambda r: parse_iso_utc(str(r.get("timestamp_utc") or "")))
        device_distance = 0.0
        prev: dict[str, Any] | None = None
        for current in ordered:
            if prev is None:
                prev = current
                continue
            lat1 = prev.get("lat")
            lon1 = prev.get("lon")
            lat2 = current.get("lat")
            lon2 = current.get("lon")
            if None in {lat1, lon1, lat2, lon2}:
                prev = current
                continue
            segment = _haversine_km(float(lat1), float(lon1), float(lat2), float(lon2))
            if 0 <= segment <= 200:
                device_distance += segment
            prev = current

        distance_total += device_distance
        last_row = ordered[-1]
        per_device.append(
            {
                "user_id": user_id,
                "device_id": device_id,
                "points_count": len(ordered),
                "distance_km": round(device_distance, 3),
                "last_state": str(last_row.get("trip_state") or ""),
                "last_timestamp_utc": str(last_row.get("timestamp_utc") or ""),
            }
        )

    per_device.sort(key=lambda r: float(r.get("distance_km") or 0.0), reverse=True)
    return {
        "points_count": len(rows),
        "devices_count": len(devices),
        "users_count": len(users),
        "distance_km": round(distance_total, 3),
        "trips_count": trips_count,
        "avg_speed_kmh": round(avg_speed, 3),
        "start_count": start_count,
        "move_count": move_count,
        "stop_count": stop_count,
        "per_device": per_device,
    }


def estimate_fuel(distance_km: float, km_per_liter: float, fuel_price: float) -> dict[str, float]:
    safe_distance = max(0.0, float(distance_km or 0.0))
    safe_km_per_liter = max(0.1, float(km_per_liter or 0.0))
    safe_price = max(0.0, float(fuel_price or 0.0))
    liters = safe_distance / safe_km_per_liter
    cost = liters * safe_price
    return {
        "km_per_liter": round(safe_km_per_liter, 3),
        "fuel_price": round(safe_price, 3),
        "fuel_liters_est": round(liters, 3),
        "fuel_cost_est": round(cost, 2),
    }

