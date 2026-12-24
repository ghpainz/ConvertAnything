"""Web sunucusu: arayüzü sunar, dosyaları akış halinde alır ve verir."""
from __future__ import annotations

import asyncio
import contextlib
import json
import os
import shutil
import socket
import tempfile
import threading
import webbrowser
import zipfile
from pathlib import Path
from urllib.parse import unquote

import uvicorn
from starlette.applications import Starlette
from starlette.background import BackgroundTask
from starlette.concurrency import run_in_threadpool
from starlette.middleware import Middleware
from starlette.middleware.trustedhost import TrustedHostMiddleware
from starlette.requests import ClientDisconnect, Request
from starlette.responses import FileResponse, JSONResponse, Response
from starlette.routing import Mount, Route
from starlette.staticfiles import StaticFiles

from . import formats as F
from . import media
from .common import ConvertError
from .engine import Engine

WEB = Path(__file__).resolve().parent.parent / "web"
HOST = os.environ.get("CA_HOST", "127.0.0.1")
PORT = int(os.environ.get("CA_PORT", "8420"))
MAX_BYTES = int(float(os.environ.get("CA_MAX_GB", "10")) * 1024**3)

engine: Engine


def fail(tr: str, en: str, code: int = 400) -> JSONResponse:
    return JSONResponse({"error": {"tr": tr, "en": en}}, code)


def same_site(req: Request) -> bool:
    """Başka bir web sitesinin bu sunucuya istek atmasını engeller."""
    return req.headers.get("x-convert") == "1"


async def upload(req: Request) -> Response:
    if not same_site(req):
        return fail("Geçersiz istek.", "Invalid request.", 403)
    name = Path(unquote(req.headers.get("x-file-name", ""))).name[:255]
    if not name:
        return fail("Dosya adı eksik.", "The file name is missing.")
    if int(req.headers.get("content-length") or 0) > MAX_BYTES:
        gb = f"{MAX_BYTES / 1024**3:g} GB"
        return fail(f"Dosya çok büyük (en fazla {gb}).", f"The file is too large (limit {gb}).", 413)
    uid, path = engine.new_upload_path(name)
    try:
        total = 0
        with path.open("wb", buffering=0) as f:
            buf = bytearray()
            async for chunk in req.stream():
                total += len(chunk)
                if total > MAX_BYTES:
                    raise ConvertError("Dosya çok büyük.", "The file is too large.")
                buf += chunk
                if len(buf) >= 4 << 20:
                    await run_in_threadpool(f.write, bytes(buf))
                    buf.clear()
            f.write(buf)
        if not total:
            raise ConvertError("Dosya boş.", "The file is empty.")
        up = await run_in_threadpool(engine.add, uid, name, path)
        return JSONResponse(up.public())
    except (ConvertError, ClientDisconnect) as e:
        await run_in_threadpool(shutil.rmtree, path.parent, True)
        if isinstance(e, ConvertError):
            return fail(**e.text)
        return fail("Yükleme yarıda kesildi.", "The upload was interrupted.")


async def formats(_req: Request) -> Response:
    """Arayüzün dosya eklenmeden de gösterebileceği format listesi."""
    ins = {"video": F.VIDEO_IN, "audio": F.AUDIO_IN, "image": F.IMAGE_IN, "document": ["pdf", *F.DOC_IN],
           "data": F.DATA, "subtitle": F.SUB_IN, "archive": F.ARCHIVE_OUT, "font": F.FONT}
    out = {}
    for kind, exts in ins.items():
        sample = F.Info(ext="", kind=kind, video="h264", audio="aac")
        groups = F.groups_for(sample)
        out[kind] = {"label": F.KIND_LABELS[kind], "in": exts, "groups": groups, "target": F.DEFAULTS[kind][0]}
    return JSONResponse(out)


async def start(req: Request) -> Response:
    if not same_site(req):
        return fail("Geçersiz istek.", "Invalid request.", 403)
    try:
        body = json.loads(await req.body())
        uid, target, quality = body["file"], str(body["target"]), body.get("quality", "high")
    except (ValueError, KeyError, TypeError):
        return fail("Geçersiz istek.", "Invalid request.")
    if uid not in engine.uploads:
        return fail("Dosyanın süresi dolmuş; tekrar ekle.", "The file has expired. Add it again.", 404)
    if quality not in ("high", "balanced", "small"):
        return fail("Geçersiz kalite.", "Invalid quality.")
    return JSONResponse(engine.start(uid, target, quality).public())


async def status(req: Request) -> Response:
    ids = req.query_params.get("ids", "").split(",")
    return JSONResponse({i: engine.jobs[i].public() if i in engine.jobs else
                         {"id": i, "state": "error", "progress": 0, "error": {"tr": "İş bulunamadı.", "en": "The job was not found."}}
                         for i in ids if i})


async def cancel(req: Request) -> Response:
    if not same_site(req):
        return fail("Geçersiz istek.", "Invalid request.", 403)
    engine.cancel(req.path_params["id"])
    return Response(status_code=204)


async def remove(req: Request) -> Response:
    if not same_site(req):
        return fail("Geçersiz istek.", "Invalid request.", 403)
    await run_in_threadpool(engine.remove, req.path_params["id"])
    return Response(status_code=204)


async def download(req: Request) -> Response:
    job = engine.jobs.get(req.path_params["id"])
    if not job or job.state != "done" or not job.out or not job.out.exists():
        return fail("Dosya bulunamadı veya süresi doldu.", "The file was not found or has expired.", 404)
    return FileResponse(job.out, filename=job.out.name, media_type="application/octet-stream")


async def download_all(req: Request) -> Response:
    jobs = [engine.jobs[i] for i in req.query_params.get("ids", "").split(",") if i in engine.jobs]
    jobs = [j for j in jobs if j.state == "done" and j.out and j.out.exists()]
    if not jobs:
        return fail("İndirilecek dosya yok.", "There is nothing to download.", 404)
    fd, tmp = tempfile.mkstemp(".zip", dir=engine.root)
    os.close(fd)

    def build() -> None:
        used: set[str] = set()
        with zipfile.ZipFile(tmp, "w", zipfile.ZIP_STORED) as z:    # içerik zaten sıkıştırılmış
            for j in jobs:
                name, n = j.out.name, 2
                while name.lower() in used:
                    name, n = f"{j.out.stem} ({n}){j.out.suffix}", n + 1
                used.add(name.lower())
                z.write(j.out, name)

    await run_in_threadpool(build)
    return FileResponse(tmp, filename="ConvertAnything.zip", media_type="application/zip",
                        background=BackgroundTask(lambda: Path(tmp).unlink(missing_ok=True)))


class Static(StaticFiles):
    def file_response(self, *a, **k):
        r = super().file_response(*a, **k)
        r.headers["Cache-Control"] = "no-cache"
        return r


@contextlib.asynccontextmanager
async def lifespan(_app):
    global engine
    # Pencere çarpıdan kapatıldıysa önceki oturumun geçici dosyaları kalmış olabilir
    prefix = f"convertanything-{PORT}-"
    for old in Path(tempfile.gettempdir()).glob(prefix + "*"):
        shutil.rmtree(old, ignore_errors=True)
    engine = Engine(Path(tempfile.mkdtemp(prefix=prefix)))
    # GPU denetimi ilk işi bekletmesin
    threading.Thread(target=lambda: [media.has_gpu(c) for c in ("h264_nvenc", "av1_nvenc")], daemon=True).start()

    async def sweeper():
        while True:
            await asyncio.sleep(300)
            await run_in_threadpool(engine.sweep)

    task = asyncio.create_task(sweeper())
    yield
    task.cancel()
    await run_in_threadpool(engine.close)


local = HOST in ("127.0.0.1", "localhost")
hosts = ["127.0.0.1", "localhost"] if local else os.environ.get("CA_ALLOWED_HOSTS", "*").split(",")

app = Starlette(lifespan=lifespan, middleware=[Middleware(TrustedHostMiddleware, allowed_hosts=hosts)], routes=[
    Route("/api/formats", formats),
    Route("/api/files", upload, methods=["PUT"]),
    Route("/api/files/{id}", remove, methods=["DELETE"]),
    Route("/api/jobs", start, methods=["POST"]),
    Route("/api/jobs", status, methods=["GET"]),
    Route("/api/jobs/{id}", cancel, methods=["DELETE"]),
    Route("/api/jobs/{id}/download", download),
    Route("/api/zip", download_all),
    Mount("/", Static(directory=WEB, html=True)),
])


def main() -> None:
    url = f"http://127.0.0.1:{PORT}"
    with socket.socket() as probe:
        if probe.connect_ex(("127.0.0.1", PORT)) == 0:      # zaten açık: ikinci kopya yerine onu göster
            print(f"\n  ConvertAnything zaten çalışıyor: {url}\n", flush=True)
            if os.environ.get("CA_NO_BROWSER") != "1":
                webbrowser.open(url)
            return
    print(f"\n  ConvertAnything çalışıyor: {url}\n  Kapatmak için bu pencereyi kapat veya Ctrl+C.\n", flush=True)
    if local and os.environ.get("CA_NO_BROWSER") != "1":
        threading.Timer(1.0, webbrowser.open, [url]).start()
    uvicorn.run(app, host=HOST, port=PORT, log_level="warning")


if __name__ == "__main__":
    main()
