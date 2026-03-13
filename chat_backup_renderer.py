import html
import json
from typing import Any

from chat_backup_data import ChatBackupSummary


def _html(value: Any) -> str:
    return html.escape("" if value is None else str(value))


def _json_script(value: Any) -> str:
    return json.dumps(value, ensure_ascii=False).replace("</", "<\\/")


def render_chat_backup_dashboard(
    *,
    summary: ChatBackupSummary,
    contacts: list[dict[str, Any]],
    events: list[dict[str, Any]],
    generated_at_utc: str,
    utc_offset: str,
    user_filter: str,
    page_size: int,
) -> str:
    safe_page_size = max(1, int(page_size or 20))
    contacts_json = _json_script(contacts)
    events_json = _json_script(events)
    user_filter_label = user_filter.strip() or "todos"

    return f"""<!doctype html>
<html lang="es">
<head>
  <meta charset="utf-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1" />
  <title>chat_backup_dashboard</title>
  <link rel="preconnect" href="https://fonts.googleapis.com">
  <link rel="preconnect" href="https://fonts.gstatic.com" crossorigin>
  <link href="https://fonts.googleapis.com/css2?family=Roboto:wght@400;500;700&display=swap" rel="stylesheet">
  <style>
    :root {{
      --bg: #f1f5f9;
      --surface: #ffffff;
      --fg: #1f2937;
      --muted: #64748b;
      --card-border: #e2e8f0;
      --header-bg: #1565c0;
      --header-fg: #ffffff;
      --row-alt: #f8fbff;
      --chip-bg: #e3f2fd;
      --chip-fg: #0d47a1;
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
      margin-bottom: 12px;
      line-height: 1.4;
      font-size: 0.92rem;
    }}
    .cards {{
      display: grid;
      grid-template-columns: repeat(auto-fit, minmax(220px, 1fr));
      gap: 10px;
      margin-bottom: 12px;
    }}
    .card {{
      background: var(--surface);
      border: 1px solid var(--card-border);
      border-radius: 12px;
      padding: 10px 12px;
      box-shadow: var(--shadow);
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
      font-size: 1.08rem;
      font-weight: 600;
      word-break: break-word;
    }}
    .panel {{
      margin-bottom: 12px;
      border: 1px solid var(--card-border);
      border-radius: 12px;
      background: var(--surface);
      overflow: hidden;
      box-shadow: var(--shadow);
    }}
    .panel h2 {{
      margin: 0;
      padding: 10px 12px;
      font-size: 1rem;
      border-bottom: 1px solid var(--card-border);
      background: #f7fbff;
    }}
    .toolbar {{
      display: flex;
      gap: 8px;
      align-items: center;
      flex-wrap: wrap;
      padding: 8px 12px;
      color: var(--muted);
      font-size: 0.84rem;
      border-bottom: 1px solid var(--card-border);
    }}
    .toolbar button {{
      border: 0;
      background: #1976d2;
      color: #ffffff;
      border-radius: 999px;
      padding: 5px 12px;
      cursor: pointer;
      font-size: 0.82rem;
      font-weight: 500;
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
      width: 100%;
      border-collapse: collapse;
      min-width: 1180px;
    }}
    th {{
      position: sticky;
      top: 0;
      background: var(--header-bg);
      color: var(--header-fg);
      text-align: left;
      font-weight: 600;
      padding: 8px 8px;
      font-size: 0.8rem;
      letter-spacing: 0.01em;
    }}
    td {{
      border-top: 1px solid var(--card-border);
      padding: 5px 8px;
      font-size: 0.8rem;
      line-height: 1.25;
      white-space: nowrap;
      vertical-align: middle;
    }}
    tbody tr:nth-child(even) {{
      background: var(--row-alt);
    }}
    #eventsTable td:nth-child(5) {{
      max-width: 150px;
      white-space: nowrap;
    }}
    #eventsTable td:nth-child(6) {{
      max-width: 260px;
      white-space: normal;
      word-break: break-word;
      display: -webkit-box;
      -webkit-line-clamp: 2;
      -webkit-box-orient: vertical;
      overflow: hidden;
    }}
    #eventsTable td:last-child {{
      white-space: normal;
      word-break: break-word;
      max-width: 170px;
      font-family: Consolas, monospace;
      font-size: 0.74rem;
    }}
    details {{
      display: inline-block;
      max-width: 170px;
    }}
    details > summary {{
      cursor: pointer;
      list-style: none;
      display: inline-block;
      padding: 1px 8px;
      border-radius: 999px;
      background: var(--chip-bg);
      color: var(--chip-fg);
      font-family: "Roboto", sans-serif;
      font-size: 0.72rem;
      font-weight: 500;
    }}
    details > summary::-webkit-details-marker {{
      display: none;
    }}
    .details-pre {{
      margin: 6px 0 0 0;
      white-space: pre-wrap;
      word-break: break-word;
      max-width: 380px;
      max-height: 180px;
      overflow: auto;
      padding: 6px;
      border-radius: 8px;
      background: #f7fafc;
      border: 1px solid #e5e7eb;
    }}
    .chip {{
      display: inline-block;
      padding: 1px 8px;
      border-radius: 999px;
      font-size: 0.72rem;
      font-weight: 500;
      line-height: 1.5;
      white-space: nowrap;
    }}
    .chip-inbound {{
      background: #e8f5e9;
      color: #1b5e20;
    }}
    .chip-outbound {{
      background: #e3f2fd;
      color: #0d47a1;
    }}
    .chip-status {{
      background: #fff3e0;
      color: #e65100;
    }}
    .chip-event {{
      background: #eceff1;
      color: #37474f;
    }}
  </style>
</head>
<body>
  <h1>Dashboard respaldo de chats (webhook)</h1>
  <div class="meta">
    Generado (UTC): {_html(generated_at_utc)}<br/>
    Hora mostrada con offset: {_html(utc_offset)}<br/>
    Filtro user_id: {_html(user_filter_label)}<br/>
    Origen: eventos capturados por webhook desde su activacion.
  </div>

  <div class="cards">
    <div class="card">
      <span class="label">numero respaldo</span>
      <span class="value">{_html(summary.backup_number)}</span>
    </div>
    <div class="card">
      <span class="label">contactos respaldo</span>
      <span class="value">{summary.contacts_count}</span>
    </div>
    <div class="card">
      <span class="label">mensajes respaldo</span>
      <span class="value">{summary.messages_count}</span>
    </div>
  </div>

  <div class="panel">
    <h2>Contactos respaldados</h2>
    <div class="table-wrap">
      <table id="contactsTable">
        <thead>
          <tr>
            <th>user_id</th>
            <th>profile_name</th>
            <th>mensajes</th>
            <th>last_seen_utc</th>
          </tr>
        </thead>
        <tbody id="contactsBody"></tbody>
      </table>
    </div>
  </div>

  <div class="panel">
    <h2>Mensajes respaldados</h2>
    <div class="toolbar">
      <button id="prevBtn" type="button">Anterior</button>
      <button id="nextBtn" type="button">Siguiente</button>
      <span id="pageInfo">Pagina 1/1</span>
      <span id="countInfo">Registros: 0</span>
    </div>
    <div class="table-wrap">
      <table id="eventsTable">
        <thead>
          <tr>
            <th>hora_evento</th>
            <th>user_id</th>
            <th>nombre_usuario</th>
            <th>direction</th>
            <th>event_name</th>
            <th>mensaje_o_status</th>
            <th>message_id</th>
            <th>ip_address</th>
            <th>details</th>
          </tr>
        </thead>
        <tbody id="eventsBody"></tbody>
      </table>
    </div>
  </div>

  <script>
    const contactsData = {contacts_json};
    const eventsData = {events_json};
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

    function renderContacts() {{
      const body = document.getElementById("contactsBody");
      if (!body) {{
        return;
      }}
      if (!Array.isArray(contactsData) || contactsData.length === 0) {{
        body.innerHTML = '<tr><td colspan="4">Sin contactos para el filtro indicado.</td></tr>';
        return;
      }}
      body.innerHTML = contactsData.map((row) => (
        "<tr>"
        + `<td>${{esc(row.user_id || "N/D")}}</td>`
        + `<td>${{esc(row.profile_name || "N/D")}}</td>`
        + `<td>${{esc(row.messages_count || 0)}}</td>`
        + `<td>${{esc(row.last_seen_utc || "N/D")}}</td>`
        + "</tr>"
      )).join("");
    }}

    function totalPages() {{
      if (!eventsData.length) {{
        return 1;
      }}
      return Math.max(1, Math.ceil(eventsData.length / pageSize));
    }}

    function renderEvents() {{
      const body = document.getElementById("eventsBody");
      const pageInfo = document.getElementById("pageInfo");
      const countInfo = document.getElementById("countInfo");
      const prevBtn = document.getElementById("prevBtn");
      const nextBtn = document.getElementById("nextBtn");
      if (!body || !pageInfo || !countInfo || !prevBtn || !nextBtn) {{
        return;
      }}

      const pages = totalPages();
      if (page < 1) {{
        page = 1;
      }}
      if (page > pages) {{
        page = pages;
      }}

      if (!eventsData.length) {{
        body.innerHTML = '<tr><td colspan="9">Sin mensajes para el filtro indicado.</td></tr>';
        pageInfo.textContent = "Pagina 1/1";
        countInfo.textContent = "Registros: 0";
        prevBtn.disabled = true;
        nextBtn.disabled = true;
        return;
      }}

      const start = (page - 1) * pageSize;
      const end = start + pageSize;
      const rows = eventsData.slice(start, end);

      body.innerHTML = rows.map((row) => (
        (() => {{
          const detailsSafe = esc(row.details_json || "{{}}");
          const direction = String(row.direction || "").toLowerCase();
          const directionClass = direction === "inbound" ? "chip-inbound" : direction === "outbound" ? "chip-outbound" : "chip-status";
          return (
        "<tr>"
        + `<td>${{esc(row.created_at_local || "N/D")}}</td>`
        + `<td>${{esc(row.user_id || "N/D")}}</td>`
        + `<td>${{esc(row.profile_name || "N/D")}}</td>`
        + `<td><span class="chip ${{directionClass}}">${{esc(row.direction || "N/D")}}</span></td>`
        + `<td><span class="chip chip-event">${{esc(row.event_name || "N/D")}}</span></td>`
        + `<td>${{esc(row.message_text || "N/D")}}</td>`
        + `<td>${{esc(row.message_id || "N/D")}}</td>`
        + `<td>${{esc(row.ip_address || "N/D")}}</td>`
        + `<td><details><summary>ver</summary><pre class="details-pre">${{detailsSafe}}</pre></details></td>`
        + "</tr>"
          );
        }})()
      )).join("");

      pageInfo.textContent = `Pagina ${{page}}/${{pages}}`;
      countInfo.textContent = `Registros: ${{eventsData.length}}`;
      prevBtn.disabled = page <= 1;
      nextBtn.disabled = page >= pages;
    }}

    document.getElementById("prevBtn")?.addEventListener("click", () => {{
      if (page > 1) {{
        page -= 1;
        renderEvents();
      }}
    }});
    document.getElementById("nextBtn")?.addEventListener("click", () => {{
      const pages = totalPages();
      if (page < pages) {{
        page += 1;
        renderEvents();
      }}
    }});

    renderContacts();
    renderEvents();
  </script>
</body>
</html>
"""
