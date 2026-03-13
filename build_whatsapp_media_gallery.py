import argparse
from datetime import datetime, timezone
from pathlib import Path

from whatsapp_media_gallery_data import collect_whatsapp_media
from whatsapp_media_gallery_renderer import render_whatsapp_media_gallery

def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Genera HTML galeria de imagenes desde ZIP de WhatsApp sin revisar carpetas una por una"
    )
    parser.add_argument("--source-dir", required=True, help="Carpeta con ZIP de WhatsApp")
    parser.add_argument("--output", default="whatsapp_media_gallery.html", help="Archivo HTML de salida")
    parser.add_argument(
        "--assets-dir",
        default="whatsapp_media_assets",
        help="Carpeta donde se extraen imagenes para la galeria",
    )
    parser.add_argument("--page-size", type=int, default=60, help="Cantidad de imagenes por pagina")
    return parser


def main() -> None:
    args = build_parser().parse_args()
    source_dir = Path(args.source_dir).resolve()
    output_html = Path(args.output).resolve()
    assets_dir = Path(args.assets_dir).resolve()
    output_html.parent.mkdir(parents=True, exist_ok=True)

    items = collect_whatsapp_media(
        source_dir=source_dir,
        assets_dir=assets_dir,
        output_base_dir=output_html.parent,
        clean_assets=True,
    )

    html = render_whatsapp_media_gallery(
        items=items,
        generated_at_utc=datetime.now(timezone.utc).isoformat(),
        source_dir=str(source_dir),
        output_assets_dir=str(assets_dir),
        page_size=max(1, int(args.page_size or 60)),
    )
    output_html.write_text(html, encoding="utf-8")
    print(f"HTML generado: {output_html}")
    print(f"Imagenes encontradas: {len(items)}")


if __name__ == "__main__":
    main()
