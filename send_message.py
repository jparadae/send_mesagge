import argparse
import json
import os
import re
import sqlite3
import webbrowser
from datetime import datetime, timezone
from pathlib import Path
from typing import Any
from urllib.error import HTTPError, URLError
from urllib.parse import urlparse
from urllib.request import Request, urlopen

import pywhatkit as kit

from tracking_token import create_tracking_token

DEFAULT_VIDEO_URL = "https://www.youtube.com/watch?v=IITfVcgWYPU"


def utc_now() -> str:
    return datetime.now(timezone.utc).isoformat()


def init_events_db(db_path: Path) -> None:
    with sqlite3.connect(db_path) as conn:
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS events (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                created_at TEXT NOT NULL,
                user_id TEXT NOT NULL,
                token TEXT NOT NULL,
                event_name TEXT NOT NULL,
                details_json TEXT,
                ip_address TEXT,
                user_agent TEXT
            )
            """
        )
        conn.execute("CREATE INDEX IF NOT EXISTS idx_events_created_at ON events(created_at)")
        conn.execute("CREATE INDEX IF NOT EXISTS idx_events_user_id ON events(user_id)")
        conn.commit()


def log_outbound_event(
    *,
    db_path_text: str,
    user_id: str,
    token: str,
    event_name: str,
    phone: str,
    tracking_url: str,
    video_url: str,
    click_only: bool,
    message: str,
    provider: str,
    send_status: str,
    extra_details: dict[str, Any] | None = None,
) -> None:
    db_text = db_path_text.strip()
    if not db_text:
        return

    db_path = Path(db_text)
    details = {
        "phone": phone,
        "video_url": video_url,
        "tracking_url": tracking_url,
        "click_only": bool(click_only),
        "message_text": message,
        "provider": provider,
        "send_status": send_status,
    }
    if isinstance(extra_details, dict):
        details.update(extra_details)

    try:
        init_events_db(db_path)
        with sqlite3.connect(db_path) as conn:
            conn.execute(
                """
                INSERT INTO events(created_at, user_id, token, event_name, details_json, ip_address, user_agent)
                VALUES (?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    utc_now(),
                    user_id,
                    token,
                    event_name,
                    json.dumps(details, ensure_ascii=True, separators=(",", ":")),
                    "local_sender",
                    provider,
                ),
            )
            conn.commit()
        print(f"Traza local guardada en {db_path} (evento: {event_name}).")
    except Exception as exc:  # pragma: no cover - solo aviso operativo
        print(f"Aviso: no se pudo guardar traza local de envio en {db_path}: {exc}")


def find_chrome_binary(chrome_path_text: str) -> str | None:
    explicit = chrome_path_text.strip()
    candidates: list[str] = []
    if explicit:
        candidates.append(explicit)

    program_files = os.getenv("ProgramFiles", r"C:\Program Files")
    program_files_x86 = os.getenv("ProgramFiles(x86)", r"C:\Program Files (x86)")
    local_app_data = os.getenv("LOCALAPPDATA", "")
    candidates.extend(
        [
            str(Path(program_files) / "Google" / "Chrome" / "Application" / "chrome.exe"),
            str(Path(program_files_x86) / "Google" / "Chrome" / "Application" / "chrome.exe"),
        ]
    )
    if local_app_data:
        candidates.append(str(Path(local_app_data) / "Google" / "Chrome" / "Application" / "chrome.exe"))

    for candidate in candidates:
        if Path(candidate).is_file():
            return candidate
    return None


def configure_browser(browser_mode: str, chrome_path_text: str) -> None:
    mode = (browser_mode or "chrome").strip().lower()
    if mode != "chrome":
        return

    chrome_binary = find_chrome_binary(chrome_path_text)
    if not chrome_binary:
        raise ValueError(
            "No se encontro Chrome. Instala Chrome o usa --chrome-path con la ruta a chrome.exe"
        )

    webbrowser.register("chrome", None, webbrowser.BackgroundBrowser(chrome_binary), preferred=True)
    print(f"Navegador forzado: Chrome ({chrome_binary})")


def normalize_phone(phone: str) -> str:
    phone = phone.strip()
    if not phone.startswith("+"):
        phone = "+" + phone
    if not re.fullmatch(r"\+[0-9]{8,15}", phone):
        raise ValueError("Numero invalido. Usa formato internacional, por ejemplo: +56935281354")
    return phone


def normalize_base_url(base_url: str) -> str:
    parsed = urlparse(base_url.strip())
    if parsed.scheme not in {"http", "https"} or not parsed.netloc:
        raise ValueError("La URL base del tracker es invalida. Ejemplo: https://mi-dominio.com")
    return f"{parsed.scheme}://{parsed.netloc}".rstrip("/")


def to_cloud_recipient(phone: str) -> str:
    return phone.strip().lstrip("+")


def post_json(url: str, payload: dict[str, Any], headers: dict[str, str], timeout: int = 20) -> dict[str, Any]:
    body = json.dumps(payload, ensure_ascii=True, separators=(",", ":")).encode("utf-8")
    req = Request(url, data=body, method="POST")
    for key, value in headers.items():
        req.add_header(key, value)

    try:
        with urlopen(req, timeout=timeout) as response:
            raw = response.read().decode("utf-8")
            return json.loads(raw) if raw else {}
    except HTTPError as exc:
        raw_error = exc.read().decode("utf-8", errors="replace")
        try:
            payload_error = json.loads(raw_error) if raw_error else {}
        except json.JSONDecodeError:
            payload_error = {"raw_error": raw_error}
        raise RuntimeError(f"HTTP {exc.code}: {payload_error}") from exc
    except URLError as exc:
        raise RuntimeError(f"Error de red al invocar Cloud API: {exc}") from exc


def send_via_whatsapp_cloud(
    *,
    recipient: str,
    message_text: str,
    access_token: str,
    phone_number_id: str,
    api_version: str,
    preview_url: bool,
) -> dict[str, Any]:
    if not access_token.strip():
        raise ValueError("Falta WhatsApp access token (usa --wa-access-token o WHATSAPP_ACCESS_TOKEN)")
    if not phone_number_id.strip():
        raise ValueError("Falta phone_number_id (usa --wa-phone-number-id o WHATSAPP_PHONE_NUMBER_ID)")

    api_ver = api_version.strip() or "v22.0"
    url = f"https://graph.facebook.com/{api_ver}/{phone_number_id.strip()}/messages"
    payload = {
        "messaging_product": "whatsapp",
        "to": recipient,
        "type": "text",
        "text": {
            "preview_url": bool(preview_url),
            "body": message_text,
        },
    }
    headers = {
        "Authorization": f"Bearer {access_token.strip()}",
        "Content-Type": "application/json",
    }
    return post_json(url, payload, headers=headers)


def default_message(user_id: str, tracking_url: str) -> str:
    return (
        f"Hola {user_id}, te comparto el video de induccion de la plataforma: {tracking_url} "
        "Cuando abras el enlace se registrara tu acceso para confirmar tu capacitacion."
    )


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Enviar mensaje de WhatsApp con video de induccion trackeable")
    parser.add_argument("--provider", choices=["web", "cloud"], default="web", help="Proveedor de envio WhatsApp")
    parser.add_argument("--phone", required=True, help="Numero destino en formato internacional (+569...)")
    parser.add_argument("--user-id", help="Identificador del usuario para reportes (si no, usa el telefono)")
    parser.add_argument("--video-url", default=DEFAULT_VIDEO_URL, help="URL del video de induccion")
    parser.add_argument("--base-url", help="URL publica del tracker, ej: https://abc.ngrok-free.app")
    parser.add_argument("--secret", help="Secret para firmar tokens (si no, usa TRACKING_SECRET)")
    parser.add_argument(
        "--click-only",
        action="store_true",
        help="Tracking solo de click: registra acceso y redirige directo al video (por defecto activo)",
    )
    parser.add_argument(
        "--with-landing",
        dest="click_only",
        action="store_false",
        help="Usa landing /v/<token> con reproductor embebido (desactiva click-only)",
    )
    parser.add_argument(
        "--message",
        help="Mensaje personalizado. Variables: {user_id}, {video_url}, {tracking_url}",
    )
    parser.add_argument("--ttl-hours", type=int, default=24 * 30, help="Vigencia del enlace de tracking en horas")
    parser.add_argument("--wait-time", type=int, default=20, help="Segundos para esperar carga de WhatsApp Web")
    parser.add_argument("--tab-close", action="store_true", help="Cerrar la pestana luego de enviar")
    parser.add_argument("--close-time", type=int, default=3, help="Segundos antes de cerrar pestana")
    parser.add_argument("--db-path", default="tracking_events.db", help="SQLite para guardar traza local de envios")
    parser.add_argument("--skip-outbound-log", action="store_true", help="No guardar evento local de envio")
    parser.add_argument("--browser", choices=["chrome", "auto"], default="chrome", help="Navegador para abrir WhatsApp Web")
    parser.add_argument("--chrome-path", default="", help="Ruta opcional a chrome.exe")
    parser.add_argument(
        "--wa-access-token",
        default=os.getenv("WHATSAPP_ACCESS_TOKEN", ""),
        help="Access token WhatsApp Cloud API (o WHATSAPP_ACCESS_TOKEN)",
    )
    parser.add_argument(
        "--wa-phone-number-id",
        default=os.getenv("WHATSAPP_PHONE_NUMBER_ID", ""),
        help="Phone Number ID de WhatsApp Cloud API (o WHATSAPP_PHONE_NUMBER_ID)",
    )
    parser.add_argument(
        "--wa-api-version",
        default=os.getenv("WHATSAPP_API_VERSION", "v22.0"),
        help="Version Graph API para WhatsApp Cloud, ej v22.0",
    )
    parser.add_argument(
        "--wa-preview-url",
        action=argparse.BooleanOptionalAction,
        default=True,
        help="Habilitar preview de URL en mensaje Cloud API",
    )
    parser.set_defaults(click_only=True)
    return parser


def main() -> None:
    args = build_parser().parse_args()
    provider = (args.provider or "web").strip().lower()
    if provider == "web":
        configure_browser(args.browser, args.chrome_path)

    phone = normalize_phone(args.phone)
    user_id = (args.user_id or phone.lstrip("+")).strip()
    if not user_id:
        raise ValueError("No se pudo determinar user_id para el tracking")

    tracking_url = args.video_url.strip()
    token = "direct_video_url"
    if args.base_url:
        token = create_tracking_token(
            user_id=user_id,
            video_url=args.video_url.strip(),
            ttl_hours=args.ttl_hours,
            secret=args.secret,
        )
        base_url = normalize_base_url(args.base_url)
        tracking_path = "c" if args.click_only else "v"
        tracking_url = f"{base_url}/{tracking_path}/{token}"
    else:
        print("Aviso: sin --base-url se enviara solo el link del video, sin tracking de aperturas.")

    if args.message:
        message = args.message.format(
            user_id=user_id,
            video_url=args.video_url.strip(),
            tracking_url=tracking_url,
        )
    else:
        message = default_message(user_id=user_id, tracking_url=tracking_url)

    print(f"Enviando mensaje a {phone}...")
    print(f"Mensaje: {message}")

    outbound_event_name = "whatsapp_outbound_local"
    outbound_status = "sent_by_pywhatkit"
    outbound_extra: dict[str, Any] = {}

    if provider == "cloud":
        cloud_response = send_via_whatsapp_cloud(
            recipient=to_cloud_recipient(phone),
            message_text=message,
            access_token=args.wa_access_token,
            phone_number_id=args.wa_phone_number_id,
            api_version=args.wa_api_version,
            preview_url=bool(args.wa_preview_url),
        )
        message_id = ""
        messages = cloud_response.get("messages")
        if isinstance(messages, list) and messages:
            first_message = messages[0] if isinstance(messages[0], dict) else {}
            message_id = str(first_message.get("id") or "").strip()
        print(f"Mensaje enviado por WhatsApp Cloud API. message_id={message_id or 'N/D'}")
        outbound_event_name = "whatsapp_outbound_cloud"
        outbound_status = "sent_by_cloud_api"
        outbound_extra = {
            "cloud_message_id": message_id,
            "cloud_response": cloud_response,
        }
    else:
        kit.sendwhatmsg_instantly(
            phone_no=phone,
            message=message,
            wait_time=args.wait_time,
            tab_close=args.tab_close,
            close_time=args.close_time,
        )
        print("Mensaje enviado.")

    if not args.skip_outbound_log:
        log_outbound_event(
            db_path_text=args.db_path,
            user_id=user_id,
            token=token,
            event_name=outbound_event_name,
            phone=phone,
            tracking_url=tracking_url,
            video_url=args.video_url.strip(),
            click_only=args.click_only,
            message=message,
            provider=provider,
            send_status=outbound_status,
            extra_details=outbound_extra,
        )


if __name__ == "__main__":
    main()
