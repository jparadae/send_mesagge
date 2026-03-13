import argparse
from datetime import datetime, timezone
from pathlib import Path

from chat_backup_data import parse_utc_offset
from chat_backup_imports import load_imported_chat_rows
from chat_imports_renderer import render_chat_imports_dashboard


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Genera HTML para revisar masivamente exports TXT de WhatsApp sin abrir carpeta por carpeta"
    )
    parser.add_argument("--imports-dir", required=True, help="Carpeta raiz con exports .txt")
    parser.add_argument("--utc-offset", default="-03:00", help="Offset de hora para mostrar en HTML")
    parser.add_argument(
        "--owner-names",
        default="",
        help="Nombres del propietario para clasificar outbound (separados por coma)",
    )
    parser.add_argument(
        "--imports-user-id",
        default="",
        help="Forzar chat_id/user_id unico para todos los imports (ej: 56935281354)",
    )
    parser.add_argument(
        "--imports-day-first",
        choices=["yes", "no"],
        default="yes",
        help="Interpreta fechas de export como DD/MM/AA (yes) o MM/DD/AA (no)",
    )
    parser.add_argument("--page-size", type=int, default=80, help="Tamano de pagina de la tabla")
    parser.add_argument("--output", default="chat_imports_dashboard.html", help="Archivo HTML de salida")
    return parser


def main() -> None:
    args = build_parser().parse_args()
    target_tz = parse_utc_offset(args.utc_offset.strip())
    owner_names = {part.strip().lower() for part in args.owner_names.split(",") if part.strip()}

    rows = load_imported_chat_rows(
        imports_dir=Path(args.imports_dir),
        target_tz=target_tz,
        forced_user_id=args.imports_user_id.strip(),
        day_first=args.imports_day_first.strip().lower() != "no",
    )
    for row in rows:
        author = str(row.get("author") or "").strip().lower()
        row["direction"] = "outbound" if owner_names and author in owner_names else "inbound"

    html = render_chat_imports_dashboard(
        rows=rows,
        imports_dir=str(Path(args.imports_dir).resolve()),
        generated_at_utc=datetime.now(timezone.utc).isoformat(),
        utc_offset=args.utc_offset.strip(),
        owner_names_label=args.owner_names.strip(),
        page_size=max(1, int(args.page_size or 80)),
    )

    output = Path(args.output)
    output.write_text(html, encoding="utf-8")
    print(f"HTML generado: {output}")
    print(f"Archivos/mensajes importados: {len(rows)}")


if __name__ == "__main__":
    main()
