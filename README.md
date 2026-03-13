# send_message

Envio de WhatsApp con un link trackeable para video de induccion.

## Que resuelve

- Envia por WhatsApp un link unico por usuario (por Web o Cloud API).
- El link abre una pagina con el video embebido.
- El servidor registra eventos en SQLite: apertura, estado del player, progreso y fin.

## Requisitos

1. Python 3.
2. Sesion iniciada en WhatsApp Web (QR ya escaneado).
3. URL publica para el tracker (por ejemplo con ngrok o dominio propio).

## Instalacion

```bash
pip install -r requirements.txt
```

## 1) Levantar tracker

PowerShell:

```powershell
$env:TRACKING_SECRET = "cambia-este-secreto"
python tracker_server.py --host 0.0.0.0 --port 8000
```

## 2) Exponer URL publica

Ejemplo con ngrok (comando de referencia):

```powershell
ngrok http 8000
```

Toma la URL HTTPS publica que te entregue ngrok, por ejemplo:
`https://abc123.ngrok-free.app`

Alternativa recomendada (sin pantalla intermedia):

```powershell
cloudflared tunnel --url http://127.0.0.1:8000 --no-autoupdate
```

Cloudflare entrega una URL `https://....trycloudflare.com` sin interstitial de ngrok.

## 3) Enviar WhatsApp con link trackeable

### Opcion A: WhatsApp Web (pywhatkit)

```bash
python send_message.py ^
  --provider web ^
  --phone +56935281354 ^
  --user-id usuario_001 ^
  --base-url https://abc123.ngrok-free.app ^
  --video-url https://www.youtube.com/watch?v=IITfVcgWYPU
```

Si solo quieres registrar click (hora + usuario + IP) y redirigir directo al video:

```bash
python send_message.py ^
  --provider web ^
  --phone +56935281354 ^
  --user-id usuario_001 ^
  --base-url https://abc123.ngrok-free.app ^
  --click-only
```

Opcional:

```bash
python send_message.py ^
  --provider web ^
  --phone +56935281354 ^
  --user-id usuario_001 ^
  --base-url https://abc123.ngrok-free.app ^
  --message "Hola {user_id}, revisa este video: {tracking_url}" ^
  --wait-time 25 --tab-close --close-time 3
```

### Opcion B: WhatsApp Cloud API (recomendada para captar respuestas)

Configura variables:

```powershell
$env:WHATSAPP_ACCESS_TOKEN = "EAAG..."
$env:WHATSAPP_PHONE_NUMBER_ID = "123456789012345"
$env:WHATSAPP_API_VERSION = "v22.0"
```

Envia:

```powershell
python send_message.py ^
  --provider cloud ^
  --phone +56935281354 ^
  --user-id 56935281354 ^
  --base-url https://TU_DOMINIO_PUBLICO ^
  --click-only
```

Variables soportadas en `--message`:

- `{user_id}`
- `{video_url}`
- `{tracking_url}`

## 4) Ver logs de visualizacion

```bash
curl "http://127.0.0.1:8000/logs?user_id=usuario_001&limit=20"
```

Eventos comunes:

- `page_open_server`
- `page_open_client`
- `player_ready`
- `player_state` (playing/paused/ended/buffering)
- `progress_25`, `progress_50`, `progress_75`, `progress_100`
- `video_completed`
- `page_exit`
- `whatsapp_reply` (cuando llega respuesta por webhook oficial)
- `whatsapp_status` (enviado/entregado/leido via Cloud API)

## 5) Ver ubicacion aproximada por IP

El script `location_from_logs.py` toma los eventos de `/logs`, detecta IPs y muestra ubicacion aproximada.

Ejemplo:

```bash
python location_from_logs.py ^
  --logs-url http://127.0.0.1:8000/logs ^
  --user-id usuario_001 ^
  --limit 100 ^
  --google-api-key TU_GOOGLE_API_KEY
```

Tambien puedes exportar JSON:

```bash
python location_from_logs.py --user-id usuario_001 --out-json location_report.json --google-api-key TU_GOOGLE_API_KEY
```

## 6) Generar tabla HTML location_users.html

Genera `location_users.html` con columnas:
`hora_evento`, `user_id`, `ip_address`, `event_name`, `state`, `respuesta_whatsapp`,
`latitud`, `longitud`, `referencia_ubicacion_google_maps`.

```bash
python build_location_users_html.py ^
  --logs-url http://127.0.0.1:8000/logs ^
  --user-id usuario_001 ^
  --limit 0 ^
  --google-api-key TU_GOOGLE_API_KEY ^
  --output location_users.html
```

## Notas importantes

- Sin `--base-url` se envia solo el link del video y no hay tracking.
- El tracking mide interaccion en la pagina embebida (apertura y reproduccion). No puede confirmar consumo total fuera de esa pagina.
- En `build_location_users_html.py`, `--limit 0` significa sin limite y respeta el orden del endpoint `/logs` (id descendente por defecto).
- La ubicacion por IP es aproximada. Para mayor precision debes tener eventos `geo_location` (requieren permiso de ubicacion del navegador en la pagina `/v/<token>`).
- Si usas ngrok free puede aparecer una pantalla intermedia de ngrok antes del destino. Para evitar ese click extra necesitas dominio propio/plan ngrok sin interstitial o exponer el tracker con otro tunnel/hosting publico.
- No uses teclado/mouse mientras se envia, porque `pywhatkit` automatiza la accion de Enter.

## Webhook de respuestas de WhatsApp

El servidor ahora soporta webhook oficial de WhatsApp Cloud API:

- Verificacion: `GET /whatsapp/webhook`
- Recepcion de eventos: `POST /whatsapp/webhook`

Configura en tu entorno:

```powershell
$env:WHATSAPP_VERIFY_TOKEN = "tu_token_verificacion_meta"
```

En Meta Developer, apunta el webhook a:
`https://TU_DOMINIO_PUBLICO/whatsapp/webhook`

Importante: `pywhatkit` (WhatsApp Web automatizado) no expone API para leer respuestas entrantes.
Para registrar respuestas automaticas necesitas webhook oficial de WhatsApp Cloud API.

Checklist rapido para que lleguen respuestas reales:

1. URL publica estable activa (`https://.../whatsapp/webhook`).
2. `WHATSAPP_VERIFY_TOKEN` configurado en el servidor.
3. En Meta Developer:
   - Webhook callback: `https://TU_DOMINIO_PUBLICO/whatsapp/webhook`
   - Verify token: el mismo valor de `WHATSAPP_VERIFY_TOKEN`
   - Campo suscrito: `messages`
4. Envio hecho con `--provider cloud` (no `web`).
