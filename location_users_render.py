from collections import Counter
import html
import json
from typing import Any


def html_cell(value: Any) -> str:
    return html.escape("" if value is None else str(value))


def compact_text(value: str, max_len: int = 180) -> str:
    text = str(value or "").replace("\r", " ").replace("\n", " ").strip()
    if len(text) <= max_len:
        return text
    return text[: max_len - 1] + "..."


def json_for_script(value: Any) -> str:
    return json.dumps(value, ensure_ascii=False).replace("</", "<\\/")


def render_location_users_html(
    rows: list[dict[str, Any]],
    reply_rows: list[dict[str, Any]],
    *,
    generated_at: str,
    logs_url: str,
    replies_api_url: str,
    user_filter: str,
    replies_user_scope: str,
    utc_offset: str,
    utc_offset_mins: int,
    reply_refresh_seconds: int,
    reply_page_size: int,
    wa_page_size: int,
    order: str,
    sort_by: str,
    backup_number: str,
    backup_contacts_count: int,
    backup_messages_count: int,
) -> str:
    event_counts = Counter((row.get("event_name") or "N/D") for row in rows)
    counts_line = ", ".join(f"{name}: {count}" for name, count in event_counts.most_common()) if event_counts else "N/D"
    whatsapp_events = {
        "whatsapp_reply",
        "whatsapp_status",
        "whatsapp_outbound_local",
        "whatsapp_outbound_cloud",
    }

    def whatsapp_text(row: dict[str, Any]) -> str:
        event_name = str(row.get("event_name") or "").strip()
        details = row.get("details")
        if not isinstance(details, dict):
            details = {}
        if event_name == "whatsapp_reply":
            return compact_text(str(row.get("reply_text") or "[sin texto]").strip(), max_len=220)
        if event_name == "whatsapp_outbound_local":
            message_text = str(details.get("message_text") or "[sin texto]").strip()
            return compact_text(message_text, max_len=220)
        if event_name == "whatsapp_outbound_cloud":
            message_text = str(details.get("message_text") or "[sin texto]").strip()
            return compact_text(message_text, max_len=220)
        if event_name == "whatsapp_status":
            status = str(details.get("status") or "").strip()
            return f"status: {status}" if status else "[sin status]"
        return ""

    body_rows = []
    for row in rows:
        maps_ref = row["google_maps_url"] or ""
        maps_text = row["google_address"] or maps_ref or "N/D"
        maps_html = (
            f'<a href="{html_cell(maps_ref)}" target="_blank" rel="noopener noreferrer">{html_cell(maps_text)}</a>'
            if maps_ref
            else html_cell(maps_text)
        )
        body_rows.append(
            "<tr>"
            f"<td>{html_cell(row['created_at_local'])}</td>"
            f"<td>{html_cell(row['user_id'] or 'N/D')}</td>"
            f"<td>{html_cell(row['ip_address'] or 'N/D')}</td>"
            f"<td>{html_cell(row['event_name'] or 'N/D')}</td>"
            f"<td>{html_cell(row['state'])}</td>"
            f"<td>{html_cell(row['reply_text'])}</td>"
            f"<td>{html_cell(row['latitude'])}</td>"
            f"<td>{html_cell(row['longitude'])}</td>"
            f"<td>{maps_html}</td>"
            f"<td>{html_cell(row['location_source'])}</td>"
            f"<td>{html_cell(row['details_json'])}</td>"
            "</tr>"
        )

    if not body_rows:
        body_rows.append('<tr><td colspan="11">Sin datos para los filtros indicados.</td></tr>')

    whatsapp_rows = []
    for row in rows:
        event_name = str(row.get("event_name") or "").strip()
        if event_name not in whatsapp_events:
            continue
        whatsapp_rows.append(
            "<tr>"
            f"<td>{html_cell(row['created_at_local'])}</td>"
            f"<td>{html_cell(row['user_id'] or 'N/D')}</td>"
            f"<td>{html_cell(event_name)}</td>"
            f"<td>{html_cell(whatsapp_text(row))}</td>"
            f"<td>{html_cell(row['details_json'])}</td>"
            "</tr>"
        )
    if not whatsapp_rows:
        whatsapp_rows.append('<tr data-empty="true"><td colspan="5">Sin eventos de WhatsApp en la base.</td></tr>')

    reply_table_rows = []
    for row in reply_rows:
        reply_table_rows.append(
            "<tr>"
            f"<td>{html_cell(row['created_at_local'])}</td>"
            f"<td>{html_cell(row['user_id'] or 'N/D')}</td>"
            f"<td>{html_cell(row['profile_name'] or 'N/D')}</td>"
            f"<td>{html_cell(row['text'])}</td>"
            f"<td>{html_cell(row['text_normalized'] or 'N/D')}</td>"
            f"<td>{html_cell(row['intent'] or 'N/D')}</td>"
            f"<td>{html_cell(row['intent_score'] if row['intent_score'] is not None else 'N/D')}</td>"
            f"<td>{html_cell(row['message_id'] or 'N/D')}</td>"
            f"<td>{html_cell(row['ip_address'] or 'N/D')}</td>"
            f"<td>{html_cell(row['details_json'])}</td>"
            "</tr>"
        )
    if not reply_table_rows:
        reply_table_rows.append('<tr><td colspan="10">Sin eventos whatsapp_reply en la base.</td></tr>')

    user_label = user_filter or "todos"
    order_label = "ascendente" if (order or "").strip().lower() == "asc" else "descendente"
    sort_label = "created_at" if (sort_by or "").strip().lower() == "created_at" else "id"
    replies_scope_label = "todos los usuarios" if replies_user_scope == "all" else f"user_id={user_label}"

    refresh_seconds = max(5, int(reply_refresh_seconds or 30))
    page_size = max(1, int(reply_page_size or 10))
    wa_page_size_value = max(1, int(wa_page_size or 12))
    seed_rows_json = json_for_script(reply_rows)
    replies_api_url_json = json_for_script(replies_api_url)
    user_filter_json = json_for_script(user_filter.strip())
    replies_scope_json = json_for_script(replies_user_scope.strip())
    order_json = json_for_script(order.strip().lower())

    return f"""<!doctype html>
<html lang="es">
<head>
  <meta charset="utf-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1" />
  <title>location_users</title>
  <style>
    :root {{
      --bg: #f7fafc;
      --fg: #0f172a;
      --muted: #475569;
      --table-border: #dbe3ec;
      --header-bg: #0b4a6f;
      --header-fg: #ffffff;
      --row-alt: #f9fcff;
    }}
    body {{
      margin: 0;
      background: var(--bg);
      color: var(--fg);
      font-family: "Segoe UI", Tahoma, sans-serif;
      padding: 24px;
    }}
    h1 {{
      margin: 0 0 8px 0;
      font-size: 1.4rem;
    }}
    .meta {{
      color: var(--muted);
      margin-bottom: 16px;
      line-height: 1.4;
    }}
    .backup-grid {{
      display: grid;
      grid-template-columns: repeat(auto-fit, minmax(220px, 1fr));
      gap: 12px;
      margin: 0 0 16px 0;
    }}
    .backup-card {{
      background: #ffffff;
      border: 1px solid var(--table-border);
      border-radius: 10px;
      padding: 12px;
    }}
    .backup-card .label {{
      color: var(--muted);
      font-size: 0.84rem;
      text-transform: uppercase;
      letter-spacing: 0.03em;
      margin-bottom: 6px;
      display: block;
    }}
    .backup-card .value {{
      color: var(--fg);
      font-size: 1.06rem;
      font-weight: 600;
      word-break: break-word;
    }}
    .note {{
      color: #7c2d12;
      background: #fff7ed;
      border: 1px solid #fed7aa;
      border-radius: 8px;
      padding: 10px;
      margin-bottom: 16px;
    }}
    .table-wrap {{
      overflow-x: auto;
      border: 1px solid var(--table-border);
      background: white;
      border-radius: 10px;
    }}
    table {{
      border-collapse: collapse;
      width: 100%;
    }}
    .main-table {{
      min-width: 1700px;
    }}
    .wa-table {{
      min-width: 1100px;
      table-layout: fixed;
    }}
    .reply-table {{
      min-width: 1400px;
      table-layout: fixed;
      margin-bottom: 16px;
    }}
    thead th {{
      background: var(--header-bg);
      color: var(--header-fg);
      text-align: left;
      padding: 10px;
      font-size: 0.9rem;
      position: sticky;
      top: 0;
    }}
    tbody td {{
      border-top: 1px solid var(--table-border);
      padding: 10px;
      font-size: 0.86rem;
      vertical-align: top;
      white-space: nowrap;
    }}
    tbody td:last-child {{
      max-width: 420px;
      white-space: normal;
      word-break: break-word;
      font-family: Consolas, monospace;
      font-size: 0.8rem;
    }}
    .wa-table tbody td {{
      white-space: normal;
      word-break: break-word;
    }}
    .wa-table tbody td:nth-child(1),
    .wa-table tbody td:nth-child(2),
    .wa-table tbody td:nth-child(3) {{
      white-space: nowrap;
      width: 150px;
    }}
    .wa-table tbody td:nth-child(4) {{
      width: 360px;
      font-family: "Segoe UI", Tahoma, sans-serif;
      font-size: 0.86rem;
    }}
    .wa-table tbody td:nth-child(5) {{
      width: 430px;
      font-family: Consolas, monospace;
      font-size: 0.8rem;
    }}
    .reply-table tbody td {{
      white-space: normal;
      word-break: break-word;
    }}
    .reply-table tbody td:nth-child(1),
    .reply-table tbody td:nth-child(2),
    .reply-table tbody td:nth-child(3),
    .reply-table tbody td:nth-child(6),
    .reply-table tbody td:nth-child(7),
    .reply-table tbody td:nth-child(8),
    .reply-table tbody td:nth-child(9) {{
      white-space: nowrap;
    }}
    .reply-table tbody td:nth-child(4) {{
      width: 300px;
      font-family: "Segoe UI", Tahoma, sans-serif;
      font-size: 0.86rem;
    }}
    .reply-table tbody td:nth-child(5) {{
      width: 280px;
      font-family: "Segoe UI", Tahoma, sans-serif;
      font-size: 0.86rem;
    }}
    .reply-table tbody td:nth-child(10) {{
      width: 380px;
      font-family: Consolas, monospace;
      font-size: 0.8rem;
    }}
    tbody tr:nth-child(even) {{
      background: var(--row-alt);
    }}
    a {{
      color: #0a66c2;
    }}
    .pager-toolbar {{
      display: flex;
      gap: 12px;
      align-items: center;
      flex-wrap: wrap;
      margin: 0 0 10px 0;
      color: var(--muted);
      font-size: 0.9rem;
    }}
    .pager-toolbar button {{
      border: 1px solid #93c5fd;
      background: #eff6ff;
      color: #1d4ed8;
      border-radius: 8px;
      padding: 6px 12px;
      cursor: pointer;
      font-size: 0.86rem;
    }}
    .pager-toolbar button:disabled {{
      opacity: 0.5;
      cursor: not-allowed;
    }}
  </style>
</head>
<body>
  <h1>location_users - eventos ordenados</h1>
  <div class="meta">
    Generado (UTC): {html_cell(generated_at)}<br/>
    Hora mostrada en UTC offset: {html_cell(utc_offset)}<br/>
    Endpoint logs: {html_cell(logs_url)}<br/>
    Filtro user_id: {html_cell(user_label)}<br/>
    Campo de orden: {html_cell(sort_label)}<br/>
    Orden de traza por hora_evento: {html_cell(order_label)}<br/>
    Eventos por tipo: {html_cell(counts_line)}<br/>
    Registros: {len(rows)}
  </div>

  <div class="backup-grid">
    <div class="backup-card">
      <span class="label">numero respaldo</span>
      <span class="value">{html_cell(backup_number)}</span>
    </div>
    <div class="backup-card">
      <span class="label">contactos respaldo</span>
      <span class="value">{backup_contacts_count}</span>
    </div>
    <div class="backup-card">
      <span class="label">mensajes respaldo</span>
      <span class="value">{backup_messages_count}</span>
    </div>
  </div>

  <div class="note">
    La ubicacion por IP es aproximada y puede variar varios kilometros.
    Si hay coordenadas en los eventos (browser_coords), se usa esa ubicacion.
    La traza WhatsApp incluye: respuestas/status por webhook y envios locales guardados por send_message.py.
    Las respuestas se guardan completas; ademas se calcula una intencion tolerante a faltas (ok/duda/otro).
  </div>

  <h1>Todas las whatsapp_reply</h1>
  <div class="meta">
    Alcance respuestas: {html_cell(replies_scope_label)} |
    Registros whatsapp_reply: <span id="replyCountLabel">{len(reply_rows)}</span> |
    Endpoint respuestas: {html_cell(replies_api_url)}
  </div>
  <div class="pager-toolbar">
    <button id="replyPrevBtn" type="button">Anterior</button>
    <button id="replyNextBtn" type="button">Siguiente</button>
    <span id="replyPageInfo">Pagina 1/1</span>
    <span id="replyRefreshInfo">Auto-actualizacion cada {refresh_seconds}s</span>
  </div>
  <div class="table-wrap">
    <table class="reply-table">
      <thead>
        <tr>
          <th>hora_evento</th>
          <th>user_id</th>
          <th>profile_name</th>
          <th>texto_respuesta</th>
          <th>texto_normalizado</th>
          <th>intencion_detectada</th>
          <th>score_intencion</th>
          <th>message_id</th>
          <th>ip_address</th>
          <th>details</th>
        </tr>
      </thead>
      <tbody id="replyTableBody">
        {"".join(reply_table_rows)}
      </tbody>
    </table>
  </div>

  <h1>Traza WhatsApp (mensajes respaldo)</h1>
  <div class="pager-toolbar">
    <button id="waPrevBtn" type="button">Anterior</button>
    <button id="waNextBtn" type="button">Siguiente</button>
    <span id="waPageInfo">Pagina 1/1</span>
    <span id="waCountInfo">Registros: {len(whatsapp_rows)}</span>
  </div>
  <div class="table-wrap" style="margin-bottom:16px;">
    <table class="wa-table">
      <thead>
        <tr>
          <th>hora_evento</th>
          <th>user_id</th>
          <th>event_name</th>
          <th>mensaje_o_estado_whatsapp</th>
          <th>details</th>
        </tr>
      </thead>
      <tbody id="waTableBody">
        {"".join(whatsapp_rows)}
      </tbody>
    </table>
  </div>

  <div class="table-wrap">
    <table class="main-table">
      <thead>
        <tr>
          <th>hora_evento</th>
          <th>user_id</th>
          <th>ip_address</th>
          <th>event_name</th>
          <th>state</th>
          <th>respuesta_whatsapp</th>
          <th>latitud</th>
          <th>longitud</th>
          <th>referencia_ubicacion_google_maps</th>
          <th>fuente_ubicacion</th>
          <th>details</th>
        </tr>
      </thead>
      <tbody>
        {"".join(body_rows)}
      </tbody>
    </table>
  </div>
  <script>
    const replySeedRows = {seed_rows_json};
    const repliesApiUrl = {replies_api_url_json};
    const repliesUserScope = {replies_scope_json};
    const replyUserFilter = {user_filter_json};
    const repliesOrder = {order_json} === "asc" ? "asc" : "desc";
    const displayOffsetMinutes = {utc_offset_mins};
    const replyRefreshMs = {refresh_seconds} * 1000;
    const replyPageSize = {page_size};
    const waPageSize = {wa_page_size_value};

    let replyRowsData = Array.isArray(replySeedRows) ? [...replySeedRows] : [];
    let replyPage = 1;
    let isReplyLoading = false;

    function escapeHtml(value) {{
      const text = value === null || value === undefined ? "" : String(value);
      return text
        .replaceAll("&", "&amp;")
        .replaceAll("<", "&lt;")
        .replaceAll(">", "&gt;")
        .replaceAll('"', "&quot;")
        .replaceAll("'", "&#39;");
    }}

    function formatIsoWithOffset(isoText) {{
      const raw = String(isoText || "").trim();
      if (!raw) {{
        return "N/D";
      }}
      const dt = new Date(raw);
      if (Number.isNaN(dt.getTime())) {{
        return raw;
      }}
      const shifted = new Date(dt.getTime() + (displayOffsetMinutes * 60000));
      const yyyy = shifted.getUTCFullYear();
      const mm = String(shifted.getUTCMonth() + 1).padStart(2, "0");
      const dd = String(shifted.getUTCDate()).padStart(2, "0");
      const hh = String(shifted.getUTCHours()).padStart(2, "0");
      const min = String(shifted.getUTCMinutes()).padStart(2, "0");
      return `${{yyyy}}-${{mm}}-${{dd}} ${{hh}}:${{min}}`;
    }}

    function safeJsonString(value) {{
      try {{
        return JSON.stringify(value ?? {{}});
      }} catch (_error) {{
        return "{{}}";
      }}
    }}

    function normalizeReply(item) {{
      const details = (item && typeof item.details === "object" && item.details) ? item.details : {{}};
      const messageType = String(details.message_type || "").trim();
      const replyText = String(details.text || details.message_text || "").trim();
      let text = replyText;
      if (!text) {{
        text = messageType ? `[${{messageType}}]` : "[sin texto]";
      }}
      return {{
        event_id: Number(item && item.id ? item.id : 0),
        created_at_utc: String(item && item.created_at ? item.created_at : "").trim(),
        created_at_local: formatIsoWithOffset(item && item.created_at ? item.created_at : ""),
        user_id: String(item && item.user_id ? item.user_id : "").trim(),
        profile_name: String(details.profile_name || "").trim(),
        text: text,
        text_normalized: String(details.text_normalized || "").trim(),
        intent: String(details.intent || "").trim(),
        intent_score: details.intent_score,
        message_id: String(details.message_id || "").trim(),
        ip_address: String(item && item.ip_address ? item.ip_address : "").trim(),
        details_json: safeJsonString(details),
      }};
    }}

    function compareRows(a, b) {{
      const aTime = Date.parse(String(a.created_at_utc || "")) || 0;
      const bTime = Date.parse(String(b.created_at_utc || "")) || 0;
      const aId = Number(a.event_id || 0);
      const bId = Number(b.event_id || 0);
      const cmp = (aTime - bTime) || (aId - bId);
      return repliesOrder === "asc" ? cmp : -cmp;
    }}

    function applyReplyFilter(items) {{
      if (repliesUserScope !== "filtered") {{
        return items;
      }}
      const filterId = String(replyUserFilter || "").trim();
      if (!filterId) {{
        return items;
      }}
      return items.filter((row) => String(row.user_id || "").trim() === filterId);
    }}

    function getReplyTotalPages() {{
      const total = replyRowsData.length;
      if (!total) {{
        return 1;
      }}
      return Math.max(1, Math.ceil(total / replyPageSize));
    }}

    function getCurrentReplyRows() {{
      const start = (replyPage - 1) * replyPageSize;
      const end = start + replyPageSize;
      return replyRowsData.slice(start, end);
    }}

    function renderReplyRows() {{
      const body = document.getElementById("replyTableBody");
      const pageInfo = document.getElementById("replyPageInfo");
      const refreshInfo = document.getElementById("replyRefreshInfo");
      const prevBtn = document.getElementById("replyPrevBtn");
      const nextBtn = document.getElementById("replyNextBtn");
      const countLabel = document.getElementById("replyCountLabel");
      if (!body || !pageInfo || !refreshInfo || !prevBtn || !nextBtn || !countLabel) {{
        return;
      }}

      const totalPages = getReplyTotalPages();
      if (replyPage > totalPages) {{
        replyPage = totalPages;
      }}
      if (replyPage < 1) {{
        replyPage = 1;
      }}
      const pageRows = getCurrentReplyRows();

      if (!replyRowsData.length) {{
        body.innerHTML = '<tr><td colspan="10">Sin eventos whatsapp_reply en la base.</td></tr>';
      }} else {{
        body.innerHTML = pageRows.map((row) => (
          "<tr>"
          + `<td>${{escapeHtml(row.created_at_local || "N/D")}}</td>`
          + `<td>${{escapeHtml(row.user_id || "N/D")}}</td>`
          + `<td>${{escapeHtml(row.profile_name || "N/D")}}</td>`
          + `<td>${{escapeHtml(row.text || "[sin texto]")}}</td>`
          + `<td>${{escapeHtml(row.text_normalized || "N/D")}}</td>`
          + `<td>${{escapeHtml(row.intent || "N/D")}}</td>`
          + `<td>${{escapeHtml(row.intent_score ?? "N/D")}}</td>`
          + `<td>${{escapeHtml(row.message_id || "N/D")}}</td>`
          + `<td>${{escapeHtml(row.ip_address || "N/D")}}</td>`
          + `<td>${{escapeHtml(row.details_json || "{{}}")}}</td>`
          + "</tr>"
        )).join("");
      }}

      pageInfo.textContent = `Pagina ${{replyPage}}/${{totalPages}}`;
      countLabel.textContent = String(replyRowsData.length);
      prevBtn.disabled = replyPage <= 1;
      nextBtn.disabled = replyPage >= totalPages;
      if (!isReplyLoading) {{
        refreshInfo.textContent = `Auto-actualizacion cada {refresh_seconds}s`;
      }}
    }}

    async function refreshReplies() {{
      if (isReplyLoading) {{
        return;
      }}
      const refreshInfo = document.getElementById("replyRefreshInfo");
      isReplyLoading = true;
      if (refreshInfo) {{
        refreshInfo.textContent = "Actualizando respuestas...";
      }}
      try {{
        const response = await fetch(repliesApiUrl, {{ cache: "no-store" }});
        if (!response.ok) {{
          throw new Error(`HTTP ${{response.status}}`);
        }}
        const payload = await response.json();
        const items = Array.isArray(payload && payload.items) ? payload.items : [];
        let normalized = items.map((item) => normalizeReply(item));
        normalized = applyReplyFilter(normalized);
        normalized.sort(compareRows);
        replyRowsData = normalized;
        renderReplyRows();
        if (refreshInfo) {{
          refreshInfo.textContent = `Ultima actualizacion: ${{new Date().toLocaleTimeString()}} | cada {refresh_seconds}s`;
        }}
      }} catch (error) {{
        if (refreshInfo) {{
          const errText = error && error.message ? error.message : String(error);
          refreshInfo.textContent = `Error al actualizar: ${{errText}}`;
        }}
      }} finally {{
        isReplyLoading = false;
      }}
    }}

    function bootstrapReplies() {{
      replyRowsData = applyReplyFilter(replyRowsData).sort(compareRows);
      renderReplyRows();

      const prevBtn = document.getElementById("replyPrevBtn");
      const nextBtn = document.getElementById("replyNextBtn");
      if (prevBtn) {{
        prevBtn.addEventListener("click", () => {{
          if (replyPage > 1) {{
            replyPage -= 1;
            renderReplyRows();
          }}
        }});
      }}
      if (nextBtn) {{
        nextBtn.addEventListener("click", () => {{
          const totalPages = getReplyTotalPages();
          if (replyPage < totalPages) {{
            replyPage += 1;
            renderReplyRows();
          }}
        }});
      }}

      refreshReplies();
      window.setInterval(refreshReplies, replyRefreshMs);
    }}

    function bootstrapWhatsAppTracePager() {{
      const body = document.getElementById("waTableBody");
      const prevBtn = document.getElementById("waPrevBtn");
      const nextBtn = document.getElementById("waNextBtn");
      const pageInfo = document.getElementById("waPageInfo");
      const countInfo = document.getElementById("waCountInfo");
      if (!body || !prevBtn || !nextBtn || !pageInfo || !countInfo) {{
        return;
      }}

      const allRows = Array.from(body.querySelectorAll("tr"));
      const emptyRows = allRows.filter((row) => row.dataset.empty === "true");
      const dataRows = allRows.filter((row) => row.dataset.empty !== "true");
      let waPage = 1;

      function renderWaPage() {{
        if (!dataRows.length) {{
          emptyRows.forEach((row) => {{
            row.style.display = "";
          }});
          pageInfo.textContent = "Pagina 1/1";
          countInfo.textContent = "Registros: 0";
          prevBtn.disabled = true;
          nextBtn.disabled = true;
          return;
        }}

        emptyRows.forEach((row) => {{
          row.style.display = "none";
        }});

        const totalPages = Math.max(1, Math.ceil(dataRows.length / waPageSize));
        if (waPage > totalPages) {{
          waPage = totalPages;
        }}
        if (waPage < 1) {{
          waPage = 1;
        }}
        const start = (waPage - 1) * waPageSize;
        const end = start + waPageSize;

        dataRows.forEach((row, index) => {{
          const visible = index >= start && index < end;
          row.style.display = visible ? "" : "none";
        }});

        pageInfo.textContent = `Pagina ${{waPage}}/${{totalPages}}`;
        countInfo.textContent = `Registros: ${{dataRows.length}}`;
        prevBtn.disabled = waPage <= 1;
        nextBtn.disabled = waPage >= totalPages;
      }}

      prevBtn.addEventListener("click", () => {{
        if (waPage > 1) {{
          waPage -= 1;
          renderWaPage();
        }}
      }});
      nextBtn.addEventListener("click", () => {{
        const totalPages = Math.max(1, Math.ceil(dataRows.length / waPageSize));
        if (waPage < totalPages) {{
          waPage += 1;
          renderWaPage();
        }}
      }});

      renderWaPage();
    }}

    bootstrapReplies();
    bootstrapWhatsAppTracePager();
  </script>
</body>
</html>
"""
