from __future__ import annotations

import html
import json
from typing import Any


def _h(value: Any) -> str:
    return html.escape("" if value is None else str(value))


def _js(value: Any) -> str:
    return json.dumps(value, ensure_ascii=False).replace("</", "<\\/")


def render_device_telemetry_dashboard(
    *,
    seed_payload: dict[str, Any],
    endpoint_url: str,
    generated_at_utc: str,
    utc_offset: str,
    local_day: str,
    page_size: int,
    auto_refresh_seconds: int,
) -> str:
    safe_page_size = max(1, int(page_size or 40))
    refresh_seconds = max(0, int(auto_refresh_seconds or 0))
    return f"""<!doctype html>
<html lang="es">
<head>
  <meta charset="utf-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1" />
  <title>device_telemetry_dashboard</title>
  <link rel="preconnect" href="https://fonts.googleapis.com">
  <link rel="preconnect" href="https://fonts.gstatic.com" crossorigin>
  <link href="https://fonts.googleapis.com/css2?family=Roboto:wght@400;500;700&display=swap" rel="stylesheet">
  <style>
    :root {{
      --bg: #eef3f9;
      --surface: #ffffff;
      --fg: #0f172a;
      --muted: #64748b;
      --border: #dbe3ee;
      --head: #1565c0;
      --head-fg: #ffffff;
      --shadow: 0 10px 24px rgba(15, 23, 42, 0.08);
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
      font-size: 0.9rem;
      line-height: 1.45;
      margin-bottom: 10px;
    }}
    .cards {{
      display: grid;
      grid-template-columns: repeat(auto-fit, minmax(180px, 1fr));
      gap: 8px;
      margin-bottom: 10px;
    }}
    .card {{
      background: var(--surface);
      border: 1px solid var(--border);
      border-radius: 12px;
      box-shadow: var(--shadow);
      padding: 8px 10px;
    }}
    .card .label {{
      display: block;
      color: var(--muted);
      font-size: 0.72rem;
      text-transform: uppercase;
      letter-spacing: 0.03em;
      margin-bottom: 3px;
      font-weight: 500;
    }}
    .card .value {{
      font-size: 1.05rem;
      font-weight: 700;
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
      padding: 9px 10px;
      margin-bottom: 10px;
      color: var(--muted);
      font-size: 0.82rem;
    }}
    .toolbar input, .toolbar select {{
      border: 1px solid #cbd5e1;
      border-radius: 8px;
      padding: 5px 8px;
      font-size: 0.82rem;
      min-width: 180px;
      background: #fff;
      color: #0f172a;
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
      min-width: 1450px;
    }}
    th {{
      position: sticky;
      top: 0;
      z-index: 1;
      background: var(--head);
      color: var(--head-fg);
      text-align: left;
      padding: 8px;
      font-size: 0.78rem;
      font-weight: 600;
      white-space: nowrap;
    }}
    td {{
      border-top: 1px solid var(--border);
      padding: 5px 8px;
      font-size: 0.78rem;
      line-height: 1.25;
      white-space: nowrap;
      vertical-align: middle;
    }}
    tbody tr:nth-child(even) {{
      background: #f8fbff;
    }}
    td.details {{
      max-width: 260px;
      white-space: normal;
      word-break: break-word;
      font-family: Consolas, monospace;
      font-size: 0.73rem;
    }}
    td.map {{
      white-space: normal;
    }}
    .chip {{
      display: inline-block;
      padding: 1px 8px;
      border-radius: 999px;
      font-size: 0.71rem;
      font-weight: 600;
      background: #e8f1fd;
      color: #0d47a1;
    }}
    .chip.start {{
      background: #e8f5e9;
      color: #1b5e20;
    }}
    .chip.move {{
      background: #e3f2fd;
      color: #0d47a1;
    }}
    .chip.stop {{
      background: #fff3e0;
      color: #e65100;
    }}
  </style>
</head>
<body>
  <h1>telemetria_dispositivo (GPS exacto app custom)</h1>
  <div class="meta">
    Generado (UTC): {_h(generated_at_utc)}<br/>
    Dia local filtrado: {_h(local_day)} | UTC offset: {_h(utc_offset)}<br/>
    Endpoint: {_h(endpoint_url)}<br/>
    Auto-refresh: {refresh_seconds if refresh_seconds > 0 else "off"}s
  </div>

  <div class="cards">
    <div class="card"><span class="label">puntos</span><span class="value" id="sumPoints">0</span></div>
    <div class="card"><span class="label">devices</span><span class="value" id="sumDevices">0</span></div>
    <div class="card"><span class="label">users</span><span class="value" id="sumUsers">0</span></div>
    <div class="card"><span class="label">distancia_km</span><span class="value" id="sumDistance">0</span></div>
    <div class="card"><span class="label">trips</span><span class="value" id="sumTrips">0</span></div>
    <div class="card"><span class="label">litros_est</span><span class="value" id="sumFuelLiters">0</span></div>
    <div class="card"><span class="label">costo_est</span><span class="value" id="sumFuelCost">0</span></div>
  </div>

  <div class="toolbar">
    <select id="deviceFilter"><option value="">Todos los devices</option></select>
    <input id="searchInput" type="text" placeholder="Buscar por user/device/state/ip..." />
    <button id="prevBtn" type="button">Anterior</button>
    <button id="nextBtn" type="button">Siguiente</button>
    <span id="pageInfo">Pagina 1/1</span>
    <span id="countInfo">Registros: 0</span>
    <span id="refreshInfo"></span>
  </div>

  <div class="table-wrap">
    <table>
      <thead>
        <tr>
          <th>hora_evento</th>
          <th>device_id</th>
          <th>user_id</th>
          <th>trip_state</th>
          <th>lat</th>
          <th>lon</th>
          <th>accuracy_m</th>
          <th>speed_kmh</th>
          <th>battery</th>
          <th>map</th>
          <th>ip_address</th>
          <th>source</th>
          <th>details</th>
        </tr>
      </thead>
      <tbody id="rowsBody"></tbody>
    </table>
  </div>

  <script>
    const endpointUrl = {_js(endpoint_url)};
    const seedPayload = {_js(seed_payload)};
    const pageSize = {safe_page_size};
    const autoRefreshSeconds = {refresh_seconds};

    let rowsData = Array.isArray(seedPayload.rows) ? seedPayload.rows : [];
    let summaryData = seedPayload.summary || {{}};
    let fuelData = seedPayload.fuel || {{}};
    let refreshFailures = 0;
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

    function setText(id, value) {{
      const node = document.getElementById(id);
      if (!node) return;
      node.textContent = String(value ?? "");
    }}

    function formatNum(value, digits = 3) {{
      const n = Number(value);
      if (!Number.isFinite(n)) return "0";
      return n.toFixed(digits);
    }}

    function renderSummary() {{
      setText("sumPoints", summaryData.points_count || 0);
      setText("sumDevices", summaryData.devices_count || 0);
      setText("sumUsers", summaryData.users_count || 0);
      setText("sumDistance", formatNum(summaryData.distance_km || 0, 3));
      setText("sumTrips", summaryData.trips_count || 0);
      setText("sumFuelLiters", formatNum(fuelData.fuel_liters_est || 0, 3));
      setText("sumFuelCost", formatNum(fuelData.fuel_cost_est || 0, 2));
    }}

    function populateDeviceFilter() {{
      const select = document.getElementById("deviceFilter");
      if (!select) return;
      const current = String(select.value || "");
      const devices = [...new Set(rowsData.map((r) => String(r.device_id || "").trim()).filter(Boolean))].sort();
      select.innerHTML = '<option value="">Todos los devices</option>' + devices.map((d) => `<option value="${{esc(d)}}">${{esc(d)}}</option>`).join("");
      if (devices.includes(current)) {{
        select.value = current;
      }}
    }}

    function filteredRows() {{
      const device = String(document.getElementById("deviceFilter")?.value || "").trim();
      const q = String(document.getElementById("searchInput")?.value || "").trim().toLowerCase();
      return rowsData.filter((row) => {{
        if (device && String(row.device_id || "").trim() !== device) return false;
        if (!q) return true;
        const bag = [
          row.timestamp_local, row.device_id, row.user_id, row.trip_state, row.ip_address, row.source
        ].map((v) => String(v || "").toLowerCase()).join(" ");
        return bag.includes(q);
      }});
    }}

    function totalPages(rows) {{
      if (!rows.length) return 1;
      return Math.max(1, Math.ceil(rows.length / pageSize));
    }}

    function renderTable() {{
      const body = document.getElementById("rowsBody");
      const prevBtn = document.getElementById("prevBtn");
      const nextBtn = document.getElementById("nextBtn");
      const pageInfo = document.getElementById("pageInfo");
      const countInfo = document.getElementById("countInfo");
      if (!body || !prevBtn || !nextBtn || !pageInfo || !countInfo) return;

      const rows = filteredRows();
      const pages = totalPages(rows);
      if (page < 1) page = 1;
      if (page > pages) page = pages;
      const start = (page - 1) * pageSize;
      const slice = rows.slice(start, start + pageSize);

      if (!slice.length) {{
        body.innerHTML = '<tr><td colspan="13">Sin telemetria para el filtro actual.</td></tr>';
      }} else {{
        body.innerHTML = slice.map((row) => {{
          const state = String(row.trip_state || "move").toLowerCase();
          const mapCell = row.maps_url
            ? `<a href="${{esc(row.maps_url)}}" target="_blank" rel="noopener noreferrer">maps</a>`
            : "N/D";
          return (
            "<tr>"
            + `<td>${{esc(row.timestamp_local || "N/D")}}</td>`
            + `<td>${{esc(row.device_id || "N/D")}}</td>`
            + `<td>${{esc(row.user_id || "N/D")}}</td>`
            + `<td><span class="chip ${{esc(state)}}">${{esc(row.trip_state || "move")}}</span></td>`
            + `<td>${{esc(row.lat ?? "N/D")}}</td>`
            + `<td>${{esc(row.lon ?? "N/D")}}</td>`
            + `<td>${{esc(row.accuracy_m ?? "N/D")}}</td>`
            + `<td>${{esc(row.speed_kmh ?? "N/D")}}</td>`
            + `<td>${{esc(row.battery ?? "N/D")}}</td>`
            + `<td class="map">${{mapCell}}</td>`
            + `<td>${{esc(row.ip_address || "N/D")}}</td>`
            + `<td>${{esc(row.source || "N/D")}}</td>`
            + `<td class="details">${{esc(row.details_json || "{{}}")}}</td>`
            + "</tr>"
          );
        }}).join("");
      }}

      pageInfo.textContent = `Pagina ${{page}}/${{pages}}`;
      countInfo.textContent = `Registros: ${{rows.length}}`;
      prevBtn.disabled = page <= 1;
      nextBtn.disabled = page >= pages;
    }}

    async function refreshFromApi() {{
      const refreshInfo = document.getElementById("refreshInfo");
      if (!endpointUrl) return;
      try {{
        const response = await fetch(endpointUrl, {{ cache: "no-store" }});
        if (!response.ok) throw new Error(`HTTP ${{response.status}}`);
        const payload = await response.json();
        rowsData = Array.isArray(payload.rows) ? payload.rows : [];
        summaryData = payload.summary || {{}};
        fuelData = payload.fuel || {{}};
        refreshFailures = 0;
        renderSummary();
        populateDeviceFilter();
        renderTable();
        if (refreshInfo) {{
          refreshInfo.textContent = `Ultima sync: ${{payload.generated_at_utc || new Date().toISOString()}}`;
        }}
      }} catch (error) {{
        refreshFailures += 1;
        if (refreshInfo) {{
          refreshInfo.textContent = `Error listener (${{refreshFailures}})`;
        }}
        if (refreshFailures >= 3) {{
          window.location.reload();
        }}
      }}
    }}

    document.getElementById("deviceFilter")?.addEventListener("change", () => {{
      page = 1;
      renderTable();
    }});
    document.getElementById("searchInput")?.addEventListener("input", () => {{
      page = 1;
      renderTable();
    }});
    document.getElementById("prevBtn")?.addEventListener("click", () => {{
      if (page > 1) {{
        page -= 1;
        renderTable();
      }}
    }});
    document.getElementById("nextBtn")?.addEventListener("click", () => {{
      const pages = totalPages(filteredRows());
      if (page < pages) {{
        page += 1;
        renderTable();
      }}
    }});

    renderSummary();
    populateDeviceFilter();
    renderTable();
    refreshFromApi();
    if (autoRefreshSeconds > 0) {{
      setInterval(refreshFromApi, autoRefreshSeconds * 1000);
    }}
  </script>
</body>
</html>
"""
