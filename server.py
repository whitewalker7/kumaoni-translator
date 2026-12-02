import asyncio
import json
import re
import time
from collections import OrderedDict
from contextlib import asynccontextmanager
from pathlib import Path

from starlette.applications import Starlette
from starlette.responses import FileResponse, HTMLResponse, JSONResponse, RedirectResponse, Response
from starlette.routing import Route

from translate import Translator
from hearing import FORMATS, transcribe
from voice import synthesize
from english import to_hindi


ROOT = Path(__file__).resolve().parent
WEB_DIR = ROOT / "web"
PREFIX = "/kumaoni"
ASSETS = {"app.js", "style.css", "mountains.jpg", "share-card.jpg", "icon.png"}
PUBLIC_DOMAIN = "kumaoni.xyz"


class DemoLimit:
    """A small, in-memory request budget for the single CPU model worker."""

    def __init__(self):
        self.visitors = OrderedDict()

    def retry_after(self, visitor):
        now = time.monotonic()
        while self.visitors and next(iter(self.visitors.values()))[0] <= now - 60:
            self.visitors.popitem(last=False)
        window = self.visitors.get(visitor)
        if window is None:
            if len(self.visitors) >= 4096:
                return 60
            self.visitors[visitor] = [now, 1]
        elif window[1] >= 24:
            return max(1, int(window[0] + 61 - now))
        else:
            window[1] += 1
        return 0


@asynccontextmanager
async def lifespan(app):
    app.state.limits = DemoLimit()
    app.state.inflight = 0
    app.state.model_lock = asyncio.Lock()
    app.state.model = Translator()
    yield


async def redirect(request):
    return RedirectResponse(PREFIX + "/")


async def page(request):
    if request.url.hostname in {PUBLIC_DOMAIN, "www." + PUBLIC_DOMAIN}:
        base = "https://" + PUBLIC_DOMAIN + "/"
    else:
        base = "https://aryavarta.fun/kumaoni/"
    html = (WEB_DIR / "index.html").read_text().replace("__PUBLIC_BASE__", base)
    return HTMLResponse(html, headers={
        "Cache-Control": "no-store", "Referrer-Policy": "no-referrer",
        "X-Content-Type-Options": "nosniff", "Permissions-Policy": "microphone=(self), camera=()",
        "Content-Security-Policy": "default-src 'self'; img-src 'self' data:; media-src 'self' blob:; "
            "object-src 'none'; frame-ancestors 'none'; base-uri 'none'; form-action 'none'",
    })


async def asset(request):
    name = request.path_params["name"]
    if name not in ASSETS:
        return JSONResponse({"error": "File not found."}, status_code=404)
    return FileResponse(WEB_DIR / name, headers={"Cache-Control": "no-cache"})


async def health(request):
    return reply({"status": "ready"})


def reply(data, status=200):
    return JSONResponse(data, status_code=status, headers={"Cache-Control": "no-store"})


async def read_body(request, limit):
    body = bytearray()
    async for chunk in request.stream():
        if len(body) + len(chunk) > limit:
            return None
        body.extend(chunk)
    return body


def read_text(body, limit, language):
    try:
        data = json.loads(body)
    except (ValueError, RecursionError) as exc:
        raise ValueError("The request could not be read.") from exc
    line = data.get("text") if isinstance(data, dict) else None
    if not isinstance(line, str) or not 1 <= len(line.strip()) <= limit:
        raise ValueError(f"Enter 1–{limit} characters.")
    if language == "en" and not re.search("[A-Za-z]", line):
        raise ValueError("Please enter an English line.")
    if language != "en" and not re.search(r"[\u0904-\u0939\u0958-\u0961]", line):
        raise ValueError("Please write your line in Devanagari.")
    return line.strip()


async def api(request):
    state = request.app.state
    action = request.path_params["action"]
    if action not in {"translate", "transcribe", "speak"}:
        return reply({"error": "Unknown action."}, 404)
    language = request.query_params.get("lang", "hi")
    if language not in {"hi", "en"}:
        return reply({"error": "Choose Hindi or English for input."}, 422)
    media_type = request.headers.get("content-type", "").split(";")[0].strip().lower()
    audio_input = action == "transcribe"
    if audio_input and media_type not in FORMATS:
        return reply({"error": "This recording format is unsupported."}, 415)
    if not audio_input and media_type != "application/json":
        return reply({"error": "Send the line as JSON."}, 415)
    # Only the loopback-bound tunnel feeds this port. Cloudflare sets this
    # header at the edge and uvicorn does not trust incoming proxy headers.
    visitor = request.headers.get("cf-connecting-ip") or request.client.host
    retry = state.limits.retry_after(visitor)
    if retry:
        return JSONResponse({"error": f"Please try again in {retry} seconds."}, 429,
                            headers={"Retry-After": str(retry), "Cache-Control": "no-store"})
    body = await read_body(request, 2_000_000 if audio_input else 8192)
    if body is None:
        return reply({"error": "That line is too long. Try a shorter one."}, 413)
    if not audio_input:
        try:
            line = read_text(body, 1200 if action == "speak" else 280, "kfy" if action == "speak" else language)
        except ValueError as exc:
            return reply({"error": str(exc)}, 422)
    if state.inflight >= 4:
        return reply({"error": "The translator is busy. Please try again in a moment."}, 429)
    state.inflight += 1
    try:
        try:
            await asyncio.wait_for(state.model_lock.acquire(), timeout=15)
        except TimeoutError:
            return reply({"error": "Another line is processing. Try again in a moment."}, 429)
        try:
            if audio_input:
                transcript = await asyncio.to_thread(transcribe, body, media_type, language)
                return reply({"text": transcript})
            if action == "speak":
                wav = await asyncio.to_thread(synthesize, line)
                return Response(wav, media_type="audio/wav", headers={"Cache-Control": "no-store"})
            hindi = await asyncio.to_thread(to_hindi, line) if language == "en" else line
            result = await asyncio.to_thread(state.model.translate, hindi, short_input=True)
            return reply({"translation": result, "hindi": hindi})
        finally:
            state.model_lock.release()
    except ValueError as exc:
        return reply({"error": str(exc)}, 422)
    finally:
        state.inflight -= 1


routes = [Route(PREFIX, redirect)]
for prefix in ("", PREFIX):
    routes.extend([
        Route(prefix + "/", page),
        Route(prefix + "/healthz", health),
        Route(prefix + "/api/{action}", api, methods=["POST"]),
        Route(prefix + "/{name}", asset),
    ])
app = Starlette(lifespan=lifespan, routes=routes)
