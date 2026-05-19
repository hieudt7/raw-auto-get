#!/usr/bin/env python3
"""
getRaw - Auto extract download links from manga hosting sites.
Step 1: Scrape & collect links by host label.
"""

import json
import queue
import threading
import warnings
import webbrowser
from urllib.parse import urlparse

import requests
import urllib3
from bs4 import BeautifulSoup
from flask import Flask, Response, jsonify, render_template, request

urllib3.disable_warnings(urllib3.exceptions.InsecureRequestWarning)

app = Flask(__name__)

# Per-session scrape queues keyed by session_id
_queues: dict[str, queue.Queue] = {}
_queue_lock = threading.Lock()

HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) "
        "AppleWebKit/537.36 (KHTML, like Gecko) "
        "Chrome/124.0.0.0 Safari/537.36"
    ),
    "Accept-Language": "en-US,en;q=0.9",
}

# -------------------------------------------------------------------
# Scraping helpers
# -------------------------------------------------------------------

def _fetch(url: str) -> requests.Response:
    """Fetch a URL with automatic SSL fallback."""
    try:
        return requests.get(url, headers=HEADERS, timeout=30)
    except requests.exceptions.SSLError:
        return requests.get(url, headers=HEADERS, timeout=30, verify=False)


def _extract_host_label(a_tag) -> str | None:
    """
    Extract the visible host label from a download link button.
    Tries direct text first, then img[alt], then domain name.
    """
    href = (a_tag.get("href") or "").strip()
    if not href or href == "#":
        return None

    # Collect direct text (skip img alt — that may differ from button label)
    direct = ""
    for child in a_tag.children:
        if isinstance(child, str):
            direct += child
        elif hasattr(child, "name") and child.name not in ("img", "svg", "i", "picture"):
            direct += child.get_text()
    direct = direct.strip().lower()
    if direct and len(direct) <= 25 and " " not in direct:
        return direct

    # img[alt] fallback
    for img in a_tag.find_all("img"):
        alt = (img.get("alt") or img.get("title") or "").strip().lower()
        if alt and len(alt) <= 25:
            return alt

    # Domain-name fallback  (katfile.ws → katfile)
    netloc = urlparse(href).netloc.lower().lstrip("www.")
    label = netloc.split(".")[0]
    return label or None


def _row_title(anchor) -> str:
    """Walk up the DOM from an <a> tag to find its chapter/volume title."""
    node = anchor.parent
    for _ in range(8):
        if node is None:
            break
        if node.name in ("tr", "li", "div", "article", "section"):
            # Prefer first <td> / <th> text
            cells = node.find_all(["td", "th"], recursive=False)
            if not cells:
                cells = node.find_all(["td", "th"])
            if cells:
                txt = cells[0].get_text(" ", strip=True)
                if txt:
                    return txt
            # Fallback: strip out all host-name noise from full row text
            txt = node.get_text(" ", strip=True)
            for noise in (
                "katfile", "rapidgator", "krakenfiles", "frdl",
                "dailyuploads", "turbobit", "cloubix", "uploady",
                "mediafire", "mega", "1fichier",
            ):
                txt = txt.replace(noise, "").replace(noise.capitalize(), "")
            txt = " ".join(txt.split())
            if txt and len(txt) < 200:
                return txt
        node = node.parent
    return "—"


def _link_matches(a_tag, label: str) -> bool:
    """Return True if this <a> tag represents the requested host."""
    href = (a_tag.get("href") or "").lower()
    text = a_tag.get_text(" ", strip=True).lower()
    # Check img alt / title attributes too
    for img in a_tag.find_all("img"):
        text += " " + (img.get("alt") or "").lower()
        text += " " + (img.get("title") or "").lower()
    domain = urlparse(href).netloc.lower()

    return label in text or label in domain or label in href


def scrape(url: str, label: str, q: queue.Queue) -> None:
    """Run in a background thread; push SSE-ready dicts into q."""
    label = label.strip().lower()

    def push(event: str, **data):
        q.put({"event": event, "data": data})

    try:
        push("status", message=f"Đang tải trang: {url}")
        resp = _fetch(url)
        resp.raise_for_status()

        soup = BeautifulSoup(resp.text, "html.parser")
        push("status", message=f"Đã tải xong — đang tìm link «{label}»…")

        count = 0
        seen: set[str] = set()

        for a in soup.find_all("a", href=True):
            href = a["href"].strip()
            if not href or href == "#" or href in seen:
                continue
            if not _link_matches(a, label):
                continue

            seen.add(href)
            title = _row_title(a)
            count += 1
            push("link", index=count, title=title, url=href)

        if count == 0:
            push("status", message=f"Không tìm thấy link nào với label «{label}». Thử label khác?")
        else:
            push("status", message=f"Hoàn thành — tìm được {count} link.")
        push("done", total=count)

    except requests.HTTPError as e:
        push("error", message=f"HTTP error: {e}")
    except requests.RequestException as e:
        push("error", message=f"Network error: {e}")
    except Exception as e:  # noqa: BLE001
        push("error", message=f"Unexpected error: {e}")
    finally:
        q.put(None)  # sentinel


# -------------------------------------------------------------------
# Flask routes
# -------------------------------------------------------------------

@app.route("/")
def index():
    return render_template("index.html")


@app.route("/hosts", methods=["POST"])
def get_hosts():
    body = request.get_json(force=True)
    url = (body.get("url") or "").strip()
    if not url:
        return jsonify(error="URL không được để trống"), 400

    try:
        resp = _fetch(url)
        resp.raise_for_status()
        soup = BeautifulSoup(resp.text, "html.parser")
        page_domain = urlparse(url).netloc.lower()

        counts: dict[str, int] = {}
        for a in soup.find_all("a", href=True):
            href = (a.get("href") or "").strip()
            if not href or href == "#":
                continue
            link_domain = urlparse(href).netloc.lower()
            if not link_domain or link_domain == page_domain:
                continue
            label = _extract_host_label(a)
            if label:
                counts[label] = counts.get(label, 0) + 1

        hosts = sorted(
            [{"label": k, "count": v} for k, v in counts.items()],
            key=lambda x: (-x["count"], x["label"]),
        )
        return jsonify(hosts=hosts)

    except requests.HTTPError as e:
        return jsonify(error=f"HTTP error: {e}"), 502
    except requests.RequestException as e:
        return jsonify(error=f"Network error: {e}"), 502
    except Exception as e:  # noqa: BLE001
        return jsonify(error=f"Lỗi: {e}"), 500


@app.route("/start", methods=["POST"])
def start():
    body = request.get_json(force=True)
    url = (body.get("url") or "").strip()
    label = (body.get("label") or "").strip()

    if not url:
        return jsonify(error="URL không được để trống"), 400
    if not label:
        return jsonify(error="Label không được để trống"), 400

    session_id = f"{id(url)}{id(label)}{threading.get_ident()}"
    q: queue.Queue = queue.Queue()
    with _queue_lock:
        _queues[session_id] = q

    threading.Thread(target=scrape, args=(url, label, q), daemon=True).start()
    return jsonify(session_id=session_id)


@app.route("/stream/<session_id>")
def stream(session_id: str):
    with _queue_lock:
        q = _queues.get(session_id)
    if q is None:
        return Response("data: {}\n\n", mimetype="text/event-stream")

    def generate():
        while True:
            item = q.get()
            if item is None:
                # Clean up and close
                with _queue_lock:
                    _queues.pop(session_id, None)
                yield "event: close\ndata: {}\n\n"
                break
            event = item.pop("event")
            yield f"event: {event}\ndata: {json.dumps(item['data'])}\n\n"

    return Response(
        generate(),
        mimetype="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "X-Accel-Buffering": "no",
        },
    )


if __name__ == "__main__":
    port = 5050
    webbrowser.open(f"http://127.0.0.1:{port}")
    app.run(host="127.0.0.1", port=port, debug=False, threaded=True)
