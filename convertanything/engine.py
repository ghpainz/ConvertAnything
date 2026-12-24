"""Dosyayı doğru motora yönlendirir ve işleri kuyruğa alır."""
from __future__ import annotations

import logging
import os
import re
import shutil
import threading
import time
import uuid
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field
from pathlib import Path

from . import documents, files, images, media
from .common import Cancelled, ConvertError, Ctx
from .formats import KIND_OF, Info, default_target, groups_for, out_ext, split_name

log = logging.getLogger("convertanything")


def inspect(path: Path, name: str) -> Info:
    _, ext = split_name(name)
    kind = KIND_OF.get(ext)
    if not kind:
        if ext:
            raise ConvertError(f".{ext} uzantısı desteklenmiyor.", f".{ext} files are not supported.")
        raise ConvertError("Dosyanın uzantısı yok.", "The file has no extension.")
    info = Info(ext=ext, kind=kind)
    try:
        if kind in ("audio", "video"):
            media.probe(path, info)
            if not info.audio and not info.video:
                raise ConvertError("Dosyada ses veya görüntü bulunamadı; bozuk olabilir.", "No audio or video found. The file may be damaged.")
            if kind == "audio" and not info.audio or kind == "video" and not info.video:
                info.kind = "video" if info.video else "audio"
        elif kind == "image":
            images.probe(path, info)
        elif kind == "font":
            files.probe_font(path, info)
        elif ext == "pdf":
            documents.probe_pdf(path, info)
    except ConvertError:
        raise
    except Exception as e:
        log.info("inceleme hatası (%s): %s", ext, e)
        raise ConvertError("Dosya açılamadı; bozuk ya da içeriği uzantısıyla uyuşmuyor.", "The file could not be opened. It may be damaged or have the wrong extension.") from e
    return info


def convert(ctx: Ctx) -> Path:
    dst = ctx.outdir / f"{ctx.stem}.{out_ext(ctx.target)}"
    allowed = {f: g["kind"] for g in groups_for(ctx.info) for f in g["formats"]}
    if ctx.target not in allowed:
        a, b = ctx.info.ext.upper(), ctx.target.upper()
        raise ConvertError(f"{a} dosyası {b} formatına çevrilemiyor.", f"{a} cannot be converted to {b}.")
    kind = ctx.info.kind
    if kind in ("audio", "video"):
        fn = {"audio": media.to_audio, "video": media.to_video, "anim": media.to_animation}[allowed[ctx.target]]
        fn(ctx, dst)
    elif kind == "image":
        images.to_image(ctx, dst)
    elif kind == "document":
        dst = documents.to_document(ctx, dst)
    elif kind == "data":
        dst = documents.to_data(ctx, dst)
    elif kind == "subtitle":
        media.to_subtitle(ctx, dst)
    elif kind == "archive":
        files.to_archive(ctx, dst)
    elif kind == "font":
        files.to_font(ctx, dst)
    if not dst.is_file():
        raise ConvertError("Çıktı dosyası oluşmadı.", "No output file was created.")
    return dst


@dataclass
class Upload:
    id: str
    name: str
    path: Path
    size: int
    info: Info
    touched: float = field(default_factory=time.time)

    def public(self) -> dict:
        groups = groups_for(self.info)
        i = self.info
        return {"id": self.id, "name": self.name, "size": self.size, "ext": i.ext, "kind": i.kind,
                "duration": i.duration, "width": i.width, "height": i.height, "pages": i.pages,
                "groups": groups, "target": default_target(i, groups)}


@dataclass
class Job:
    id: str
    upload: Upload
    ctx: Ctx
    state: str = "queued"       # queued | running | done | error | cancelled
    progress: float = 0.0
    error: dict | None = None
    out: Path | None = None
    started: float = 0.0
    ended: float = 0.0

    def public(self) -> dict:
        d = {"id": self.id, "state": self.state, "progress": round(self.progress, 4)}
        if self.state == "done" and self.out:
            d |= {"name": self.out.name, "size": self.out.stat().st_size if self.out.exists() else 0,
                  "seconds": round(self.ended - self.started, 2)}
        if self.error:
            d["error"] = self.error
        return d


class Engine:
    TTL = 2 * 3600      # iki saat dokunulmayan dosyalar silinir

    def __init__(self, root: Path):
        self.root = root
        root.mkdir(parents=True, exist_ok=True)
        cpu = os.cpu_count() or 4
        # Video işleri zaten tüm çekirdekleri/GPU'yu kullanır; hafif işler paralel gider.
        self.heavy = ThreadPoolExecutor(2, "video")
        self.light = ThreadPoolExecutor(max(2, cpu // 2), "hizli")
        self.uploads: dict[str, Upload] = {}
        self.jobs: dict[str, Job] = {}
        self.lock = threading.Lock()

    def new_upload_path(self, name: str) -> tuple[str, Path]:
        uid = uuid.uuid4().hex
        folder = self.root / uid
        folder.mkdir()
        _, ext = split_name(name)
        safe = ext if re.fullmatch(r"[a-z0-9.]{1,10}", ext) else "bin"
        return uid, folder / f"in.{safe}"

    def add(self, uid: str, name: str, path: Path) -> Upload:
        up = Upload(uid, name, path, path.stat().st_size, inspect(path, name))
        with self.lock:
            self.uploads[uid] = up
        return up

    def start(self, uid: str, target: str, quality: str) -> Job:
        up = self.uploads[uid]
        up.touched = time.time()
        jid = uuid.uuid4().hex
        outdir = up.path.parent / jid
        outdir.mkdir()
        stem = re.sub(r'[\\/:*?"<>|\x00-\x1f]', "_", split_name(up.name)[0]).strip(" .")[:120] or "dosya"
        ctx = Ctx(up.path, outdir, stem, up.info, target, quality)
        job = Job(jid, up, ctx)

        def progress(p: float) -> None:
            job.progress = p

        ctx.on_progress = progress
        with self.lock:
            self.jobs[jid] = job
        heavy = up.info.kind == "video" and target not in media.AUDIO_COPY and target not in media.LOSSLESS
        (self.heavy if heavy else self.light).submit(self._run, job)
        return job

    def _run(self, job: Job) -> None:
        if job.ctx.cancelled.is_set():
            job.state = "cancelled"
            return
        job.started, job.state = time.time(), "running"
        try:
            job.out = convert(job.ctx)
            job.ctx.check()
            job.progress, job.ended, job.state = 1.0, time.time(), "done"
        except Cancelled:
            job.state = "cancelled"
        except ConvertError as e:
            job.error, job.state = e.text, "error"
        except Exception:
            log.exception("beklenmeyen hata")
            job.error, job.state = ConvertError("Beklenmeyen bir hata oldu. Ayrıntı sunucu penceresinde.",
                                                "Something went wrong. See the server window for details.").text, "error"
        finally:
            job.upload.touched = time.time()
            if job.state == "cancelled":
                shutil.rmtree(job.ctx.outdir, ignore_errors=True)

    def cancel(self, jid: str) -> None:
        if job := self.jobs.get(jid):
            job.ctx.cancel()

    def remove(self, uid: str) -> None:
        with self.lock:
            up = self.uploads.pop(uid, None)
            mine = [j for j in self.jobs.values() if j.upload.id == uid]
            for j in mine:
                self.jobs.pop(j.id, None)
        for j in mine:
            j.ctx.cancel()
        if up:
            for _ in range(10):         # Windows: süreç kapanana dek dosya kilitli kalabilir
                shutil.rmtree(up.path.parent, ignore_errors=True)
                if not up.path.parent.exists():
                    break
                time.sleep(0.2)

    def sweep(self) -> None:
        now = time.time()
        busy = {j.upload.id for j in list(self.jobs.values()) if j.state in ("queued", "running")}
        for up in list(self.uploads.values()):
            if up.id not in busy and now - up.touched > self.TTL:
                self.remove(up.id)

    def close(self) -> None:
        for j in list(self.jobs.values()):
            j.ctx.cancel()
        self.heavy.shutdown(wait=True, cancel_futures=True)
        self.light.shutdown(wait=True, cancel_futures=True)
        shutil.rmtree(self.root, ignore_errors=True)
