"""Arşivler ve fontlar."""
from __future__ import annotations

import shutil
import tarfile
import zipfile
from pathlib import Path

from .common import ConvertError, Ctx
from .formats import Info

MAX_UNPACKED = 20 * 1024**3     # açılınca diski dolduran arşivlere karşı


def _guard(total: int, where: Path) -> None:
    if total > MAX_UNPACKED or total > shutil.disk_usage(where).free * 0.8:
        raise ConvertError("Arşivin açılmış hali çok büyük.", "The archive is too large once unpacked.")


def _extract(ctx: Ctx, to: Path) -> None:
    ext = ctx.info.ext
    if ext == "zip":
        with zipfile.ZipFile(ctx.src) as z:
            items = z.infolist()
            if any(i.flag_bits & 1 for i in items):
                raise ConvertError("Bu arşiv parola korumalı.", "This archive is password protected.")
            _guard(sum(i.file_size for i in items), to)
            for n, i in enumerate(items):
                z.extract(i, to)
                ctx.progress(0.5 * (n + 1) / len(items))
    elif ext == "7z":
        import py7zr
        with py7zr.SevenZipFile(ctx.src) as z:
            if z.needs_password():
                raise ConvertError("Bu arşiv parola korumalı.", "This archive is password protected.")
            _guard(z.archiveinfo().uncompressed or 0, to)
            z.extractall(to)
    else:
        with tarfile.open(ctx.src) as t:
            total = 0
            for m in t:
                ctx.check()
                total += m.size
                _guard(total, to)
                t.extract(m, to, filter="data")
    ctx.progress(0.5)


def to_archive(ctx: Ctx, dst: Path) -> None:
    box = ctx.outdir / "_x"
    box.mkdir()
    try:
        try:
            _extract(ctx, box)
        except (zipfile.BadZipFile, tarfile.TarError, EOFError) as e:
            raise ConvertError("Arşiv bozuk veya desteklenmeyen bir yapıda.", "The archive is damaged or uses an unsupported layout.") from e
        paths = sorted(box.rglob("*"))
        if ctx.target == "zip":
            level = ctx.pick(6, 6, 9)
            with zipfile.ZipFile(dst, "w", zipfile.ZIP_DEFLATED, compresslevel=level) as z:
                for n, p in enumerate(paths):
                    z.write(p, p.relative_to(box))
                    ctx.progress(0.5 + 0.5 * n / len(paths))
        elif ctx.target == "7z":
            import py7zr
            with py7zr.SevenZipFile(dst, "w") as z:
                for n, p in enumerate(paths):
                    z.write(p, p.relative_to(box).as_posix())
                    ctx.progress(0.5 + 0.5 * n / len(paths))
        else:
            mode = {"tar": "w", "tar.gz": "w:gz", "tar.bz2": "w:bz2", "tar.xz": "w:xz"}[ctx.target]
            with tarfile.open(dst, mode) as t:
                for n, p in enumerate(paths):
                    t.add(p, p.relative_to(box).as_posix(), recursive=False)
                    ctx.progress(0.5 + 0.5 * n / len(paths))
    finally:
        shutil.rmtree(box, ignore_errors=True)


def probe_font(path: Path, info: Info) -> Info:
    from fontTools.ttLib import TTFont
    with TTFont(path, lazy=True) as f:
        info.sfnt = "otf" if f.sfntVersion == "OTTO" else "ttf"
    return info


def to_font(ctx: Ctx, dst: Path) -> None:
    from fontTools.ttLib import TTFont
    with TTFont(ctx.src) as f:
        f.flavor = ctx.target if ctx.target in ("woff", "woff2") else None
        ctx.progress(0.4)
        f.save(dst)
