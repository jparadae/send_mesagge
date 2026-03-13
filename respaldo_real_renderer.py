from __future__ import annotations

import html
import json
from typing import Any

from respaldo_real_data import RespaldoRealSummary


def _h(value: Any) -> str:
    return html.escape("" if value is None else str(value))


def _js(value: Any) -> str:
    return json.dumps(value, ensure_ascii=False).replace("</", "<\\/")


def render_respaldo_real(
    *,
    summary: RespaldoRealSummary,
    contacts: list[dict[str, Any]],
    events: list[dict[str, Any]],
    generated_at_utc: str,
    utc_offset: str,
    local_day_text: str,
    user_filter: str,
    page_size: int,
    auto_refresh_seconds: int,
    endpoint_url: str,
) -> str:
    safe_page_size = max(1, int(page_size or 40))
    refresh_seconds = max(0, int(auto_refresh_seconds or 0))
    filter_label = user_filter.strip() or "todos"

    return f"""<!doctype html>
<html lang="es">
<head>
  <meta charset="utf-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1" />
  <title>respaldo_real</title>
  <link rel="preconnect" href="https://fonts.googleapis.com">
  <link rel="preconnect" href="https://fonts.gstatic.com" crossorigin>
  <link href="https://fonts.googleapis.com/css2?family=Roboto:wght@400;500;700&display=swap" rel="stylesheet">
  <style>
    :root {{
      --bg: #eef3f8;
      --surface: #ffffff;
      --fg: #0f172a;
      --muted: #64748b;
      --border: #dbe4ef;
      --header: #1565c0;
      --header-fg: #ffffff;
      --chip-in: #e8f5e9;
      --chip-in-fg: #1b5e20;
      --chip-out: #e3f2fd;
      --chip-out-fg: #0d47a1;
      --chip-status: #fff3e0;
      --chip-status-fg: #e65100;
      --shadow: 0 8px 24px rgba(15, 23, 42, 0.09);
    }}
    * {{ box-sizing: border-box; }}
    body {{
      margin: 0;
      padding: 16px;
      font-family: "Roboto", "Segoe UI", sans-serif;
      color: var(--fg);
      background: var(--bg);
    }}
    h1 {{
      margin: 0 0 8px 0;
      font-size: 1.35rem;
    }}
    .meta {{
      color: var(--muted);
      font-size: 0.9rem;
      line-height: 1.45;
      margin-bottom: 10px;
    }}
    .cards {{
      display: grid;
      grid-template-columns: repeat(auto-fit, minmax(170px, 1fr));
      gap: 8px;
      margin-bottom: 10px;
    }}
    .card {{
      background: var(--surface);
      border: 1px solid var(--border);
      border-radius: 12px;
      box-shadow: var(--shadow);
      padding: 9px 10px;
    }}
    .card .label {{
      display: block;
      color: var(--muted);
      text-transform: uppercase;
      letter-spacing: 0.03em;
      font-size: 0.73rem;
      margin-bottom: 4px;
      font-weight: 500;
    }}
    .card .value {{
      font-size: 1.05rem;
      font-weight: 700;
    }}
    .panel {{
      background: var(--surface);
      border: 1px solid var(--border);
      border-radius: 12px;
      box-shadow: var(--shadow);
      margin-bottom: 10px;
      overflow: hidden;
    }}
    .panel h2 {{
      margin: 0;
      padding: 9px 10px;
      font-size: 1rem;
      border-bottom: 1px solid var(--border);
      background: #f7fbff;
    }}
    .toolbar {{
      display: flex;
      gap: 8px;
      align-items: center;
      flex-wrap: wrap;
      padding: 8px 10px;
      border-bottom: 1px solid var(--border);
      color: var(--muted);
      font-size: 0.82rem;
    }}
    .toolbar input {{
      border: 1px solid #cbd5e1;
      border-radius: 8px;
      padding: 5px 8px;
      font-size: 0.82rem;
      min-width: 220px;
    }}
    .toolbar button {{
      border: 0;
      border-radius: 999px;
      background: #1976d2;
      color: #fff;
      font-size: 0.8rem;
      font-weight: 500;
      padding: 5px 12px;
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
    }}
    table {{
      width: 100%;
      border-collapse: collapse;
      min-width: 1020px;
    }}
    th {{
      background: var(--header);
      color: var(--header-fg);
      text-align: left;
      font-size: 0.78rem;
      padding: 7px 8px;
      font-weight: 600;
      position: sticky;
      top: 0;
      z-index: 1;
      white-space: nowrap;
    }}
    td {{
      border-top: 1px solid var(--border);
      font-size: 0.78rem;
      padding: 4px 8px;
      line-height: 1.25;
      vertical-align: middle;
      white-space: nowrap;
    }}
    tbody tr:nth-child(even) {{
      background: #f8fbff;
    }}
    td.msg {{
      max-width: 300px;
      white-space: normal;
      word-break: break-word;
      display: -webkit-box;
      -webkit-line-clamp: 2;
      -webkit-box-orient: vertical;
      overflow: hidden;
    }}
    td.det {{
      max-width: 160px;
      white-space: normal;
    }}
    details > summary {{
      cursor: pointer;
      list-style: none;
      display: inline-block;
      padding: 1px 8px;
      border-radius: 999px;
      background: #e8eef7;
      color: #334155;
      font-size: 0.72rem;
      font-weight: 500;
    }}
    details > summary::-webkit-details-marker {{
      display: none;
    }}
    pre {{
      margin: 6px 0 0 0;
      max-width: 420px;
      max-height: 200px;
      overflow: auto;
      padding: 6px;
      border-radius: 8px;
      border: 1px solid #e2e8f0;
      background: #f8fafc;
      font-family: Consolas, monospace;
      font-size: 0.72rem;
      white-space: pre-wrap;
      word-break: break-word;
    }}
    .chip {{
      display: inline-block;
      padding: 1px 8px;
      border-radius: 999px;
      font-size: 0.72rem;
      font-weight: 600;
      white-space: nowrap;
    }}
    .chip.inbound {{
      background: var(--chip-in);
      color: var(--chip-in-fg);
    }}
    .chip.outbound {{
      background: var(--chip-out);
      color: var(--chip-out-fg);
    }}
    .chip.status {{
      background: var(--chip-status);
      color: var(--chip-status-fg);
    }}
    .chip.event {{
      background: #e8eef7;
      color: #334155;
      font-weight: 500;
    }}
    .small {{
      font-size: 0.75rem;
      color: var(--muted);
    }}
  </style>
</head>
<body>
  <h1>respaldo_real (webhook)</h1>
  <div class="meta">
    Generado (UTC): {_h(generated_at_utc)}<br/>
    Hora mostrada con offset: {_h(utc_offset)}<br/>
    Dia local filtrado: {_h(local_day_text)}<br/>
    Filtro user_id: {_h(filter_label)}<br/>
    Origen: solo eventos reales recibidos por webhook/API (sin OCR).<br/>
    Endpoint listener: {_h(endpoint_url)}
  </div>

  <div class="cards">
    <div class="card">
      <span class="label">numero respaldo</span>
      <span class="value" id="summaryNumero">{_h(summary.numero_respaldo)}</span>
    </div>
    <div class="card">
      <span class="label">contactos respaldo</span>
      <span class="value" id="summaryContactos">{summary.contactos_respaldo}</span>
    </div>
    <div class="card">
      <span class="label">mensajes respaldo</span>
      <span class="value" id="summaryMensajes">{summary.mensajes_respaldo}</span>
    </div>
    <div class="card">
      <span class="label">inbound</span>
      <span class="value" id="summaryInbound">{summary.respuestas_inbound}</span>
    </div>
    <div class="card">
      <span class="label">outbound</span>
      <span class="value" id="summaryOutbound">{summary.envios_outbound}</span>
    </div>
    <div class="card">
      <span class="label">status</span>
      <span class="value" id="summaryStatus">{summary.estados_status}</span>
    </div>
  </div>

  <div class="panel">
    <h2>Contactos respaldados</h2>
    <div class="table-wrap">
      <table>
        <thead>
          <tr>
            <th>user_id</th>
            <th>nombre_usuario</th>
            <th>mensajes</th>
            <th>ultimo_evento_utc</th>
            <th>ultimo_mensaje</th>
          </tr>
        </thead>
        <tbody id="contactsBody"></tbody>
      </table>
    </div>
  </div>

  <div class="panel">
    <h2>Mensajes respaldados</h2>
    <div class="toolbar">
      <input id="searchInput" type="text" placeholder="Buscar por user, nombre, mensaje, event..." />
      <button id="prevBtn" type="button">Anterior</button>
      <button id="nextBtn" type="button">Siguiente</button>
      <span id="pageInfo">Pagina 1/1</span>
      <span id="countInfo">Registros: 0</span>
      <span class="small" id="refreshInfo"></span>
    </div>
    <div class="table-wrap">
      <table>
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
    const endpointUrl = {_js(endpoint_url)};
    let contactsData = {_js(contacts)};
    let eventsData = {_js(events)};
    let refreshFailures = 0;
    const pageSize = {safe_page_size};
    const autoRefreshSeconds = {refresh_seconds};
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
      if (!body) return;
      if (!contactsData.length) {{
        body.innerHTML = '<tr><td colspan="5">Sin contactos para el filtro actual.</td></tr>';
        return;
      }}
      body.innerHTML = contactsData.map((row) => (
        "<tr>"
        + `<td>${{esc(row.user_id || "N/D")}}</td>`
        + `<td>${{esc(row.profile_name || "N/D")}}</td>`
        + `<td>${{esc(row.messages_count || 0)}}</td>`
        + `<td>${{esc(row.last_event_utc || "N/D")}}</td>`
        + `<td class="msg">${{esc(row.last_message_preview || "")}}</td>`
        + "</tr>"
      )).join("");
    }}

    function filteredEvents() {{
      const q = String(document.getElementById("searchInput")?.value || "").trim().toLowerCase();
      if (!q) return eventsData;
      return eventsData.filter((row) => {{
        const bag = [
          row.created_at_local,
          row.user_id,
          row.profile_name,
          row.direction,
          row.event_name,
          row.message_text,
          row.message_id,
          row.ip_address
        ].map((v) => String(v || "").toLowerCase()).join(" ");
        return bag.includes(q);
      }});
    }}

    function totalPages(rows) {{
      if (!rows.length) return 1;
      return Math.max(1, Math.ceil(rows.length / pageSize));
    }}

    function renderEvents() {{
      const body = document.getElementById("eventsBody");
      const prevBtn = document.getElementById("prevBtn");
      const nextBtn = document.getElementById("nextBtn");
      const pageInfo = document.getElementById("pageInfo");
      const countInfo = document.getElementById("countInfo");
      if (!body || !prevBtn || !nextBtn || !pageInfo || !countInfo) return;

      const rows = filteredEvents();
      const pages = totalPages(rows);
      if (page < 1) page = 1;
      if (page > pages) page = pages;

      const start = (page - 1) * pageSize;
      const slice = rows.slice(start, start + pageSize);

      if (!slice.length) {{
        body.innerHTML = '<tr><td colspan="9">Sin mensajes para el filtro actual.</td></tr>';
      }} else {{
        body.innerHTML = slice.map((row) => (
          (() => {{
            const direction = String(row.direction || "").toLowerCase();
            const detailsText = esc(row.details_json || "{{}}");
            return (
              "<tr>"
              + `<td>${{esc(row.created_at_local || "N/D")}}</td>`
              + `<td>${{esc(row.user_id || "N/D")}}</td>`
              + `<td>${{esc(row.profile_name || "N/D")}}</td>`
              + `<td><span class="chip ${{esc(direction || "status")}}">${{esc(row.direction || "N/D")}}</span></td>`
              + `<td><span class="chip event">${{esc(row.event_name || "N/D")}}</span></td>`
              + `<td class="msg">${{esc(row.message_text || "N/D")}}</td>`
              + `<td>${{esc(row.message_id || "N/D")}}</td>`
              + `<td>${{esc(row.ip_address || "N/D")}}</td>`
              + `<td class="det"><details><summary>ver</summary><pre>${{detailsText}}</pre></details></td>`
              + "</tr>"
            );
          }})()
        )).join("");
      }}

      pageInfo.textContent = `Pagina ${{page}}/${{pages}}`;
      countInfo.textContent = `Registros: ${{rows.length}}`;
      prevBtn.disabled = page <= 1;
      nextBtn.disabled = page >= pages;
    }}

    function setText(id, value) {{
      const node = document.getElementById(id);
      if (!node) return;
      node.textContent = String(value ?? "");
    }}

    function renderSummary(summary) {{
      if (!summary || typeof summary !== "object") return;
      setText("summaryNumero", summary.numero_respaldo || "N/D");
      setText("summaryContactos", summary.contactos_respaldo || 0);
      setText("summaryMensajes", summary.mensajes_respaldo || 0);
      setText("summaryInbound", summary.respuestas_inbound || 0);
      setText("summaryOutbound", summary.envios_outbound || 0);
      setText("summaryStatus", summary.estados_status || 0);
    }}

    async function refreshFromApi() {{
      const info = document.getElementById("refreshInfo");
      if (!endpointUrl) return;
      try {{
        const response = await fetch(endpointUrl, {{ cache: "no-store" }});
        if (!response.ok) {{
          throw new Error(`HTTP ${{response.status}}`);
        }}
        const payload = await response.json();
        if (!payload || typeof payload !== "object") {{
          throw new Error("payload invalido");
        }}

        contactsData = Array.isArray(payload.contacts) ? payload.contacts : [];
        eventsData = Array.isArray(payload.events) ? payload.events : [];
        renderSummary(payload.summary || {{}});
        renderContacts();
        renderEvents();
        refreshFailures = 0;

        if (info) {{
          const stamp = String(payload.generated_at_utc || new Date().toISOString());
          info.textContent = `Auto-refresh: ${{autoRefreshSeconds}}s | Ultima sync: ${{stamp}}`;
        }}
      }} catch (error) {{
        refreshFailures += 1;
        if (info) {{
          info.textContent = `Auto-refresh: ${{autoRefreshSeconds}}s | Error listener (${{refreshFailures}})`;
        }}
        // Si falla varias veces, fuerza recarga para recuperar estado.
        if (refreshFailures >= 3) {{
          window.location.reload();
        }}
      }}
    }}

    document.getElementById("searchInput")?.addEventListener("input", () => {{
      page = 1;
      renderEvents();
    }});
    document.getElementById("prevBtn")?.addEventListener("click", () => {{
      if (page > 1) {{
        page -= 1;
        renderEvents();
      }}
    }});
    document.getElementById("nextBtn")?.addEventListener("click", () => {{
      const pages = totalPages(filteredEvents());
      if (page < pages) {{
        page += 1;
        renderEvents();
      }}
    }});

    function setupAutoRefresh() {{
      const info = document.getElementById("refreshInfo");
      if (autoRefreshSeconds <= 0) return;
      if (info) {{
        info.textContent = `Auto-refresh: ${{autoRefreshSeconds}}s`;
      }}
      setInterval(() => {{
        refreshFromApi();
      }}, autoRefreshSeconds * 1000);
    }}

    renderContacts();
    renderEvents();
    renderSummary({{
      numero_respaldo: {_js(summary.numero_respaldo)},
      contactos_respaldo: {summary.contactos_respaldo},
      mensajes_respaldo: {summary.mensajes_respaldo},
      respuestas_inbound: {summary.respuestas_inbound},
      envios_outbound: {summary.envios_outbound},
      estados_status: {summary.estados_status}
    }});
    refreshFromApi();
    setupAutoRefresh();
  </script>
</body>
</html>
"""
