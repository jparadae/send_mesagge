import html
import json
from typing import Any


def _h(value: Any) -> str:
    return html.escape("" if value is None else str(value))


def _js(value: Any) -> str:
    return json.dumps(value, ensure_ascii=False).replace("</", "<\\/")


def render_open_session_chat_backup(
    *,
    chats: list[dict[str, Any]],
    generated_at_utc: str,
    metadata: dict[str, Any],
    page_size: int,
    today_only_default: bool,
) -> str:
    safe_page_size = max(1, int(page_size or 40))
    today_count = sum(1 for row in chats if bool(row.get("is_today")))
    details_count = sum(1 for row in chats if int(row.get("message_count") or 0) > 0)
    method_label = str(metadata.get("method") or "N/D")
    raw_snapshot = str(metadata.get("raw_snapshot_text") or "")
    raw_snapshot_json = _js(raw_snapshot)
    today_default = "true" if bool(today_only_default) else "false"

    return f"""<!doctype html>
<html lang="es">
<head>
  <meta charset="utf-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1" />
  <title>whatsapp_open_session_backup</title>
  <link rel="preconnect" href="https://fonts.googleapis.com">
  <link rel="preconnect" href="https://fonts.gstatic.com" crossorigin>
  <link href="https://fonts.googleapis.com/css2?family=Roboto:wght@400;500;700&display=swap" rel="stylesheet">
  <style>
    :root {{
      --bg: #eef3f8;
      --surface: #ffffff;
      --fg: #0f172a;
      --muted: #64748b;
      --border: #dde4ee;
      --chip-bg: #e3f2fd;
      --chip-fg: #0d47a1;
      --ok-bg: #e8f5e9;
      --ok-fg: #1b5e20;
      --shadow: 0 8px 24px rgba(15, 23, 42, 0.08);
    }}
    * {{ box-sizing: border-box; }}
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
      font-size: 0.88rem;
      line-height: 1.45;
      margin-bottom: 10px;
    }}
    .cards {{
      display: grid;
      grid-template-columns: repeat(auto-fit, minmax(160px, 1fr));
      gap: 8px;
      margin-bottom: 10px;
    }}
    .card {{
      background: var(--surface);
      border: 1px solid var(--border);
      border-radius: 10px;
      box-shadow: var(--shadow);
      padding: 8px 10px;
    }}
    .card .k {{
      color: var(--muted);
      text-transform: uppercase;
      letter-spacing: 0.03em;
      font-size: 0.72rem;
      display: block;
      margin-bottom: 3px;
    }}
    .card .v {{
      font-size: 1.03rem;
      font-weight: 700;
    }}
    .toolbar {{
      display: flex;
      gap: 8px;
      align-items: center;
      flex-wrap: wrap;
      background: var(--surface);
      border: 1px solid var(--border);
      border-radius: 10px;
      box-shadow: var(--shadow);
      padding: 8px 10px;
      margin-bottom: 10px;
      color: var(--muted);
      font-size: 0.82rem;
    }}
    .toolbar input[type="text"] {{
      border: 1px solid #cbd5e1;
      border-radius: 8px;
      padding: 6px 8px;
      min-width: 250px;
      font-size: 0.82rem;
    }}
    .toolbar button {{
      border: 0;
      background: #1976d2;
      color: #fff;
      border-radius: 999px;
      padding: 5px 12px;
      font-size: 0.8rem;
      font-weight: 500;
      cursor: pointer;
      box-shadow: 0 2px 8px rgba(25, 118, 210, 0.35);
    }}
    .toolbar button:disabled {{
      opacity: 0.5;
      box-shadow: none;
      cursor: not-allowed;
    }}
    .list {{
      display: grid;
      gap: 8px;
    }}
    .chat-item {{
      background: var(--surface);
      border: 1px solid var(--border);
      border-radius: 10px;
      box-shadow: var(--shadow);
      padding: 8px 10px;
    }}
    .chat-row {{
      display: grid;
      grid-template-columns: 1fr auto;
      gap: 6px 10px;
      align-items: center;
    }}
    .chat-name {{
      font-size: 1rem;
      font-weight: 700;
      word-break: break-word;
    }}
    .chat-time {{
      display: inline-block;
      font-size: 0.74rem;
      font-weight: 600;
      background: var(--chip-bg);
      color: var(--chip-fg);
      border-radius: 999px;
      padding: 2px 8px;
      white-space: nowrap;
    }}
    .chat-msg {{
      margin-top: 3px;
      color: #334155;
      font-size: 0.86rem;
      line-height: 1.28;
      word-break: break-word;
    }}
    .meta-line {{
      display: flex;
      gap: 6px;
      align-items: center;
      flex-wrap: wrap;
      margin-top: 5px;
    }}
    .chip {{
      display: inline-block;
      border-radius: 999px;
      padding: 1px 8px;
      font-size: 0.72rem;
      font-weight: 600;
      background: var(--chip-bg);
      color: var(--chip-fg);
    }}
    .chip.ok {{
      background: var(--ok-bg);
      color: var(--ok-fg);
    }}
    details {{
      margin-top: 6px;
    }}
    details > summary {{
      cursor: pointer;
      list-style: none;
      display: inline-block;
      padding: 2px 8px;
      border-radius: 999px;
      background: #e8eef7;
      color: #334155;
      font-size: 0.74rem;
      font-weight: 500;
    }}
    details > summary::-webkit-details-marker {{
      display: none;
    }}
    .msg-list {{
      margin-top: 6px;
      border: 1px solid #e2e8f0;
      border-radius: 8px;
      max-height: 240px;
      overflow: auto;
      background: #f8fafc;
    }}
    .msg-row {{
      font-size: 0.76rem;
      line-height: 1.3;
      padding: 5px 8px;
      border-top: 1px solid #e2e8f0;
      word-break: break-word;
    }}
    .msg-row:first-child {{
      border-top: 0;
    }}
    .msg-time {{
      color: #475569;
      margin-right: 6px;
      font-weight: 500;
    }}
    .msg-author {{
      color: #0f172a;
      font-weight: 600;
      margin-right: 6px;
    }}
    .msg-dir {{
      color: #475569;
      margin-right: 6px;
      font-size: 0.7rem;
      text-transform: uppercase;
    }}
    .empty {{
      background: var(--surface);
      border: 1px dashed var(--border);
      border-radius: 10px;
      padding: 14px;
      color: var(--muted);
    }}
    pre {{
      white-space: pre-wrap;
      word-break: break-word;
      background: #fff;
      border: 1px solid #dbe4ee;
      border-radius: 10px;
      padding: 10px;
      max-height: 240px;
      overflow: auto;
      font-size: 0.78rem;
    }}
  </style>
</head>
<body>
  <h1>Respaldo de chats desde sesion abierta</h1>
  <div class="meta">
    Generado (UTC): {_h(generated_at_utc)}<br/>
    Ventana fuente: {_h(metadata.get("window_title") or "N/D")}<br/>
    Metodo: {_h(method_label)}<br/>
    Capturas/Rondas: {_h(metadata.get("captures") or "N/D")}
  </div>

  <div class="cards">
    <div class="card"><span class="k">chats detectados</span><span class="v">{len(chats)}</span></div>
    <div class="card"><span class="k">chats del dia</span><span class="v">{today_count}</span></div>
    <div class="card"><span class="k">con detalle</span><span class="v">{details_count}</span></div>
  </div>

  <div class="toolbar">
    <label><input id="todayOnlyChk" type="checkbox" {"checked" if today_only_default else ""} /> Solo chats del dia</label>
    <label><input id="withDetailChk" type="checkbox" /> Solo con detalle</label>
    <input id="searchInput" type="text" placeholder="Buscar por nombre, ultimo mensaje o detalle..." />
    <button id="prevBtn" type="button">Anterior</button>
    <button id="nextBtn" type="button">Siguiente</button>
    <span id="pageInfo">Pagina 1/1</span>
    <span id="countInfo">Registros: 0</span>
  </div>

  <div id="list" class="list"></div>
  <div id="emptyBox" class="empty" style="display:none;">No se detectaron chats con el filtro actual.</div>

  <details style="margin-top:10px;">
    <summary style="cursor:pointer;color:#334155;font-size:0.9rem;">Ver snapshot textual bruto de la sesion</summary>
    <pre id="rawSnapshot"></pre>
  </details>

  <script>
    const rowsData = {_js(chats)};
    const rawSnapshotText = {raw_snapshot_json};
    const todayOnlyDefault = {today_default};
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

    function textBag(row) {{
      const msgs = Array.isArray(row.messages) ? row.messages.map((m) => [m.time_text, m.author, m.text, m.direction].join(" ")).join(" ") : "";
      return [
        row.chat_name,
        row.last_message,
        row.time_text,
        row.extra,
        row.detail_preview,
        msgs
      ].map((v) => String(v || "").toLowerCase()).join(" ");
    }}

    function filteredRows() {{
      const q = String(document.getElementById("searchInput")?.value || "").trim().toLowerCase();
      const todayOnly = !!document.getElementById("todayOnlyChk")?.checked;
      const withDetail = !!document.getElementById("withDetailChk")?.checked;
      let base = rowsData.filter((row) => !todayOnly || !!row.is_today);
      if (withDetail) {{
        base = base.filter((row) => Number(row.message_count || 0) > 0);
      }}
      if (!q) return base;
      return base.filter((row) => textBag(row).includes(q));
    }}

    function totalPages(rows) {{
      if (!rows.length) return 1;
      return Math.max(1, Math.ceil(rows.length / pageSize));
    }}

    function renderMessages(messages) {{
      const list = Array.isArray(messages) ? messages : [];
      if (!list.length) {{
        return "<div class='msg-row'>Sin detalle de conversacion para este chat.</div>";
      }}
      return list.map((msg) => (
        "<div class='msg-row'>"
        + `<span class='msg-time'>${{esc(msg.time_text || "")}}</span>`
        + `<span class='msg-author'>${{esc(msg.author || "")}}</span>`
        + `<span class='msg-dir'>${{esc(msg.direction || "")}}</span>`
        + `<span class='msg-text'>${{esc(msg.text || "")}}</span>`
        + "</div>"
      )).join("");
    }}

    function render() {{
      const listNode = document.getElementById("list");
      const emptyBox = document.getElementById("emptyBox");
      const prevBtn = document.getElementById("prevBtn");
      const nextBtn = document.getElementById("nextBtn");
      const pageInfo = document.getElementById("pageInfo");
      const countInfo = document.getElementById("countInfo");
      if (!listNode || !emptyBox || !prevBtn || !nextBtn || !pageInfo || !countInfo) return;

      const rows = filteredRows();
      const pages = totalPages(rows);
      if (page < 1) page = 1;
      if (page > pages) page = pages;
      const start = (page - 1) * pageSize;
      const slice = rows.slice(start, start + pageSize);

      if (!slice.length) {{
        listNode.innerHTML = "";
        emptyBox.style.display = "block";
      }} else {{
        emptyBox.style.display = "none";
        listNode.innerHTML = slice.map((row) => {{
          const detailCount = Number(row.message_count || 0);
          const detailLabel = detailCount > 0 ? `Detalle (${{detailCount}} mensajes)` : "Detalle (sin mensajes)";
          return (
            "<article class='chat-item'>"
            + "<div class='chat-row'>"
            + `<div class='chat-name'>${{esc(row.chat_name || "N/D")}}</div>`
            + `<div class='chat-time'>${{esc(row.time_text || "N/D")}}</div>`
            + "</div>"
            + `<div class='chat-msg'>${{esc(row.last_message || "")}}</div>`
            + "<div class='meta-line'>"
            + `<span class='chip'>${{esc(row.extra || "sin extra")}}</span>`
            + `<span class='chip ${{detailCount > 0 ? "ok" : ""}}'>detalle: ${{detailCount}}</span>`
            + "</div>"
            + "<details>"
            + `<summary>${{esc(detailLabel)}}</summary>`
            + `<div class='msg-list'>${{renderMessages(row.messages)}}</div>`
            + "</details>"
            + "</article>"
          );
        }}).join("");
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
    document.getElementById("todayOnlyChk")?.addEventListener("change", () => {{
      page = 1;
      render();
    }});
    document.getElementById("withDetailChk")?.addEventListener("change", () => {{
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

    const rawNode = document.getElementById("rawSnapshot");
    if (rawNode) {{
      rawNode.textContent = rawSnapshotText || "[sin snapshot textual]";
    }}
    const chk = document.getElementById("todayOnlyChk");
    if (chk) chk.checked = todayOnlyDefault;
    render();
  </script>
</body>
</html>
"""
