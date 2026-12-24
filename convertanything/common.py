"""Motorların paylaştığı küçük parçalar."""
from __future__ import annotations

import os
import subprocess
import threading
import zipfile
from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable

from .formats import Info

NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0)


class ConvertError(Exception):
    """Kullanıcıya gösterilebilecek hata: Türkçe ve İngilizce metniyle."""

    def __init__(self, tr: str, en: str | None = None):
        super().__init__(tr)
        self.text = {"tr": tr, "en": en or tr}


class Cancelled(Exception):
    pass


@dataclass
class Ctx:
    src: Path
    outdir: Path            # yalnızca bu işe ait boş klasör
    stem: str               # kullanıcıya görünen ad (uzantısız)
    info: Info
    target: str
    quality: str            # high | balanced | small
    on_progress: Callable[[float], None] = lambda p: None
    cancelled: threading.Event = field(default_factory=threading.Event)
    proc: subprocess.Popen | None = None

    def pick(self, high, balanced, small):
        return {"high": high, "balanced": balanced, "small": small}[self.quality]

    def check(self) -> None:
        if self.cancelled.is_set():
            raise Cancelled()

    def progress(self, p: float) -> None:
        self.check()
        self.on_progress(max(0.0, min(0.995, p)))

    def cancel(self) -> None:
        self.cancelled.set()
        p = self.proc
        if p and p.poll() is None:
            p.kill()

    def run(self, cmd: list, timeout: float = 600, quiet: bool = False) -> None:
        """Dış program çalıştırır; iptal edilirse öldürür. quiet: çıktıyı hiç tutma
        (tarayıcı, kendisi kapandıktan sonra da log dosyasını açık bırakıyor)."""
        self.check()
        log = self.outdir / "_run.log"
        with open(os.devnull if quiet else log, "wb") as fh:
            self.proc = subprocess.Popen([str(c) for c in cmd], stdin=subprocess.DEVNULL, stdout=fh,
                                         stderr=subprocess.STDOUT, creationflags=NO_WINDOW)
            try:
                code = self.proc.wait(timeout)
            except subprocess.TimeoutExpired:
                self.proc.kill()
                self.proc.wait()
                raise ConvertError("Dönüştürme çok uzun sürdü ve durduruldu.", "The conversion took too long and was stopped.") from None
        text = "" if quiet else log.read_text("utf-8", "replace").strip()
        log.unlink(missing_ok=True)
        self.check()
        if code:
            if text:
                raise ConvertError(text.splitlines()[-1][:300])
            raise ConvertError(f"Araç {code} koduyla kapandı.", f"The tool exited with code {code}.")


def zip_files(files: list[Path], dst: Path, compress: bool = False) -> Path:
    mode = zipfile.ZIP_DEFLATED if compress else zipfile.ZIP_STORED
    with zipfile.ZipFile(dst, "w", mode) as z:
        for f in files:
            z.write(f, f.name)
    for f in files:
        f.unlink()
    return dst


def read_text(path: Path) -> str:
    """Eski Türkçe Windows dosyaları dahil, metni doğru kodlamayla okur."""
    raw = path.read_bytes()
    if raw.startswith((b"\xff\xfe", b"\xfe\xff")):
        return raw.decode("utf-16").replace("\r\n", "\n")
    for enc in ("utf-8-sig", "cp1254"):
        try:
            return raw.decode(enc).replace("\r\n", "\n")
        except UnicodeDecodeError:
            pass
    return raw.decode("latin-1").replace("\r\n", "\n")
