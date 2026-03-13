from __future__ import annotations

import ctypes
from dataclasses import dataclass
import html
from pathlib import Path
import re
import subprocess
import time
from typing import Any

import pyautogui
import pygetwindow as gw
import pyperclip
from PIL import ImageGrab


TIME_RE = re.compile(r"(?P<name>.+?)\s+(?P<time>(?:\d{1,2}[:.\-]\d{2}|Ayer|Hoy))$", re.IGNORECASE)
TODAY_TIME_RE = re.compile(r"^\d{1,2}[:.\-]\d{2}$")
NOISE_PATTERNS = [
    re.compile(r"^\s*$"),
    re.compile(r"^whatsapp\s*:?\s*$", re.IGNORECASE),
    re.compile(r"^buscar un chat", re.IGNORECASE),
    re.compile(r"^todos\b", re.IGNORECASE),
    re.compile(r"^no le[ií]dos\b", re.IGNORECASE),
    re.compile(r"^favoritos\b", re.IGNORECASE),
    re.compile(r"^archivados\b", re.IGNORECASE),
    re.compile(r"^las notificaciones\b", re.IGNORECASE),
    re.compile(r"^desactivadas\b", re.IGNORECASE),
    re.compile(r"^activar\b", re.IGNORECASE),
    re.compile(r"web\.whatsapp\.com", re.IGNORECASE),
    re.compile(r"^busca en chats", re.IGNORECASE),
    re.compile(r"^notificaciones", re.IGNORECASE),
    re.compile(r"^mensajes estan", re.IGNORECASE),
    re.compile(r"^desactivadas", re.IGNORECASE),
]


SELENIUM_COLLECT_SCRIPT = r"""
const [maxRounds, scrollPauseMs, clickPauseMs, maxMessages, done] = arguments;
const sleep = (ms) => new Promise((resolve) => setTimeout(resolve, ms));
const norm = (value) => String(value || "").replace(/\s+/g, " ").trim();
const isToday = (value) => /^\d{1,2}[:.\-]\d{2}$/.test(String(value || "").trim()) || /^hoy$/i.test(String(value || "").trim());
const timeRegex = /^(\d{1,2}[:.\-]\d{2}|Ayer|Hoy|[A-Za-zÁÉÍÓÚáéíóúñÑ]{3,}\.?\s?\d{0,2})$/i;

function parseItem(el) {
  const rawLines = String(el?.innerText || "")
    .split("\n")
    .map((line) => norm(line))
    .filter(Boolean);
  if (!rawLines.length) return null;

  let timeText = "";
  for (let i = rawLines.length - 1; i >= 0; i -= 1) {
    if (timeRegex.test(rawLines[i])) {
      timeText = rawLines[i];
      rawLines.splice(i, 1);
      break;
    }
  }

  const chatName = norm(rawLines[0] || "N/D");
  const lastMessage = norm(rawLines[1] || "");
  const extra = norm(rawLines.slice(2).join(" | "));
  return {
    chat_name: chatName || "N/D",
    time_text: timeText,
    last_message: lastMessage,
    extra,
    is_today: isToday(timeText),
  };
}

function extractConversation(limit) {
  const root = document.querySelector("#main");
  if (!root) return [];
  const nodes = Array.from(root.querySelectorAll("div.copyable-text"));
  if (!nodes.length) return [];
  const slice = nodes.slice(-Math.max(1, Number(limit || 40)));
  const out = [];

  for (const node of slice) {
    const textParts = Array.from(node.querySelectorAll("span.selectable-text"))
      .map((span) => norm(span.innerText || span.textContent || ""))
      .filter(Boolean);
    const text = norm(textParts.join(" "));
    if (!text) continue;

    const pre = norm(node.getAttribute("data-pre-plain-text") || "");
    let timeText = "";
    let author = "";
    const m1 = pre.match(/^\[(.*?)\]\s*(.*?):$/);
    const m2 = pre.match(/^\[(.*?)\]$/);
    if (m1) {
      timeText = norm(m1[1]);
      author = norm(m1[2]);
    } else if (m2) {
      timeText = norm(m2[1]);
    }

    let direction = "unknown";
    if (node.closest("div.message-out")) direction = "outbound";
    else if (node.closest("div.message-in")) direction = "inbound";

    out.push({
      time_text: timeText,
      author,
      text,
      direction,
    });
  }

  return out;
}

(async () => {
  const pane = document.querySelector("#pane-side");
  if (!pane) {
    done({ ok: false, error: "No se encontro #pane-side" });
    return;
  }

  const scroller = pane.querySelector("div[style*='overflow']") || pane;
  const seen = new Set();
  const rows = [];
  let stagnantRounds = 0;
  const rounds = Math.max(1, Number(maxRounds || 16));

  for (let round = 0; round < rounds; round += 1) {
    const items = Array.from(pane.querySelectorAll("[role='listitem']"));
    let addedInRound = 0;

    for (const item of items) {
      const parsed = parseItem(item);
      if (!parsed) continue;
      const key = [
        norm(parsed.chat_name).toLowerCase(),
        norm(parsed.time_text).toLowerCase(),
        norm(parsed.last_message).toLowerCase(),
      ].join("|");
      if (seen.has(key)) continue;
      seen.add(key);

      try {
        item.scrollIntoView({ block: "center" });
        const clickable = item.querySelector("[role='gridcell']") || item;
        clickable.dispatchEvent(new MouseEvent("mousedown", { bubbles: true }));
        clickable.click();
        await sleep(Math.max(180, Number(clickPauseMs || 360)));
      } catch (error) {
        // Continue anyway with whatever chat is currently selected.
      }

      const messages = extractConversation(maxMessages);
      parsed.message_count = messages.length;
      parsed.messages = messages;
      parsed.detail_preview = messages
        .slice(-6)
        .map((m) => {
          const partTime = m.time_text ? `[${m.time_text}] ` : "";
          const partAuthor = m.author ? `${m.author}: ` : "";
          return `${partTime}${partAuthor}${m.text}`;
        })
        .join("\n");
      rows.push(parsed);
      addedInRound += 1;
    }

    const before = Number(scroller.scrollTop || 0);
    const delta = Math.max(260, Math.floor(Number(scroller.clientHeight || 600) * 0.9));
    scroller.scrollTop = before + delta;
    await sleep(Math.max(120, Number(scrollPauseMs || 700)));
    const after = Number(scroller.scrollTop || 0);
    const reachedEnd = after <= before || (Number(scroller.scrollHeight || 0) - Number(scroller.clientHeight || 0) - after) < 8;

    if (addedInRound === 0 || reachedEnd) {
      stagnantRounds += 1;
    } else {
      stagnantRounds = 0;
    }
    if (stagnantRounds >= 3) {
      break;
    }
  }

  done({
    ok: true,
    rounds_attempted: rounds,
    items: rows,
  });
})().catch((error) => {
  done({ ok: false, error: String(error || "error_desconocido") });
});
"""


@dataclass
class WhatsAppWindow:
    title: str
    left: int
    top: int
    right: int
    bottom: int
    width: int
    height: int


def _normalize_text(text: str) -> str:
    value = str(text or "").strip()
    return re.sub(r"\s+", " ", value)


def _normalize_time(text: str) -> str:
    return _normalize_text(text).replace(".", ":").replace("-", ":")


def _clean_name(text: str) -> str:
    value = _normalize_text(text)
    value = re.sub(r"^[^0-9A-Za-z+\(\)ÁÉÍÓÚáéíóúÑñ]+", "", value)
    return value or "N/D"


def _clean_message(text: str) -> str:
    value = _normalize_text(text)
    value = re.sub(r"^[^0-9A-Za-zÁÉÍÓÚáéíóúÑñ\(\)]+", "", value)
    return value


def _looks_like_chat_name(text: str) -> bool:
    value = _normalize_text(text)
    if not value:
        return False
    if _is_noise(value):
        return False
    if len(value) <= 1:
        return False
    if re.fullmatch(r"[\W_]+", value):
        return False
    low = value.lower()
    blocked = [
        "web.whatsapp",
        "whatsapp",
        "busca en chats",
        "notificaciones",
        "desactivadas",
        "activar",
    ]
    if any(token in low for token in blocked):
        return False
    return bool(re.search(r"[A-Za-z0-9ÁÉÍÓÚáéíóúÑñ\+\(]", value))


def _is_noise(line: str) -> bool:
    text = _normalize_text(line)
    if not text:
        return True
    return any(pattern.search(text) for pattern in NOISE_PATTERNS)


def _parse_chat_lines(lines: list[str], capture_index: int) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    for i, line in enumerate(lines):
        text = _normalize_text(line)
        if _is_noise(text):
            continue

        match = TIME_RE.match(text)
        if not match:
            continue

        name = _clean_name(match.group("name"))
        time_text = _normalize_time(match.group("time"))
        message = ""
        if i + 1 < len(lines):
            nxt = _normalize_text(lines[i + 1])
            if not _is_noise(nxt) and not TIME_RE.match(nxt):
                message = _clean_message(nxt)

        rows.append(
            {
                "chat_name": name,
                "time_text": time_text,
                "last_message": message,
                "last_direction": "unknown",
                "capture_index": int(capture_index),
                "is_today": bool(TODAY_TIME_RE.match(time_text) or str(time_text).strip().lower() == "hoy"),
                "messages": [],
                "message_count": 0,
                "detail_preview": "",
                "extra": "",
            }
        )

    # Fallback OCR: algunos cortes no leen la hora, pero si nombre + ultimo mensaje.
    if not rows:
        for i in range(len(lines) - 1):
            name_line = _normalize_text(lines[i])
            msg_line = _normalize_text(lines[i + 1])
            if not _looks_like_chat_name(name_line):
                continue
            if _is_noise(msg_line):
                continue
            if TIME_RE.match(name_line) or TIME_RE.match(msg_line):
                continue
            if _looks_like_chat_name(msg_line) and len(msg_line.split()) <= 3:
                # Probable siguiente nombre de chat, no mensaje.
                continue
            rows.append(
                {
                    "chat_name": _clean_name(name_line),
                    "time_text": "",
                    "last_message": _clean_message(msg_line),
                    "last_direction": "unknown",
                    "capture_index": int(capture_index),
                    "is_today": False,
                    "messages": [],
                    "message_count": 0,
                    "detail_preview": "",
                    "extra": "",
                }
            )
    return rows


def _dedupe_chat_rows(rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    seen: set[tuple[str, str, str]] = set()
    output: list[dict[str, Any]] = []

    for row in rows:
        chat_name = _normalize_text(str(row.get("chat_name") or ""))
        time_text = _normalize_text(str(row.get("time_text") or ""))
        last_message = _normalize_text(str(row.get("last_message") or ""))
        last_direction = _normalize_text(str(row.get("last_direction") or "unknown")).lower()
        key = (chat_name.lower(), time_text.lower(), last_message.lower())
        if not any(key):
            continue
        if key in seen:
            continue
        seen.add(key)

        messages = row.get("messages") or []
        if not isinstance(messages, list):
            messages = []
        normalized_messages: list[dict[str, Any]] = []
        for msg in messages:
            if not isinstance(msg, dict):
                continue
            normalized_messages.append(
                {
                    "time_text": _normalize_text(str(msg.get("time_text") or "")),
                    "author": _normalize_text(str(msg.get("author") or "")),
                    "text": _normalize_text(str(msg.get("text") or "")),
                    "direction": _normalize_text(str(msg.get("direction") or "")),
                }
            )

        output.append(
            {
                "index": len(output) + 1,
                "chat_name": chat_name or "N/D",
                "time_text": time_text,
                "last_message": last_message,
                "last_direction": last_direction or "unknown",
                "capture_index": int(row.get("capture_index") or 0),
                "is_today": bool(row.get("is_today") or False),
                "extra": _normalize_text(str(row.get("extra") or "")),
                "messages": normalized_messages,
                "message_count": int(row.get("message_count") or len(normalized_messages)),
                "detail_preview": _normalize_text(str(row.get("detail_preview") or "")),
            }
        )
    return output


def _window_to_dataclass(win: Any) -> WhatsAppWindow:
    left = int(getattr(win, "left", 0))
    top = int(getattr(win, "top", 0))
    width = int(getattr(win, "width", 0))
    height = int(getattr(win, "height", 0))
    return WhatsAppWindow(
        title=str(getattr(win, "title", "") or ""),
        left=left,
        top=top,
        right=left + width,
        bottom=top + height,
        width=width,
        height=height,
    )


def activate_whatsapp_window() -> WhatsAppWindow:
    """
    Usa SOLO la ventana activa actual.
    No recorre otras ventanas/tabs de Chrome ni navega a URLs.
    """
    target = gw.getActiveWindow()
    if target is None:
        raise RuntimeError("No hay una ventana activa. Activa WhatsApp Web y reintenta.")

    title = str(getattr(target, "title", "") or "").strip()
    lowered = title.lower()
    if "google chrome" not in lowered:
        raise RuntimeError(
            "La ventana activa no es Google Chrome. Debes dejar activa la pestaña de WhatsApp Web."
        )
    if "whatsapp" not in lowered:
        raise RuntimeError(
            "La ventana activa de Chrome no es WhatsApp Web. Activa esa pestaña y vuelve a ejecutar."
        )

    if bool(getattr(target, "isMinimized", False)):
        try:
            target.restore()
            time.sleep(0.2)
        except Exception:
            pass
    try:
        target.activate()
        time.sleep(0.15)
    except Exception:
        try:
            hwnd = int(getattr(target, "_hWnd", 0))
            if hwnd:
                user32 = ctypes.windll.user32
                user32.ShowWindow(hwnd, 9)
                user32.SetForegroundWindow(hwnd)
                time.sleep(0.15)
        except Exception:
            pass

    active_after = gw.getActiveWindow()
    if active_after is not None:
        target = active_after

    final_title = str(getattr(target, "title", "") or "").strip()
    final_lower = final_title.lower()
    if "google chrome" not in final_lower or "whatsapp" not in final_lower:
        raise RuntimeError(
            "No se pudo mantener activa la pestaña de WhatsApp Web. Vuelve a enfocarla e intenta de nuevo."
        )

    return _window_to_dataclass(target)


def activate_whatsapp_window_flexible() -> WhatsAppWindow:
    """
    Usa la ventana activa si ya es WhatsApp Web.
    Si no, intenta activar una ventana de Chrome cuyo titulo incluya WhatsApp.
    """

    def _is_whatsapp_chrome(win: Any) -> bool:
        title_local = str(getattr(win, "title", "") or "").strip().lower()
        return bool(title_local) and ("google chrome" in title_local) and ("whatsapp" in title_local)

    target = gw.getActiveWindow()
    if target is None or not _is_whatsapp_chrome(target):
        candidates: list[Any] = []
        try:
            candidates = [win for win in gw.getAllWindows() if _is_whatsapp_chrome(win)]
        except Exception:
            candidates = []
        if not candidates:
            raise RuntimeError(
                "No se encontro una ventana de WhatsApp Web en Chrome. "
                "Abre WhatsApp Web y reintenta."
            )
        target = max(
            candidates,
            key=lambda w: int(getattr(w, "width", 0) or 0) * int(getattr(w, "height", 0) or 0),
        )

    if bool(getattr(target, "isMinimized", False)):
        try:
            target.restore()
            time.sleep(0.2)
        except Exception:
            pass

    try:
        target.activate()
        time.sleep(0.15)
    except Exception:
        try:
            hwnd = int(getattr(target, "_hWnd", 0))
            if hwnd:
                user32 = ctypes.windll.user32
                user32.ShowWindow(hwnd, 9)
                user32.SetForegroundWindow(hwnd)
                time.sleep(0.15)
        except Exception:
            pass

    active_after = gw.getActiveWindow()
    if active_after is not None and _is_whatsapp_chrome(active_after):
        target = active_after

    final_title = str(getattr(target, "title", "") or "").strip().lower()
    if "google chrome" not in final_title or "whatsapp" not in final_title:
        raise RuntimeError(
            "No se pudo enfocar WhatsApp Web en Chrome. Vuelve a enfocarla e intenta de nuevo."
        )
    return _window_to_dataclass(target)


def _pane_bbox(win: WhatsAppWindow) -> tuple[int, int, int, int]:
    # Limita la region a la columna izquierda (lista de chats),
    # evitando capturar accidentalmente el panel de conversacion.
    left = win.left + int(win.width * 0.03)
    top = win.top + int(win.height * 0.10)
    right = win.left + int(win.width * 0.38)
    bottom = win.top + int(win.height * 0.97)
    return (left, top, right, bottom)


def _grab_region(bbox: tuple[int, int, int, int]):
    left, top, right, bottom = [int(value) for value in bbox]
    width = max(1, right - left)
    height = max(1, bottom - top)
    try:
        # ImageGrab evita capturas negras frecuentes con pyautogui en Chrome/Windows.
        return ImageGrab.grab(bbox=(left, top, right, bottom), all_screens=True)
    except Exception:
        return pyautogui.screenshot(region=(left, top, width, height))


HTML_TIME_RE = re.compile(
    r"^(?:\d{1,2}[:.\-]\d{2}|hoy|ayer|lunes|martes|miercoles|miércoles|jueves|viernes|sabado|sábado|domingo|\d{1,2}/\d{1,2}(?:/\d{2,4})?)$",
    re.IGNORECASE,
)


def _extract_fragment_from_cf_html(raw_html: str) -> str:
    text = str(raw_html or "")
    if not text:
        return ""

    start_match = re.search(r"StartFragment:(\d+)", text)
    end_match = re.search(r"EndFragment:(\d+)", text)
    if start_match and end_match:
        try:
            start = int(start_match.group(1))
            end = int(end_match.group(1))
            if 0 <= start < end <= len(text):
                return text[start:end]
        except Exception:
            pass

    start_marker = "<!--StartFragment-->"
    end_marker = "<!--EndFragment-->"
    start_pos = text.find(start_marker)
    end_pos = text.find(end_marker)
    if start_pos != -1 and end_pos != -1 and end_pos > start_pos:
        return text[start_pos + len(start_marker) : end_pos]

    return text


def _get_clipboard_html_fragment() -> str:
    try:
        import win32clipboard as wc
    except Exception:
        return ""

    fmt = wc.RegisterClipboardFormat("HTML Format")
    raw_data: Any = ""
    opened = False
    try:
        wc.OpenClipboard()
        opened = True
        if not wc.IsClipboardFormatAvailable(fmt):
            return ""
        raw_data = wc.GetClipboardData(fmt)
    except Exception:
        return ""
    finally:
        if opened:
            try:
                wc.CloseClipboard()
            except Exception:
                pass

    if isinstance(raw_data, bytes):
        decoded = ""
        for enc in ("utf-8", "utf-16", "latin-1"):
            try:
                decoded = raw_data.decode(enc, errors="ignore")
                if decoded:
                    break
            except Exception:
                continue
        raw_text = decoded
    else:
        raw_text = str(raw_data or "")

    return _extract_fragment_from_cf_html(raw_text)


def _clean_html_text(raw: str) -> str:
    text = html.unescape(str(raw or ""))
    text = re.sub(r"<[^>]+>", " ", text)
    text = text.replace("\xa0", " ")
    return _normalize_text(text)


def _looks_like_time_value(text: str) -> bool:
    value = _normalize_text(text)
    if not value:
        return False
    return bool(HTML_TIME_RE.match(value))


def _parse_single_chat_row_html(row_html: str, capture_index: int) -> dict[str, Any] | None:
    chunk = str(row_html or "")
    if not chunk:
        return None
    chunk_lower = chunk.lower()
    name_scope = chunk
    marker_pos = chunk_lower.find('class="_ak8j"')
    if marker_pos == -1:
        marker_pos = chunk_lower.find("class='_ak8j'")
    if marker_pos != -1:
        name_scope = chunk[:marker_pos]

    title_candidates: list[str] = []
    for m in re.finditer(r"\btitle=(['\"])(.*?)\1", name_scope, re.IGNORECASE | re.DOTALL):
        val = _clean_html_text(m.group(2))
        if val:
            title_candidates.append(val)

    chat_name = ""
    for val in title_candidates:
        if _looks_like_time_value(val):
            continue
        if not _looks_like_chat_name(val):
            continue
        chat_name = _clean_name(val)
        break

    if not chat_name:
        for m in re.finditer(
            r"<span\b[^>]*\bdir=(['\"])auto\1[^>]*>(.*?)</span>",
            name_scope,
            re.IGNORECASE | re.DOTALL,
        ):
            val = _clean_html_text(m.group(2))
            if not val or _looks_like_time_value(val):
                continue
            if not _looks_like_chat_name(val):
                continue
            chat_name = _clean_name(val)
            break

    time_text = ""
    for m in re.finditer(r"<span\b[^>]*\bx140p0ai\b[^>]*>(.*?)</span>", chunk, re.IGNORECASE | re.DOTALL):
        val = _clean_html_text(m.group(1))
        if _looks_like_time_value(val):
            time_text = _normalize_time(val)
            break
    if not time_text:
        for val in title_candidates:
            if _looks_like_time_value(val):
                time_text = _normalize_time(val)
                break

    last_message = ""
    msg_match = re.search(
        r"<span\b[^>]*\bx78zum5\b[^>]*\bx1cy8zhl\b[^>]*\btitle=(['\"])(.*?)\1",
        chunk,
        re.IGNORECASE | re.DOTALL,
    )
    if msg_match:
        last_message = _clean_message(_clean_html_text(msg_match.group(2)))
    if not last_message:
        for val in title_candidates:
            if val == chat_name:
                continue
            if _looks_like_time_value(val):
                continue
            if len(val) > 180:
                continue
            last_message = _clean_message(val)
            break

    if not chat_name:
        return None

    outbound_markers = (
        'data-icon="status-dblcheck"',
        'data-icon="status-check"',
        'data-icon="status-refreshed"',
    )
    last_direction = "outbound" if any(marker in chunk_lower for marker in outbound_markers) else "unknown"

    return {
        "chat_name": chat_name,
        "time_text": time_text,
        "last_message": last_message,
        "last_direction": last_direction,
        "capture_index": int(capture_index),
        "is_today": bool(TODAY_TIME_RE.match(time_text) or str(time_text).strip().lower() == "hoy"),
        "messages": [],
        "message_count": 0,
        "detail_preview": "",
        "extra": "",
    }


def _parse_chat_rows_from_chat_list_html(raw_html: str, capture_index: int) -> list[dict[str, Any]]:
    html_text = _extract_fragment_from_cf_html(str(raw_html or ""))
    if not html_text:
        return []

    lowered = html_text.lower()
    start = lowered.find('aria-label="lista de chats"')
    if start == -1:
        start = lowered.find("aria-label='lista de chats'")
    if start == -1:
        return []

    scope = html_text[start:]
    row_starts = list(re.finditer(r"<div\b[^>]*\brole=(['\"])row\1[^>]*>", scope, re.IGNORECASE | re.DOTALL))
    if not row_starts:
        return []

    rows: list[dict[str, Any]] = []
    for idx, marker in enumerate(row_starts):
        begin = marker.start()
        end = row_starts[idx + 1].start() if idx + 1 < len(row_starts) else len(scope)
        row_html = scope[begin:end]
        row = _parse_single_chat_row_html(row_html, capture_index=int(capture_index))
        if row:
            rows.append(row)
    return rows


def _collect_from_clipboard(
    *,
    click_pane: tuple[int, int, int, int],
    wait_after_copy: float = 0.5,
) -> tuple[list[dict[str, Any]], str, str]:
    center_x = int((click_pane[0] + click_pane[2]) / 2)
    center_y = int((click_pane[1] + click_pane[3]) / 2)
    pyautogui.click(center_x, center_y)
    time.sleep(0.25)

    snapshot = ""
    html_fragment = ""

    # Intento 1: seleccionar/copiado global en el panel activo.
    pyperclip.copy("")
    pyautogui.hotkey("ctrl", "a")
    time.sleep(0.15)
    pyautogui.hotkey("ctrl", "c")
    time.sleep(max(0.2, wait_after_copy))
    snapshot = str(pyperclip.paste() or "")
    html_fragment = _get_clipboard_html_fragment()

    # Intento 2: si el clipboard quedó vacío, arrastra selección visual en el pane.
    if not snapshot and not html_fragment:
        left, top, right, bottom = [int(v) for v in click_pane]
        start_x = left + max(8, int((right - left) * 0.03))
        start_y = top + max(8, int((bottom - top) * 0.03))
        end_x = right - max(8, int((right - left) * 0.03))
        end_y = bottom - max(8, int((bottom - top) * 0.03))
        try:
            pyautogui.moveTo(start_x, start_y, duration=0.05)
            pyautogui.dragTo(end_x, end_y, duration=0.18, button="left")
            time.sleep(0.1)
            pyautogui.hotkey("ctrl", "c")
            time.sleep(max(0.2, wait_after_copy))
            snapshot = str(pyperclip.paste() or "")
            html_fragment = _get_clipboard_html_fragment()
            pyautogui.press("esc")
        except Exception:
            pass

    if html_fragment:
        html_rows = _parse_chat_rows_from_chat_list_html(html_fragment, capture_index=1)
        deduped_html_rows = _dedupe_chat_rows(html_rows)
        if deduped_html_rows:
            return deduped_html_rows, snapshot, "html_lista_chats"

    lines = [str(line or "").strip() for line in snapshot.splitlines()]
    rows = _parse_chat_lines(lines, capture_index=1)
    return _dedupe_chat_rows(rows), snapshot, "plain_text"


def _collect_chat_rows_clipboard_scrolling(
    *,
    pane: tuple[int, int, int, int],
    scroll_rounds: int,
    pause_sec: float,
) -> tuple[list[dict[str, Any]], str, int, str]:
    center_x = int((pane[0] + pane[2]) / 2)
    center_y = int((pane[1] + pane[3]) / 2)
    pyautogui.click(center_x, center_y)
    time.sleep(0.18)

    # Intenta volver al inicio de la lista antes de capturar.
    for _ in range(5):
        pyautogui.scroll(1600, x=center_x, y=center_y)
        time.sleep(0.05)

    rows: list[dict[str, Any]] = []
    snapshots: list[str] = []
    stable_rounds = 0
    last_count = 0
    captures = 0
    source_priority = {"plain_text": 0, "html_lista_chats": 1}
    best_source = "plain_text"

    for i in range(max(1, int(scroll_rounds))):
        part_rows, snapshot, source = _collect_from_clipboard(click_pane=pane, wait_after_copy=0.35)
        captures += 1
        rows.extend(part_rows)
        if source_priority.get(str(source), 0) > source_priority.get(best_source, 0):
            best_source = str(source)
        if snapshot:
            snapshots.append(snapshot[:14000])

        unique_count = len(_dedupe_chat_rows(rows))
        if unique_count <= last_count:
            stable_rounds += 1
        else:
            stable_rounds = 0
        last_count = unique_count
        if stable_rounds >= 3:
            break

        pyautogui.scroll(-1200, x=center_x, y=center_y)
        pyautogui.press("pagedown")
        time.sleep(max(0.1, float(pause_sec)))

    merged_snapshot = "\n\n---capture---\n\n".join(snapshots)[:120000]
    return _dedupe_chat_rows(rows), merged_snapshot, captures, best_source


def _run_tesseract_lines(image_path: Path, tesseract_path: str) -> list[str]:
    cmd = [
        tesseract_path,
        str(image_path),
        "stdout",
        "-l",
        "spa+eng",
        "--psm",
        "6",
    ]
    completed = subprocess.run(
        cmd,
        check=False,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="ignore",
    )
    if completed.returncode != 0 and not completed.stdout:
        return []
    return [line for line in completed.stdout.splitlines()]


def _search_box_point(win: WhatsAppWindow) -> tuple[int, int]:
    x = win.left + int(win.width * 0.22)
    y = win.top + int(win.height * 0.17)
    return x, y


def _conversation_bbox(win: WhatsAppWindow) -> tuple[int, int, int, int]:
    left = win.left + int(win.width * 0.43)
    top = win.top + int(win.height * 0.12)
    right = win.left + int(win.width * 0.98)
    bottom = win.top + int(win.height * 0.88)
    return (left, top, right, bottom)


def _detail_lines_from_text(raw_text: str, detail_messages_limit: int) -> list[dict[str, Any]]:
    filtered: list[str] = []
    for line in str(raw_text or "").splitlines():
        text = _normalize_text(line)
        if not text:
            continue
        if _is_noise(text):
            continue
        low = text.lower()
        if any(
            token in low
            for token in [
                "obtener whatsapp para windows",
                "escribe un mensaje",
                "buscar un chat",
                "activa las notificaciones",
            ]
        ):
            continue
        filtered.append(text)

    compact: list[str] = []
    for text in filtered:
        if compact and compact[-1].lower() == text.lower():
            continue
        compact.append(text)

    slice_lines = compact[-max(1, int(detail_messages_limit)) :]
    return [
        {
            "time_text": "",
            "author": "",
            "text": line,
            "direction": "",
        }
        for line in slice_lines
    ]


def _clipboard_conversation_for_chat(
    *,
    win: WhatsAppWindow,
    chat_name: str,
    detail_messages_limit: int,
) -> list[dict[str, Any]]:
    name = _normalize_text(chat_name)
    if not name or name == "N/D":
        return []

    search_x, search_y = _search_box_point(win)
    pyautogui.click(search_x, search_y)
    time.sleep(0.15)
    pyautogui.hotkey("ctrl", "a")
    time.sleep(0.05)
    pyautogui.press("backspace")
    time.sleep(0.05)
    pyautogui.write(name[:42], interval=0.01)
    time.sleep(0.45)
    pyautogui.press("enter")
    time.sleep(0.6)

    conv_bbox = _conversation_bbox(win)
    center_x = int((conv_bbox[0] + conv_bbox[2]) / 2)
    center_y = int((conv_bbox[1] + conv_bbox[3]) / 2)
    pyautogui.click(center_x, center_y)
    time.sleep(0.15)
    pyperclip.copy("")
    pyautogui.hotkey("ctrl", "a")
    time.sleep(0.12)
    pyautogui.hotkey("ctrl", "c")
    time.sleep(0.35)
    snapshot = str(pyperclip.paste() or "")
    return _detail_lines_from_text(snapshot, detail_messages_limit=detail_messages_limit)


def _ocr_conversation_for_chat(
    *,
    win: WhatsAppWindow,
    chat_name: str,
    captures_dir: Path,
    tesseract_path: str,
    detail_messages_limit: int,
    idx: int,
) -> list[dict[str, Any]]:
    name = _normalize_text(chat_name)
    if not name or name == "N/D":
        return []

    search_x, search_y = _search_box_point(win)
    pyautogui.click(search_x, search_y)
    time.sleep(0.18)
    pyautogui.hotkey("ctrl", "a")
    time.sleep(0.06)
    pyautogui.press("backspace")
    time.sleep(0.06)
    pyautogui.write(name[:42], interval=0.01)
    time.sleep(0.5)
    pyautogui.press("enter")
    time.sleep(0.75)

    conv_bbox = _conversation_bbox(win)
    img = _grab_region(conv_bbox)
    conv_file = captures_dir / f"detail_{idx:03d}.png"
    img.save(conv_file)
    lines = _run_tesseract_lines(conv_file, tesseract_path=tesseract_path)

    filtered: list[str] = []
    for line in lines:
        text = _normalize_text(line)
        if not text:
            continue
        if _is_noise(text):
            continue
        # Evita capturar lineas de interfaz.
        low = text.lower()
        if any(token in low for token in ["whatsapp", "buscar", "mensajes estan", "desactivadas", "activa"]):
            continue
        filtered.append(text)

    # Limpia repetidos consecutivos.
    compact: list[str] = []
    for text in filtered:
        if compact and compact[-1].lower() == text.lower():
            continue
        compact.append(text)

    slice_lines = compact[-max(1, int(detail_messages_limit)) :]
    output: list[dict[str, Any]] = []
    for line in slice_lines:
        output.append(
            {
                "time_text": "",
                "author": "",
                "text": line,
                "direction": "",
            }
        )
    return output


def _enrich_details_in_open_session(
    *,
    rows: list[dict[str, Any]],
    win: WhatsAppWindow,
    captures_dir: Path,
    tesseract_path: str,
    detail_chat_limit: int,
    detail_messages_limit: int,
    detail_method: str = "clipboard",
) -> list[dict[str, Any]]:
    if not rows:
        return rows

    method = str(detail_method or "clipboard").strip().lower()
    if method in {"none", "off", "0"}:
        return rows

    limit = max(0, min(int(detail_chat_limit), len(rows)))
    if limit <= 0:
        return rows

    updated = list(rows)
    for idx in range(limit):
        row = updated[idx]
        if method == "ocr":
            messages = _ocr_conversation_for_chat(
                win=win,
                chat_name=str(row.get("chat_name") or ""),
                captures_dir=captures_dir,
                tesseract_path=tesseract_path,
                detail_messages_limit=max(5, int(detail_messages_limit)),
                idx=idx + 1,
            )
        else:
            messages = _clipboard_conversation_for_chat(
                win=win,
                chat_name=str(row.get("chat_name") or ""),
                detail_messages_limit=max(5, int(detail_messages_limit)),
            )
        if messages:
            preview = "\n".join(str(msg.get("text") or "") for msg in messages[-6:])
            row["messages"] = messages
            row["message_count"] = len(messages)
            row["detail_preview"] = preview
        else:
            row["messages"] = row.get("messages") or []
            row["message_count"] = int(row.get("message_count") or 0)
            row["detail_preview"] = str(row.get("detail_preview") or "")

    # Limpia caja de busqueda al final.
    try:
        search_x, search_y = _search_box_point(win)
        pyautogui.click(search_x, search_y)
        time.sleep(0.1)
        pyautogui.hotkey("ctrl", "a")
        pyautogui.press("backspace")
        pyautogui.press("esc")
    except Exception:
        pass

    return updated


def _wait_for_selenium_chat_list(driver: Any, timeout_sec: int) -> None:
    raise RuntimeError("Selenium esta deshabilitado en este flujo.")


def _try_collect_with_selenium(
    *,
    scroll_rounds: int,
    pause_sec: float,
    detail_messages_limit: int,
    user_data_dir: str,
    profile_directory: str,
    wait_timeout_sec: int,
) -> tuple[list[dict[str, Any]], dict[str, Any]] | None:
    return None


def collect_chats_from_open_session(
    *,
    captures_dir: Path,
    tesseract_path: str = r"C:\Program Files\Tesseract-OCR\tesseract.exe",
    scroll_rounds: int = 8,
    pause_sec: float = 0.8,
    detail_messages_limit: int = 40,
    detail_chat_limit: int = 15,
    detail_method: str = "clipboard",
) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    # Usa una ventana de WhatsApp Web ya abierta (sin abrir nuevas ventanas).
    win = activate_whatsapp_window_flexible()
    pane = _pane_bbox(win)
    captures_dir.mkdir(parents=True, exist_ok=True)

    clipboard_rows, snapshot_text, clipboard_captures, clipboard_source = _collect_chat_rows_clipboard_scrolling(
        pane=pane,
        scroll_rounds=max(1, int(scroll_rounds)),
        pause_sec=max(0.1, float(pause_sec)),
    )

    if clipboard_rows:
        try:
            enriched_rows = _enrich_details_in_open_session(
                rows=clipboard_rows,
                win=win,
                captures_dir=captures_dir,
                tesseract_path=tesseract_path,
                detail_chat_limit=detail_chat_limit,
                detail_messages_limit=detail_messages_limit,
                detail_method=detail_method,
            )
            detail_error = ""
        except Exception as exc:
            enriched_rows = clipboard_rows
            detail_error = str(exc)
        metadata = {
            "window_title": win.title,
            "window_bbox": [win.left, win.top, win.right, win.bottom],
            "pane_bbox": list(pane),
            "active_window_only": True,
            "captures": int(clipboard_captures or 1),
            "method": "clipboard_html_lista_chats" if clipboard_source == "html_lista_chats" else "clipboard_dom_text",
            "raw_snapshot_text": snapshot_text[:120000],
            "detail_error": detail_error,
        }
        return enriched_rows, metadata

    # Fallback OCR sobre la lista izquierda visible.
    center_x = int((pane[0] + pane[2]) / 2)
    center_y = int((pane[1] + pane[3]) / 2)
    pyautogui.click(center_x, center_y)
    time.sleep(0.2)

    rows: list[dict[str, Any]] = []
    stable_rounds = 0
    last_count = 0
    captures = 0
    for i in range(max(1, int(scroll_rounds))):
        img = _grab_region(pane)
        capture_file = captures_dir / f"capture_{i+1:02d}.png"
        img.save(capture_file)
        captures += 1

        lines = _run_tesseract_lines(capture_file, tesseract_path=tesseract_path)
        rows.extend(_parse_chat_lines(lines, capture_index=i + 1))
        unique_count = len(_dedupe_chat_rows(rows))
        if unique_count <= last_count:
            stable_rounds += 1
        else:
            stable_rounds = 0
        last_count = unique_count
        if stable_rounds >= 3:
            break

        pyautogui.scroll(-1000, x=center_x, y=center_y)
        pyautogui.press("pagedown")
        time.sleep(max(0.12, pause_sec))

    deduped = _dedupe_chat_rows(rows)
    if not deduped:
        raise RuntimeError(
            "No se detectaron chats por webscraping (clipboard/HTML) ni OCR del panel de chats. "
            "Deja visible la lista de chats y vuelve a ejecutar."
        )

    try:
        deduped = _enrich_details_in_open_session(
            rows=deduped,
            win=win,
            captures_dir=captures_dir,
            tesseract_path=tesseract_path,
            detail_chat_limit=detail_chat_limit,
            detail_messages_limit=detail_messages_limit,
            detail_method=detail_method,
        )
        detail_error = ""
    except Exception as exc:
        detail_error = str(exc)

    metadata = {
        "window_title": win.title,
        "window_bbox": [win.left, win.top, win.right, win.bottom],
        "pane_bbox": list(pane),
        "active_window_only": True,
        "captures": int(captures or 1),
        "method": "ocr_chatlist_pane",
        "raw_snapshot_text": "",
        "detail_error": detail_error,
    }
    return deduped, metadata
