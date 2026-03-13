import html
import json
from typing import Any


def _h(value: Any) -> str:
    return html.escape("" if value is None else str(value))


def _js(value: Any) -> str:
    return json.dumps(value, ensure_ascii=False).replace("</", "<\\/")


def render_whatsapp_web_chatlist(
    *,
    chats: list[dict[str, Any]],
    generated_at_utc: str,
    page_size: int,
    source_note: str,
) -> str:
    safe_page_size = max(1, int(page_size or 50))
    return f"""<!doctype html>
<html lang="es">
<head>
  <meta charset="utf-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1" />
  <title>whatsapp_web_chatlist</title>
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
      --head: #1565c0;
      --head-fg: #ffffff;
      --row-alt: #f8fbff;
      --shadow: 0 8px 24px rgba(15, 23, 42, 0.08);
    }}
    body {{
      margin: 0;
      padding: 16px;
      background: var(--bg);
      color: var(--fg);
      font-family: "Roboto", "Segoe UI", sans-serif;
    }}
    h1 {{
      margin: 0 0 8px 0;
      font-size: 1.34rem;
    }}
    .meta {{
      color: var(--muted);
      font-size: 0.9rem;
      line-height: 1.45;
      margin-bottom: 10px;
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
      margin-bottom: 10px;
      color: var(--muted);
      font-size: 0.84rem;
    }}
    .toolbar input {{
      border: 1px solid #cbd5e1;
      border-radius: 8px;
      padding: 6px 8px;
      font-size: 0.82rem;
      min-width: 240px;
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
      box-shadow: none;
      cursor: not-allowed;
    }}
    .table-wrap {{
      overflow-x: auto;
      background: var(--surface);
      border: 1px solid var(--border);
      border-radius: 12px;
      box-shadow: var(--shadow);
    }}
    table {{
      border-collapse: collapse;
      width: 100%;
      min-width: 980px;
    }}
    th {{
      position: sticky;
      top: 0;
      text-align: left;
      background: var(--head);
      color: var(--head-fg);
      font-weight: 600;
      padding: 8px;
      font-size: 0.8rem;
    }}
    td {{
      border-top: 1px solid var(--border);
      padding: 6px 8px;
      font-size: 0.82rem;
      line-height: 1.24;
      vertical-align: middle;
      white-space: nowrap;
    }}
    tbody tr:nth-child(even) {{
      background: var(--row-alt);
    }}
    td:nth-child(2) {{
      font-weight: 600;
      max-width: 260px;
      white-space: normal;
      word-break: break-word;
    }}
    td:nth-child(4) {{
      max-width: 360px;
      white-space: normal;
      word-break: break-word;
    }}
    .chip {{
      display: inline-block;
      padding: 1px 8px;
      border-radius: 999px;
      background: #e3f2fd;
      color: #0d47a1;
      font-size: 0.72rem;
      font-weight: 500;
    }}
    .empty {{
      padding: 14px;
      color: var(--muted);
    }}
  </style>
</head>
<body>
  <h1>Chats visibles en WhatsApp Web</h1>
  <div class="meta">
    Generado (UTC): {_h(generated_at_utc)}<br/>
    Fuente: {_h(source_note)}<br/>
    Chats detectados: {len(chats)}
  </div>

  <div class="toolbar">
    <input id="searchInput" type="text" placeholder="Buscar por nombre o mensaje..." />
    <button id="prevBtn" type="button">Anterior</button>
    <button id="nextBtn" type="button">Siguiente</button>
    <span id="pageInfo">Pagina 1/1</span>
    <span id="countInfo">Registros: 0</span>
  </div>

  <div class="table-wrap">
    <table>
      <thead>
        <tr>
          <th>#</th>
          <th>nombre_chat</th>
          <th>hora</th>
          <th>ultimo_mensaje</th>
          <th>detalle_extra</th>
        </tr>
      </thead>
      <tbody id="rowsBody"></tbody>
    </table>
    <div id="emptyBox" class="empty" style="display:none;">No hay chats para el filtro actual.</div>
  </div>

  <script>
    const rowsData = {_js(chats)};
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

    function filteredRows() {{
      const input = document.getElementById("searchInput");
      const q = input ? String(input.value || "").trim().toLowerCase() : "";
      if (!q) return rowsData;
      return rowsData.filter((row) => {{
        const bag = [
          row.chat_name,
          row.last_message,
          row.extra,
          row.time_text,
        ].map((v) => String(v || "").toLowerCase()).join(" ");
        return bag.includes(q);
      }});
    }}

    function totalPages(rows) {{
      if (!rows.length) return 1;
      return Math.max(1, Math.ceil(rows.length / pageSize));
    }}

    function render() {{
      const body = document.getElementById("rowsBody");
      const emptyBox = document.getElementById("emptyBox");
      const prevBtn = document.getElementById("prevBtn");
      const nextBtn = document.getElementById("nextBtn");
      const pageInfo = document.getElementById("pageInfo");
      const countInfo = document.getElementById("countInfo");
      if (!body || !emptyBox || !prevBtn || !nextBtn || !pageInfo || !countInfo) return;

      const rows = filteredRows();
      const pages = totalPages(rows);
      if (page < 1) page = 1;
      if (page > pages) page = pages;
      const start = (page - 1) * pageSize;
      const end = start + pageSize;
      const slice = rows.slice(start, end);

      if (!slice.length) {{
        body.innerHTML = "";
        emptyBox.style.display = "block";
      }} else {{
        emptyBox.style.display = "none";
        body.innerHTML = slice.map((row) => (
          "<tr>"
          + `<td>${{esc(row.index || "")}}</td>`
          + `<td>${{esc(row.chat_name || "N/D")}}</td>`
          + `<td><span class="chip">${{esc(row.time_text || "N/D")}}</span></td>`
          + `<td>${{esc(row.last_message || "N/D")}}</td>`
          + `<td>${{esc(row.extra || "")}}</td>`
          + "</tr>"
        )).join("");
      }}

      pageInfo.textContent = `Pagina ${{page}}/${{pages}}`;
      countInfo.textContent = `Registros: ${{rows.length}}`;
      prevBtn.disabled = page <= 1;
      nextBtn.disabled = page >= pages;
    }}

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
      const pages = totalPages(filteredRows());
      if (page < pages) {{
        page += 1;
        render();
      }}
    }});

    render();
  </script>
</body>
</html>
"""
