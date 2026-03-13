from pathlib import Path
import re
import zipfile


IMAGE_EXTENSIONS = {".jpg", ".jpeg", ".png", ".webp", ".gif", ".heic", ".heif"}


def _safe_slug(name: str) -> str:
    text = re.sub(r"[^0-9A-Za-z._-]+", "_", str(name or "")).strip("_.")
    return text or "item"


def _clean_assets_dir(assets_dir: Path) -> None:
    if not assets_dir.exists():
        return
    for path in sorted(assets_dir.rglob("*"), reverse=True):
        if path.is_file():
            path.unlink(missing_ok=True)
        elif path.is_dir():
            try:
                path.rmdir()
            except OSError:
                pass


def collect_whatsapp_media(
    *,
    source_dir: Path,
    assets_dir: Path,
    output_base_dir: Path,
    clean_assets: bool = True,
) -> list[dict]:
    if clean_assets:
        _clean_assets_dir(assets_dir)
    assets_dir.mkdir(parents=True, exist_ok=True)

    items: list[dict] = []
    zip_files = sorted(source_dir.rglob("*.zip")) if source_dir.exists() else []
    for zip_file in zip_files:
        zip_name_lower = zip_file.name.lower()
        if "whatsapp" not in zip_name_lower and "chat" not in zip_name_lower:
            continue

        zip_slug = _safe_slug(zip_file.stem)
        target_zip_dir = assets_dir / zip_slug
        target_zip_dir.mkdir(parents=True, exist_ok=True)

        try:
            with zipfile.ZipFile(zip_file, "r") as zf:
                counter = 1
                for member in zf.infolist():
                    if member.is_dir():
                        continue
                    member_name = Path(member.filename).name
                    suffix = Path(member_name).suffix.lower()
                    if suffix not in IMAGE_EXTENSIONS:
                        continue

                    output_name = f"{counter:05d}_{_safe_slug(member_name)}"
                    output_path = target_zip_dir / output_name
                    with output_path.open("wb") as file:
                        file.write(zf.read(member))

                    try:
                        rel_path = output_path.relative_to(output_base_dir)
                    except ValueError:
                        rel_path = output_path
                    items.append(
                        {
                            "source_zip": zip_file.name,
                            "file_name": member_name,
                            "image_rel_path": str(rel_path).replace("\\", "/"),
                        }
                    )
                    counter += 1
        except (OSError, zipfile.BadZipFile):
            continue

    return items
