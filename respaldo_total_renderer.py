import html
from typing import Any


def _h(value: Any) -> str:
    return html.escape("" if value is None else str(value))


def render_respaldo_total(
    *,
    generated_at_utc: str,
    imports_dir: str,
    webhook_contacts: int,
    webhook_messages: int,
    imports_messages: int,
    media_images: int,
    open_session_chats: int,
    day_chat_messages: int,
    telemetry_points: int,
    location_rows: int,
    webhook_page: str,
    imports_page: str,
    media_page: str,
    open_session_page: str,
    day_chat_page: str,
    telemetry_page: str,
    location_page: str,
) -> str:
    cache_stamp = (
        str(generated_at_utc or "")
        .replace("-", "")
        .replace(":", "")
        .replace(".", "")
        .replace("+", "")
        .replace("T", "")
        .replace("Z", "")
    ) or "0"
    imports_note = ""
    if imports_messages == 0:
        imports_note = (
            "No se encontraron chats en texto (_chat.txt) dentro de los imports. "
            "Con tus archivos actuales solo hay medios (imagenes)."
        )

    return f"""<!doctype html>
<html lang="es">
<head>
  <meta charset="utf-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1" />
  <title>respaldo_total</title>
  <link rel="preconnect" href="https://fonts.googleapis.com">
  <link rel="preconnect" href="https://fonts.gstatic.com" crossorigin>
  <link href="https://fonts.googleapis.com/css2?family=Roboto:wght@400;500;700&display=swap" rel="stylesheet">
  <style>
    :root {{
      --bg: #eef3f9;
      --surface: #ffffff;
      --fg: #0f172a;
      --muted: #64748b;
      --border: #dbe3ec;
      --accent: #1976d2;
      --accent-soft: #e3f2fd;
      --shadow: 0 10px 26px rgba(15, 23, 42, 0.09);
    }}
    body {{
      margin: 0;
      background: var(--bg);
      color: var(--fg);
      font-family: "Roboto", "Segoe UI", sans-serif;
      padding: 16px;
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
      grid-template-columns: repeat(auto-fit, minmax(210px, 1fr));
      gap: 10px;
      margin-bottom: 10px;
    }}
    .card {{
      background: var(--surface);
      border: 1px solid var(--border);
      border-radius: 12px;
      box-shadow: var(--shadow);
      padding: 10px 12px;
    }}
    .card .label {{
      color: var(--muted);
      text-transform: uppercase;
      letter-spacing: 0.03em;
      font-size: 0.76rem;
      display: block;
      margin-bottom: 6px;
      font-weight: 500;
    }}
    .card .value {{
      font-size: 1.05rem;
      font-weight: 700;
    }}
    .warning {{
      margin-bottom: 10px;
      border: 1px solid #fdba74;
      background: #fff7ed;
      color: #7c2d12;
      border-radius: 10px;
      padding: 10px 12px;
      font-size: 0.88rem;
    }}
    .tabs {{
      display: flex;
      gap: 8px;
      flex-wrap: wrap;
      margin-bottom: 10px;
    }}
    .tab-btn {{
      border: 1px solid #bfdbfe;
      background: #eff6ff;
      color: #1d4ed8;
      border-radius: 999px;
      padding: 6px 12px;
      cursor: pointer;
      font-size: 0.84rem;
      font-weight: 500;
    }}
    .tab-btn.active {{
      background: var(--accent);
      color: #fff;
      border-color: var(--accent);
      box-shadow: 0 2px 8px rgba(25, 118, 210, 0.35);
    }}
    .panel {{
      background: var(--surface);
      border: 1px solid var(--border);
      border-radius: 12px;
      box-shadow: var(--shadow);
      overflow: hidden;
      min-height: 76vh;
    }}
    .frame {{
      width: 100%;
      height: 76vh;
      border: 0;
      display: none;
      background: #fff;
    }}
    .frame.active {{
      display: block;
    }}
  </style>
</head>
<body>
  <h1>respaldo_total</h1>
  <div class="meta">
    Generado (UTC): {_h(generated_at_utc)}<br/>
    Carpeta imports: {_h(imports_dir)}
  </div>
  <div id="httpHint" class="warning" style="display:none;"></div>

    <div class="cards">
    <div class="card">
      <span class="label">contactos webhook</span>
      <span class="value">{webhook_contacts}</span>
    </div>
    <div class="card">
      <span class="label">mensajes webhook</span>
      <span class="value">{webhook_messages}</span>
    </div>
    <div class="card">
      <span class="label">mensajes imports txt</span>
      <span class="value">{imports_messages}</span>
    </div>
    <div class="card">
      <span class="label">imagenes imports</span>
      <span class="value">{media_images}</span>
    </div>
    <div class="card">
      <span class="label">chats sesion abierta</span>
      <span class="value">{open_session_chats}</span>
    </div>
    <div class="card">
      <span class="label">chats del dia</span>
      <span class="value">{day_chat_messages}</span>
    </div>
    <div class="card">
      <span class="label">telemetria gps puntos</span>
      <span class="value">{telemetry_points}</span>
    </div>
    <div class="card">
      <span class="label">filas ubicacion</span>
      <span class="value">{location_rows}</span>
    </div>
  </div>

  {"<div class='warning'>" + _h(imports_note) + "</div>" if imports_note else ""}

  <div class="tabs">
    <button class="tab-btn active" data-tab="webhook">Webhook</button>
    <button class="tab-btn" data-tab="daychat">Chats del Dia</button>
    <button class="tab-btn" data-tab="telemetry">Telemetria GPS</button>
    <button class="tab-btn" data-tab="location">Ubicacion</button>
    <button class="tab-btn" data-tab="imports">Imports Texto</button>
    <button class="tab-btn" data-tab="media">Galeria Imagenes</button>
    <button class="tab-btn" data-tab="opensession">Sesion Abierta</button>
  </div>

  <div class="panel">
    <iframe id="frame-webhook" class="frame active" src="{_h(webhook_page)}?v={_h(cache_stamp)}" loading="lazy"></iframe>
    <iframe id="frame-daychat" class="frame" src="{_h(day_chat_page)}?v={_h(cache_stamp)}" loading="lazy"></iframe>
    <iframe id="frame-telemetry" class="frame" src="{_h(telemetry_page)}?v={_h(cache_stamp)}" loading="lazy"></iframe>
    <iframe id="frame-location" class="frame" src="{_h(location_page)}?v={_h(cache_stamp)}" loading="lazy"></iframe>
    <iframe id="frame-imports" class="frame" src="{_h(imports_page)}?v={_h(cache_stamp)}" loading="lazy"></iframe>
    <iframe id="frame-media" class="frame" src="{_h(media_page)}?v={_h(cache_stamp)}" loading="lazy"></iframe>
    <iframe id="frame-opensession" class="frame" src="{_h(open_session_page)}?v={_h(cache_stamp)}" loading="lazy"></iframe>
  </div>

  <script>
    const buttons = Array.from(document.querySelectorAll(".tab-btn"));
    const frames = {{
      webhook: document.getElementById("frame-webhook"),
      daychat: document.getElementById("frame-daychat"),
      telemetry: document.getElementById("frame-telemetry"),
      location: document.getElementById("frame-location"),
      imports: document.getElementById("frame-imports"),
      media: document.getElementById("frame-media"),
      opensession: document.getElementById("frame-opensession"),
    }};

    buttons.forEach((btn) => {{
      btn.addEventListener("click", () => {{
        const tab = btn.dataset.tab;
        buttons.forEach((b) => b.classList.toggle("active", b === btn));
        Object.entries(frames).forEach(([key, frame]) => {{
          if (!frame) return;
          frame.classList.toggle("active", key === tab);
        }});
      }});
    }});

    if (window.location.protocol === "file:") {{
      const hint = document.getElementById("httpHint");
      if (hint) {{
        hint.style.display = "block";
        hint.textContent = "Abre este panel en http://127.0.0.1:8000/dashboard/respaldo_total.html para habilitar listeners y sincronizacion en vivo.";
      }}
    }}
  </script>
</body>
</html>
"""
