import html
import json
from typing import Any


def _h(value: Any) -> str:
    return html.escape("" if value is None else str(value))


def _js(value: Any) -> str:
    return json.dumps(value, ensure_ascii=False).replace("</", "<\\/")


def render_chat_imports_dashboard(
    *,
    rows: list[dict[str, Any]],
    imports_dir: str,
    generated_at_utc: str,
    utc_offset: str,
    owner_names_label: str,
    page_size: int,
) -> str:
    safe_page_size = max(1, int(page_size or 50))
    files_count = len({str(row.get("source_file") or "") for row in rows if str(row.get("source_file") or "").strip()})
    chats_count = len({str(row.get("user_id") or "") for row in rows if str(row.get("user_id") or "").strip()})

    return f"""<!doctype html>
<html lang="es">
<head>
  <meta charset="utf-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1" />
  <title>chat_imports_dashboard</title>
  <link rel="preconnect" href="https://fonts.googleapis.com">
  <link rel="preconnect" href="https://fonts.gstatic.com" crossorigin>
  <link href="https://fonts.googleapis.com/css2?family=Roboto:wght@400;500;700&display=swap" rel="stylesheet">
  <style>
    :root {{
      --bg: #f1f5f9;
      --surface: #ffffff;
      --fg: #1f2937;
      --muted: #64748b;
      --border: #e2e8f0;
      --header-bg: #1565c0;
      --header-fg: #ffffff;
      --chip-bg: #e3f2fd;
      --chip-fg: #0d47a1;
      --row-alt: #f8fbff;
      --shadow: 0 8px 24px rgba(15, 23, 42, 0.08);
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
      font-size: 1.42rem;
      font-weight: 700;
    }}
    .meta {{
      color: var(--muted);
      line-height: 1.4;
      font-size: 0.9rem;
      margin-bottom: 10px;
    }}
    .cards {{
      display: grid;
      grid-template-columns: repeat(auto-fit, minmax(210px, 1fr));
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
      text-transform: uppercase;
      letter-spacing: 0.03em;
      color: var(--muted);
      font-size: 0.78rem;
      display: block;
      margin-bottom: 6px;
      font-weight: 500;
    }}
    .card .value {{
      font-size: 1.08rem;
      font-weight: 600;
      word-break: break-word;
    }}
    .panel {{
      background: var(--surface);
      border: 1px solid var(--border);
      border-radius: 12px;
      box-shadow: var(--shadow);
      overflow: hidden;
    }}
    .toolbar {{
      display: flex;
      gap: 8px;
      align-items: center;
      flex-wrap: wrap;
      padding: 10px 12px;
      border-bottom: 1px solid var(--border);
      font-size: 0.84rem;
      color: var(--muted);
    }}
    .toolbar select, .toolbar input {{
      border: 1px solid #cbd5e1;
      border-radius: 8px;
      padding: 6px 8px;
      font-size: 0.82rem;
      min-width: 180px;
      background: #fff;
      color: #0f172a;
    }}
    .toolbar button {{
      border: 0;
      border-radius: 999px;
      padding: 5px 12px;
      font-size: 0.82rem;
      font-weight: 500;
      background: #1976d2;
      color: #fff;
      cursor: pointer;
      box-shadow: 0 2px 8px rgba(25, 118, 210, 0.35);
    }}
    .toolbar button:disabled {{
      opacity: 0.5;
      cursor: not-allowed;
      box-shadow: none;
    }}
    .table-wrap {{
      overflow-x: auto;
    }}
    table {{
      border-collapse: collapse;
      width: 100%;
      min-width: 1280px;
    }}
    th {{
      position: sticky;
      top: 0;
      text-align: left;
      background: var(--header-bg);
      color: var(--header-fg);
      font-weight: 600;
      padding: 8px;
      font-size: 0.8rem;
    }}
    td {{
      border-top: 1px solid var(--border);
      padding: 5px 8px;
      font-size: 0.8rem;
      white-space: nowrap;
      line-height: 1.24;
      vertical-align: middle;
    }}
    tbody tr:nth-child(even) {{
      background: var(--row-alt);
    }}
    .chip {{
      display: inline-block;
      padding: 1px 8px;
      border-radius: 999px;
      background: var(--chip-bg);
      color: var(--chip-fg);
      font-size: 0.72rem;
      font-weight: 500;
    }}
    .msg-col {{
      max-width: 320px;
      white-space: normal;
      word-break: break-word;
      display: -webkit-box;
      -webkit-line-clamp: 2;
      -webkit-box-orient: vertical;
      overflow: hidden;
    }}
    .path-col {{
      max-width: 240px;
      white-space: normal;
      word-break: break-word;
      font-size: 0.74rem;
      color: #334155;
    }}
    .empty {{
      padding: 14px;
      color: var(--muted);
    }}
  </style>
</head>
<body>
  <h1>Respaldo imports WhatsApp (TXT)</h1>
  <div class="meta">
    Generado (UTC): {_h(generated_at_utc)}<br/>
    Hora mostrada con offset: {_h(utc_offset)}<br/>
    Carpeta imports: {_h(imports_dir)}<br/>
    Propietario(s) para salida: {_h(owner_names_label or "N/D")}
  </div>

  <div class="cards">
    <div class="card">
      <span class="label">archivos importados</span>
      <span class="value">{files_count}</span>
    </div>
    <div class="card">
      <span class="label">chats detectados</span>
      <span class="value">{chats_count}</span>
    </div>
    <div class="card">
      <span class="label">mensajes importados</span>
      <span class="value">{len(rows)}</span>
    </div>
  </div>

  <div class="panel">
    <div class="toolbar">
      <select id="sourceFilter">
        <option value="">Todos los archivos</option>
      </select>
      <select id="chatFilter">
        <option value="">Todos los chats</option>
      </select>
      <input id="searchInput" type="text" placeholder="Buscar texto/autor..." />
      <button id="prevBtn" type="button">Anterior</button>
      <button id="nextBtn" type="button">Siguiente</button>
      <span id="pageInfo">Pagina 1/1</span>
      <span id="countInfo">Registros: 0</span>
    </div>
    <div class="table-wrap">
      <table>
        <thead>
          <tr>
            <th>hora_evento</th>
            <th>chat_id</th>
            <th>autor</th>
            <th>direccion</th>
            <th>mensaje</th>
            <th>archivo</th>
            <th>ruta_origen</th>
          </tr>
        </thead>
        <tbody id="rowsBody"></tbody>
      </table>
      <div id="emptyBox" class="empty" style="display:none;">No hay mensajes importados para el filtro actual.</div>
    </div>
  </div>

  <script>
    const rowsData = {_js(rows)};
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

    function byUnique(values) {{
      return [...new Set(values.filter((v) => String(v || "").trim()))].sort((a, b) => String(a).localeCompare(String(b)));
    }}

    function populateFilters() {{
      const sourceFilter = document.getElementById("sourceFilter");
      const chatFilter = document.getElementById("chatFilter");
      if (!sourceFilter || !chatFilter) {{
        return;
      }}
      const sourceValues = byUnique(rowsData.map((row) => row.source_file));
      const chatValues = byUnique(rowsData.map((row) => row.user_id));
      sourceValues.forEach((item) => {{
        const opt = document.createElement("option");
        opt.value = String(item);
        opt.textContent = String(item);
        sourceFilter.appendChild(opt);
      }});
      chatValues.forEach((item) => {{
        const opt = document.createElement("option");
        opt.value = String(item);
        opt.textContent = String(item);
        chatFilter.appendChild(opt);
      }});
    }}

    function getFilteredRows() {{
      const sourceFilter = document.getElementById("sourceFilter");
      const chatFilter = document.getElementById("chatFilter");
      const searchInput = document.getElementById("searchInput");
      const sourceValue = sourceFilter ? String(sourceFilter.value || "") : "";
      const chatValue = chatFilter ? String(chatFilter.value || "") : "";
      const searchValue = searchInput ? String(searchInput.value || "").trim().toLowerCase() : "";

      return rowsData.filter((row) => {{
        if (sourceValue && String(row.source_file || "") !== sourceValue) {{
          return false;
        }}
        if (chatValue && String(row.user_id || "") !== chatValue) {{
          return false;
        }}
        if (!searchValue) {{
          return true;
        }}
        const bag = [
          row.message_text,
          row.author,
          row.source_file,
          row.user_id,
        ]
          .map((v) => String(v || "").toLowerCase())
          .join(" ");
        return bag.includes(searchValue);
      }});
    }}

    function totalPages(rows) {{
      if (!rows.length) {{
        return 1;
      }}
      return Math.max(1, Math.ceil(rows.length / pageSize));
    }}

    function renderRows() {{
      const body = document.getElementById("rowsBody");
      const emptyBox = document.getElementById("emptyBox");
      const prevBtn = document.getElementById("prevBtn");
      const nextBtn = document.getElementById("nextBtn");
      const pageInfo = document.getElementById("pageInfo");
      const countInfo = document.getElementById("countInfo");
      if (!body || !emptyBox || !prevBtn || !nextBtn || !pageInfo || !countInfo) {{
        return;
      }}

      const filtered = getFilteredRows();
      const pages = totalPages(filtered);
      if (page < 1) {{
        page = 1;
      }}
      if (page > pages) {{
        page = pages;
      }}
      const start = (page - 1) * pageSize;
      const end = start + pageSize;
      const slice = filtered.slice(start, end);

      if (!slice.length) {{
        body.innerHTML = "";
        emptyBox.style.display = "block";
      }} else {{
        emptyBox.style.display = "none";
        body.innerHTML = slice.map((row) => (
          "<tr>"
          + `<td>${{esc(row.created_at_local || "N/D")}}</td>`
          + `<td>${{esc(row.user_id || "N/D")}}</td>`
          + `<td>${{esc(row.author || "N/D")}}</td>`
          + `<td><span class="chip">${{esc(row.direction || "N/D")}}</span></td>`
          + `<td class="msg-col">${{esc(row.message_text || "N/D")}}</td>`
          + `<td>${{esc(row.source_file || "N/D")}}</td>`
          + `<td class="path-col">${{esc(row.source_path || "N/D")}}</td>`
          + "</tr>"
        )).join("");
      }}

      pageInfo.textContent = `Pagina ${{page}}/${{pages}}`;
      countInfo.textContent = `Registros: ${{filtered.length}}`;
      prevBtn.disabled = page <= 1;
      nextBtn.disabled = page >= pages;
    }}

    document.getElementById("sourceFilter")?.addEventListener("change", () => {{
      page = 1;
      renderRows();
    }});
    document.getElementById("chatFilter")?.addEventListener("change", () => {{
      page = 1;
      renderRows();
    }});
    document.getElementById("searchInput")?.addEventListener("input", () => {{
      page = 1;
      renderRows();
    }});
    document.getElementById("prevBtn")?.addEventListener("click", () => {{
      if (page > 1) {{
        page -= 1;
        renderRows();
      }}
    }});
    document.getElementById("nextBtn")?.addEventListener("click", () => {{
      const pages = totalPages(getFilteredRows());
      if (page < pages) {{
        page += 1;
        renderRows();
      }}
    }});

    populateFilters();
    renderRows();
  </script>
</body>
</html>
"""
