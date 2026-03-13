from __future__ import annotations

import html
import json
import sqlite3
from datetime import timezone
from pathlib import Path
from typing import Any

from chat_backup_data import format_local


MEDIA_TYPES = {"image", "video", "audio", "document", "sticker"}


def load_webhook_media_rows(
    *,
    db_path: Path,
    user_id_filter: str,
    target_tz: timezone,
    limit: int = 5000,
) -> list[dict[str, Any]]:
    where = ["event_name = 'whatsapp_reply'"]
    params: list[Any] = []
    if str(user_id_filter or "").strip():
        where.append("user_id = ?")
        params.append(str(user_id_filter).strip())
    query = f"""
        SELECT id, created_at, user_id, details_json, ip_address
        FROM events
        WHERE {" AND ".join(where)}
        ORDER BY created_at DESC, id DESC
        LIMIT ?
    """
    params.append(max(1, min(30000, int(limit or 5000))))

    with sqlite3.connect(db_path) as conn:
        conn.row_factory = sqlite3.Row
        rows = conn.execute(query, params).fetchall()

    out: list[dict[str, Any]] = []
    for row in rows:
        raw = row["details_json"] or "{}"
        try:
            details = json.loads(raw)
        except json.JSONDecodeError:
            details = {}
        if not isinstance(details, dict):
            details = {}
        message_type = str(details.get("message_type") or "").strip().lower()
        if message_type not in MEDIA_TYPES:
            continue
        raw_message = details.get("raw_message")
        if not isinstance(raw_message, dict):
            raw_message = {}
        media_payload = raw_message.get(message_type)
        if not isinstance(media_payload, dict):
            media_payload = {}
        media_url = str(media_payload.get("url") or "").strip()
        out.append(
            {
                "id": int(row["id"] or 0),
                "created_at_utc": str(row["created_at"] or "").strip(),
                "created_at_local": format_local(str(row["created_at"] or "").strip(), target_tz),
                "user_id": str(row["user_id"] or "").strip(),
                "profile_name": str(details.get("profile_name") or "").strip() or "N/D",
                "message_type": message_type,
                "message_id": str(details.get("message_id") or "").strip(),
                "caption_or_text": str(details.get("text") or "").strip(),
                "mime_type": str(media_payload.get("mime_type") or "").strip(),
                "media_id": str(media_payload.get("id") or "").strip(),
                "media_url": media_url,
                "ip_address": str(row["ip_address"] or "").strip(),
                "details_json": json.dumps(details, ensure_ascii=False, separators=(",", ":")),
            }
        )
    return out


def _h(value: Any) -> str:
    return html.escape("" if value is None else str(value))


def _js(value: Any) -> str:
    return json.dumps(value, ensure_ascii=False).replace("</", "<\\/")


def render_webhook_media_html(
    *,
    rows: list[dict[str, Any]],
    generated_at_utc: str,
    page_size: int,
) -> str:
    safe_page = max(1, int(page_size or 30))
    return f"""<!doctype html>
<html lang="es">
<head>
  <meta charset="utf-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1" />
  <title>whatsapp_webhook_media</title>
  <style>
    body {{ margin:0; padding:16px; font-family:Segoe UI, Tahoma, sans-serif; background:#f1f5f9; color:#0f172a; }}
    h1 {{ margin:0 0 8px 0; font-size:1.28rem; }}
    .meta {{ color:#64748b; font-size:0.9rem; margin-bottom:10px; line-height:1.45; }}
    .toolbar {{ display:flex; gap:8px; align-items:center; flex-wrap:wrap; background:#fff; border:1px solid #dbe3ee; border-radius:10px; padding:8px; margin-bottom:10px; }}
    .toolbar input, .toolbar select {{ border:1px solid #cbd5e1; border-radius:8px; padding:5px 8px; font-size:0.82rem; }}
    .toolbar button {{ border:0; background:#1976d2; color:#fff; border-radius:999px; padding:5px 12px; cursor:pointer; font-size:0.82rem; }}
    .toolbar button:disabled {{ opacity:.5; cursor:not-allowed; }}
    .table-wrap {{ overflow-x:auto; background:#fff; border:1px solid #dbe3ee; border-radius:10px; }}
    table {{ border-collapse:collapse; width:100%; min-width:1400px; }}
    th {{ position:sticky; top:0; z-index:1; background:#1565c0; color:#fff; text-align:left; padding:8px; font-size:0.78rem; }}
    td {{ border-top:1px solid #dbe3ee; padding:5px 8px; font-size:0.78rem; white-space:nowrap; vertical-align:middle; }}
    tbody tr:nth-child(even) {{ background:#f8fbff; }}
    td.text, td.details {{ white-space:normal; word-break:break-word; }}
    td.text {{ max-width:260px; }}
    td.details {{ max-width:300px; font-family:Consolas, monospace; font-size:0.72rem; }}
    .chip {{ display:inline-block; padding:1px 8px; border-radius:999px; background:#e8f1fd; color:#0d47a1; font-size:0.72rem; font-weight:600; }}
  </style>
</head>
<body>
  <h1>medios webhook (respaldo)</h1>
  <div class="meta">
    Generado (UTC): {_h(generated_at_utc)}<br/>
    Registros media: {len(rows)}
  </div>
  <div class="toolbar">
    <select id="typeFilter"><option value="">Todos los tipos</option></select>
    <input id="searchInput" type="text" placeholder="Buscar por user/profile/text..." />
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
          <th>user_id</th>
          <th>profile_name</th>
          <th>tipo</th>
          <th>mime</th>
          <th>media_id</th>
          <th>media_url</th>
          <th>texto/caption</th>
          <th>message_id</th>
          <th>ip</th>
          <th>details</th>
        </tr>
      </thead>
      <tbody id="rowsBody"></tbody>
    </table>
  </div>
  <script>
    const rowsData = {_js(rows)};
    const pageSize = {safe_page};
    let page = 1;
    function esc(v) {{
      const t = v === null || v === undefined ? "" : String(v);
      return t.replaceAll("&","&amp;").replaceAll("<","&lt;").replaceAll(">","&gt;").replaceAll('"',"&quot;").replaceAll("'","&#39;");
    }}
    function uniq(arr) {{ return [...new Set(arr.filter(Boolean))].sort(); }}
    function initFilter() {{
      const sel = document.getElementById("typeFilter");
      if (!sel) return;
      uniq(rowsData.map(r => String(r.message_type || ""))).forEach((t) => {{
        const op = document.createElement("option");
        op.value = t;
        op.textContent = t;
        sel.appendChild(op);
      }});
    }}
    function filtered() {{
      const typeVal = String(document.getElementById("typeFilter")?.value || "");
      const q = String(document.getElementById("searchInput")?.value || "").trim().toLowerCase();
      return rowsData.filter((r) => {{
        if (typeVal && String(r.message_type || "") !== typeVal) return false;
        if (!q) return true;
        const bag = [r.user_id,r.profile_name,r.caption_or_text,r.media_id,r.message_id].map(v => String(v || "").toLowerCase()).join(" ");
        return bag.includes(q);
      }});
    }}
    function pages(rows) {{ return rows.length ? Math.max(1, Math.ceil(rows.length / pageSize)) : 1; }}
    function render() {{
      const body = document.getElementById("rowsBody");
      const prev = document.getElementById("prevBtn");
      const next = document.getElementById("nextBtn");
      const info = document.getElementById("pageInfo");
      const count = document.getElementById("countInfo");
      if (!body || !prev || !next || !info || !count) return;
      const rows = filtered();
      const total = pages(rows);
      if (page < 1) page = 1;
      if (page > total) page = total;
      const slice = rows.slice((page - 1) * pageSize, (page - 1) * pageSize + pageSize);
      if (!slice.length) {{
        body.innerHTML = '<tr><td colspan="11">Sin medios para el filtro actual.</td></tr>';
      }} else {{
        body.innerHTML = slice.map((r) => {{
          const link = r.media_url ? `<a href="${{esc(r.media_url)}}" target="_blank" rel="noopener noreferrer">abrir</a>` : "N/D";
          return "<tr>"
            + `<td>${{esc(r.created_at_local || "N/D")}}</td>`
            + `<td>${{esc(r.user_id || "N/D")}}</td>`
            + `<td>${{esc(r.profile_name || "N/D")}}</td>`
            + `<td><span class="chip">${{esc(r.message_type || "N/D")}}</span></td>`
            + `<td>${{esc(r.mime_type || "N/D")}}</td>`
            + `<td>${{esc(r.media_id || "N/D")}}</td>`
            + `<td>${{link}}</td>`
            + `<td class="text">${{esc(r.caption_or_text || "")}}</td>`
            + `<td>${{esc(r.message_id || "N/D")}}</td>`
            + `<td>${{esc(r.ip_address || "N/D")}}</td>`
            + `<td class="details">${{esc(r.details_json || "{{}}")}}</td>`
            + "</tr>";
        }}).join("");
      }}
      info.textContent = `Pagina ${{page}}/${{total}}`;
      count.textContent = `Registros: ${{rows.length}}`;
      prev.disabled = page <= 1;
      next.disabled = page >= total;
    }}
    document.getElementById("typeFilter")?.addEventListener("change", () => {{ page = 1; render(); }});
    document.getElementById("searchInput")?.addEventListener("input", () => {{ page = 1; render(); }});
    document.getElementById("prevBtn")?.addEventListener("click", () => {{ if (page > 1) {{ page -= 1; render(); }} }});
    document.getElementById("nextBtn")?.addEventListener("click", () => {{ const total = pages(filtered()); if (page < total) {{ page += 1; render(); }} }});
    initFilter();
    render();
  </script>
</body>
</html>
"""

