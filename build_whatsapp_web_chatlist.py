import argparse
from datetime import datetime, timezone
import json
from pathlib import Path

from whatsapp_open_session_data import collect_chats_from_open_session
from whatsapp_open_session_renderer import render_open_session_chat_backup


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Respalda listado + detalle de chats usando la sesion de Chrome ya abierta"
    )
    parser.add_argument("--output", default="whatsapp_web_chatlist.html", help="Archivo HTML de salida")
    parser.add_argument("--output-json", default="whatsapp_web_chatlist.json", help="Archivo JSON de salida")
    parser.add_argument(
        "--dashboard-base-url",
        default="http://127.0.0.1:8000",
        help="Base URL del tracker_server para abrir /dashboard/<archivo>",
    )
    parser.add_argument("--captures-dir", default="wa_open_session_captures", help="Carpeta de capturas OCR")
    parser.add_argument(
        "--tesseract-path",
        default=r"C:\Program Files\Tesseract-OCR\tesseract.exe",
        help="Ruta tesseract.exe",
    )
    parser.add_argument("--scroll-rounds", type=int, default=16, help="Rondas de scroll para ampliar captura")
    parser.add_argument("--scroll-pause-sec", type=float, default=0.9, help="Pausa entre scrolls")
    parser.add_argument("--page-size", type=int, default=40, help="Tamano de pagina en HTML")
    parser.add_argument(
        "--detail-method",
        choices=["clipboard", "ocr", "none"],
        default="clipboard",
        help="Metodo detalle chat: clipboard (ligero), ocr (fallback) o none",
    )
    parser.add_argument(
        "--detail-messages-limit",
        type=int,
        default=40,
        help="Maximo de mensajes por chat para detalle",
    )
    parser.add_argument(
        "--detail-chat-limit",
        type=int,
        default=15,
        help="Maximo de chats a enriquecer con detalle",
    )
    parser.add_argument(
        "--today-only",
        choices=["yes", "no"],
        default="yes",
        help="Muestra por defecto solo chats del dia (HH:MM / Hoy)",
    )
    parser.add_argument(
        "--keep-open",
        action="store_true",
        help="Compatibilidad legacy (sin efecto)",
    )
    return parser


def main() -> None:
    args = build_parser().parse_args()
    now_utc = datetime.now(timezone.utc).isoformat()
    output_html = Path(args.output).resolve()
    output_json = Path(args.output_json).resolve()
    captures_dir = Path(args.captures_dir).resolve()

    print("Modo open-session: scraping ligero sin Selenium (solo ventana/pestana activa de WhatsApp).")

    chats, metadata = collect_chats_from_open_session(
        captures_dir=captures_dir,
        tesseract_path=args.tesseract_path.strip(),
        scroll_rounds=max(1, int(args.scroll_rounds)),
        pause_sec=max(0.1, float(args.scroll_pause_sec)),
        detail_messages_limit=max(5, int(args.detail_messages_limit)),
        detail_chat_limit=max(0, int(args.detail_chat_limit)),
        detail_method=str(args.detail_method or "clipboard").strip().lower(),
    )

    payload = {
        "generated_at_utc": now_utc,
        "count": len(chats),
        "metadata": metadata,
        "items": chats,
        "today_count": sum(1 for row in chats if bool(row.get("is_today"))),
        "with_details": sum(1 for row in chats if int(row.get("message_count") or 0) > 0),
    }
    output_json.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")

    html = render_open_session_chat_backup(
        chats=chats,
        generated_at_utc=now_utc,
        metadata=metadata,
        page_size=max(1, int(args.page_size or 40)),
        today_only_default=args.today_only.strip().lower() != "no",
    )
    output_html.write_text(html, encoding="utf-8")

    print(f"HTML generado: {output_html}")
    print(f"JSON generado: {output_json}")
    print(f"Chats detectados: {len(chats)}")
    print(f"Con detalle conversacion: {payload['with_details']}")
    print(f"Metodo usado: {metadata.get('method')}")
    dashboard_base = str(args.dashboard_base_url or "").strip().rstrip("/")
    if dashboard_base:
        print(f"Dashboard URL: {dashboard_base}/dashboard/{output_html.name}")


if __name__ == "__main__":
    main()
