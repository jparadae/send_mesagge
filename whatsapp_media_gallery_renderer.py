import html
import json
from typing import Any


def _h(value: Any) -> str:
    return html.escape("" if value is None else str(value))


def _js(value: Any) -> str:
    return json.dumps(value, ensure_ascii=False).replace("</", "<\\/")


def render_whatsapp_media_gallery(
    *,
    items: list[dict[str, Any]],
    generated_at_utc: str,
    source_dir: str,
    output_assets_dir: str,
    page_size: int,
) -> str:
    safe_page_size = max(1, int(page_size or 40))
    zip_count = len({str(item.get("source_zip") or "") for item in items if str(item.get("source_zip") or "").strip()})

    return f"""<!doctype html>
<html lang="es">
<head>
  <meta charset="utf-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1" />
  <title>whatsapp_media_gallery</title>
  <link rel="preconnect" href="https://fonts.googleapis.com">
  <link rel="preconnect" href="https://fonts.gstatic.com" crossorigin>
  <link href="https://fonts.googleapis.com/css2?family=Roboto:wght@400;500;700&display=swap" rel="stylesheet">
  <style>
    :root {{
      --bg: #f1f5f9;
      --surface: #ffffff;
      --fg: #0f172a;
      --muted: #64748b;
      --border: #e2e8f0;
      --shadow: 0 8px 24px rgba(15, 23, 42, 0.08);
      --btn: #1976d2;
    }}
    body {{
      margin: 0;
      background: var(--bg);
      color: var(--fg);
      font-family: "Roboto", "Segoe UI", sans-serif;
      padding: 18px;
    }}
    h1 {{
      margin: 0 0 8px 0;
      font-size: 1.4rem;
    }}
    .meta {{
      color: var(--muted);
      font-size: 0.9rem;
      line-height: 1.4;
      margin-bottom: 10px;
    }}
    .cards {{
      display: grid;
      grid-template-columns: repeat(auto-fit, minmax(220px, 1fr));
      gap: 10px;
      margin-bottom: 12px;
    }}
    .card {{
      background: var(--surface);
      border: 1px solid var(--border);
      border-radius: 12px;
      box-shadow: var(--shadow);
      padding: 10px 12px;
    }}
    .card .label {{
      display: block;
      text-transform: uppercase;
      letter-spacing: 0.03em;
      color: var(--muted);
      font-size: 0.78rem;
      margin-bottom: 6px;
      font-weight: 500;
    }}
    .card .value {{
      font-size: 1.05rem;
      font-weight: 600;
      word-break: break-word;
    }}
    .toolbar {{
      display: flex;
      gap: 8px;
      align-items: center;
      flex-wrap: wrap;
      background: var(--surface);
      border: 1px solid var(--border);
      border-radius: 12px;
      box-shadow: var(--shadow);
      padding: 10px 12px;
      margin-bottom: 12px;
      font-size: 0.84rem;
      color: var(--muted);
    }}
    .toolbar input, .toolbar select {{
      border: 1px solid #cbd5e1;
      border-radius: 8px;
      padding: 6px 8px;
      font-size: 0.82rem;
      min-width: 200px;
      background: #fff;
      color: #0f172a;
    }}
    .toolbar button {{
      border: 0;
      background: var(--btn);
      color: #fff;
      border-radius: 999px;
      padding: 5px 12px;
      font-size: 0.82rem;
      font-weight: 500;
      cursor: pointer;
      box-shadow: 0 2px 8px rgba(25, 118, 210, 0.35);
    }}
    .toolbar button:disabled {{
      opacity: 0.5;
      box-shadow: none;
      cursor: not-allowed;
    }}
    .grid {{
      display: grid;
      grid-template-columns: repeat(auto-fill, minmax(220px, 1fr));
      gap: 10px;
    }}
    .tile {{
      background: var(--surface);
      border: 1px solid var(--border);
      border-radius: 12px;
      box-shadow: var(--shadow);
      overflow: hidden;
      display: flex;
      flex-direction: column;
      min-height: 240px;
    }}
    .tile img {{
      width: 100%;
      height: 180px;
      object-fit: cover;
      background: #e2e8f0;
      cursor: zoom-in;
    }}
    .tile .cap {{
      padding: 8px;
      font-size: 0.76rem;
      line-height: 1.3;
    }}
    .tile .cap .name {{
      display: block;
      font-weight: 500;
      word-break: break-word;
      margin-bottom: 4px;
      color: #0f172a;
    }}
    .tile .cap .zip {{
      display: block;
      color: var(--muted);
      word-break: break-word;
    }}
    .empty {{
      background: var(--surface);
      border: 1px dashed var(--border);
      border-radius: 10px;
      padding: 14px;
      color: var(--muted);
    }}
    .lightbox {{
      position: fixed;
      inset: 0;
      background: rgba(15, 23, 42, 0.82);
      display: none;
      align-items: center;
      justify-content: center;
      padding: 14px;
      z-index: 9999;
    }}
    .lightbox.open {{
      display: flex;
    }}
    .lightbox img {{
      max-width: 96vw;
      max-height: 90vh;
      border-radius: 10px;
      box-shadow: 0 20px 60px rgba(0, 0, 0, 0.45);
    }}
  </style>
</head>
<body>
  <h1>Galeria de capturas WhatsApp</h1>
  <div class="meta">
    Generado (UTC): {_h(generated_at_utc)}<br/>
    Carpeta origen: {_h(source_dir)}<br/>
    Assets extraidos: {_h(output_assets_dir)}
  </div>

  <div class="cards">
    <div class="card">
      <span class="label">zip detectados</span>
      <span class="value">{zip_count}</span>
    </div>
    <div class="card">
      <span class="label">imagenes totales</span>
      <span class="value">{len(items)}</span>
    </div>
  </div>

  <div class="toolbar">
    <select id="zipFilter">
      <option value="">Todos los ZIP</option>
    </select>
    <input id="searchInput" type="text" placeholder="Buscar por nombre de imagen..." />
    <button id="prevBtn" type="button">Anterior</button>
    <button id="nextBtn" type="button">Siguiente</button>
    <span id="pageInfo">Pagina 1/1</span>
    <span id="countInfo">Registros: 0</span>
  </div>

  <div id="grid" class="grid"></div>
  <div id="emptyBox" class="empty" style="display:none;">No hay imagenes para el filtro actual.</div>

  <div id="lightbox" class="lightbox" role="dialog" aria-modal="true">
    <img id="lightboxImg" src="" alt="preview" />
  </div>

  <script>
    const items = {_js(items)};
    const pageSize = {safe_page_size};
    let page = 1;

    function esc(value) {{
      const text = value === null || value === undefined ? "" : String(value);
      return text
        .replaceAll("&", "&amp;")
        .replaceAll("<", "&lt;")
        .replaceAll(">", "&gt;")
        .replaceAll('"', "&quot;")
        .replaceAll("'", "&#39;");
    }}

    function unique(values) {{
      return [...new Set(values.filter((v) => String(v || "").trim()))].sort((a, b) => String(a).localeCompare(String(b)));
    }}

    function populateZipFilter() {{
      const zipFilter = document.getElementById("zipFilter");
      if (!zipFilter) return;
      unique(items.map((item) => item.source_zip)).forEach((zip) => {{
        const opt = document.createElement("option");
        opt.value = String(zip);
        opt.textContent = String(zip);
        zipFilter.appendChild(opt);
      }});
    }}

    function filteredItems() {{
      const zipFilter = document.getElementById("zipFilter");
      const searchInput = document.getElementById("searchInput");
      const zipVal = zipFilter ? String(zipFilter.value || "") : "";
      const searchVal = searchInput ? String(searchInput.value || "").trim().toLowerCase() : "";

      return items.filter((item) => {{
        if (zipVal && String(item.source_zip || "") !== zipVal) return false;
        if (!searchVal) return true;
        const bag = `${{String(item.file_name || "").toLowerCase()}} ${{String(item.source_zip || "").toLowerCase()}}`;
        return bag.includes(searchVal);
      }});
    }}

    function totalPages(rows) {{
      if (!rows.length) return 1;
      return Math.max(1, Math.ceil(rows.length / pageSize));
    }}

    function render() {{
      const grid = document.getElementById("grid");
      const emptyBox = document.getElementById("emptyBox");
      const prevBtn = document.getElementById("prevBtn");
      const nextBtn = document.getElementById("nextBtn");
      const pageInfo = document.getElementById("pageInfo");
      const countInfo = document.getElementById("countInfo");
      if (!grid || !emptyBox || !prevBtn || !nextBtn || !pageInfo || !countInfo) return;

      const rows = filteredItems();
      const pages = totalPages(rows);
      if (page < 1) page = 1;
      if (page > pages) page = pages;
      const start = (page - 1) * pageSize;
      const end = start + pageSize;
      const slice = rows.slice(start, end);

      if (!slice.length) {{
        grid.innerHTML = "";
        emptyBox.style.display = "block";
      }} else {{
        emptyBox.style.display = "none";
        grid.innerHTML = slice.map((item, idx) => (
          "<article class='tile'>"
          + `<img src="${{esc(item.image_rel_path || "")}}" alt="${{esc(item.file_name || "image")}}" data-src="${{esc(item.image_rel_path || "")}}" data-idx="${{idx}}" />`
          + "<div class='cap'>"
          + `<span class='name'>${{esc(item.file_name || "N/D")}}</span>`
          + `<span class='zip'>${{esc(item.source_zip || "N/D")}}</span>`
          + "</div>"
          + "</article>"
        )).join("");
      }}

      pageInfo.textContent = `Pagina ${{page}}/${{pages}}`;
      countInfo.textContent = `Registros: ${{rows.length}}`;
      prevBtn.disabled = page <= 1;
      nextBtn.disabled = page >= pages;
    }}

    document.getElementById("zipFilter")?.addEventListener("change", () => {{
      page = 1;
      render();
    }});
    document.getElementById("searchInput")?.addEventListener("input", () => {{
      page = 1;
      render();
    }});
    document.getElementById("prevBtn")?.addEventListener("click", () => {{
      if (page > 1) {{
        page -= 1;
        render();
      }}
    }});
    document.getElementById("nextBtn")?.addEventListener("click", () => {{
      const pages = totalPages(filteredItems());
      if (page < pages) {{
        page += 1;
        render();
      }}
    }});

    const lightbox = document.getElementById("lightbox");
    const lightboxImg = document.getElementById("lightboxImg");
    document.addEventListener("click", (ev) => {{
      const target = ev.target;
      if (target instanceof HTMLImageElement && target.dataset.src && lightbox && lightboxImg) {{
        lightboxImg.src = target.dataset.src;
        lightbox.classList.add("open");
        return;
      }}
      if (target === lightbox && lightbox) {{
        lightbox.classList.remove("open");
      }}
    }});

    document.addEventListener("keydown", (ev) => {{
      if (ev.key === "Escape" && lightbox) {{
        lightbox.classList.remove("open");
      }}
    }});

    populateZipFilter();
    render();
  </script>
</body>
</html>
"""
