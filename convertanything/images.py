"""Görseller: Pillow, HEIC/JXL eklentileri, SVG ve kamera RAW."""
from __future__ import annotations

import io
from pathlib import Path

from PIL import Image, ImageCms, ImageOps, ImageSequence

from . import media
from .common import ConvertError, Ctx
from .formats import RAW_IN, Info

try:
    import pillow_heif
    pillow_heif.register_heif_opener()
except ImportError:
    pass
try:
    import pillow_jxl  # noqa: F401  (Pillow'a kendini kaydeder)
except ImportError:
    pass

Image.MAX_IMAGE_PIXELS = 400_000_000

PIL_NAME = {"jpg": "JPEG", "png": "PNG", "webp": "WEBP", "avif": "AVIF", "heic": "HEIF", "jxl": "JXL",
            "gif": "GIF", "tiff": "TIFF", "bmp": "BMP", "ico": "ICO", "pdf": "PDF", "jp2": "JPEG2000",
            "tga": "TGA", "icns": "ICNS", "qoi": "QOI", "ppm": "PPM", "pcx": "PCX", "dds": "DDS"}
ALPHA = {"png", "webp", "avif", "heic", "jxl", "gif", "tiff", "ico", "jp2", "tga", "icns", "qoi", "dds"}
KEEPS_ICC = {"jpg", "png", "webp", "avif", "heic", "jxl", "tiff"}
KEEPS_EXIF = {"jpg", "png", "webp", "avif", "heic", "jxl", "tiff"}


def open_image(path: Path, ext: str) -> Image.Image:
    if ext == "svg":
        import resvg_py
        svg = path.read_text("utf-8", "replace")
        png = bytes(resvg_py.svg_to_bytes(svg_string=svg))
        im = Image.open(io.BytesIO(png))
        longest = max(im.size)
        if longest < 2048:          # vektör: küçük simgeler keskin çıksın
            zoom = max(1, round(2048 / longest))
            im = Image.open(io.BytesIO(bytes(resvg_py.svg_to_bytes(svg_string=svg, zoom=zoom))))
        return im
    if ext in RAW_IN:
        import rawpy
        with rawpy.imread(str(path)) as raw:
            return Image.fromarray(raw.postprocess(use_camera_wb=True))
    return Image.open(path)


def probe(path: Path, info: Info) -> Info:
    if info.ext == "svg" or info.ext in RAW_IN:
        return info
    with Image.open(path) as im:
        info.width, info.height = im.size
        info.animated = getattr(im, "n_frames", 1) > 1 and info.ext in ("gif", "webp", "apng", "png", "avif")
    return info


def _to_srgb(im: Image.Image) -> Image.Image:
    """CMYK gibi modları, varsa ICC profilini kullanarak RGB'ye çevirir."""
    icc = im.info.get("icc_profile")
    if icc and im.mode in ("CMYK", "LAB"):
        try:
            return ImageCms.profileToProfile(im, ImageCms.ImageCmsProfile(io.BytesIO(icc)),
                                             ImageCms.createProfile("sRGB"), outputMode="RGB")
        except ImageCms.PyCMSError:
            pass
    return im.convert("RGB")


def normalise(im: Image.Image, target: str) -> tuple[Image.Image, bytes | None, bytes | None]:
    im = ImageOps.exif_transpose(im)
    icc, exif = im.info.get("icc_profile"), im.info.get("exif")
    if im.mode in ("I;16", "I;16B", "I;16L", "I", "F"):
        if target in ("png", "tiff") and im.mode.startswith("I;16"):
            return im, icc, exif
        lo, hi = im.getextrema()
        span = 65535 if im.mode.startswith("I") and hi > 255 else (hi if hi > 1 else 1)
        im = im.convert("F").point(lambda v: v * (255.0 / span)).convert("L")
    if im.mode in ("CMYK", "LAB", "YCbCr", "HSV"):
        im, icc = _to_srgb(im), None
    has_alpha = im.mode in ("RGBA", "LA", "PA", "La", "RGBa") or "transparency" in im.info
    if has_alpha and target in ALPHA:
        im = im.convert("RGBA")
    elif has_alpha:                 # saydamlık desteklenmiyor: siyah yerine beyaz zemin
        rgba = im.convert("RGBA")
        flat = Image.new("RGB", rgba.size, "white")
        flat.paste(rgba, mask=rgba.getchannel("A"))
        im = flat
    elif im.mode not in ("RGB", "L") or target in ("qoi", "heic", "jxl", "avif", "webp", "dds", "icns"):
        im = im.convert("RGB")
    return im, icc, exif


def save_args(ctx: Ctx, target: str) -> dict:
    q = ctx.pick
    match target:
        case "jpg":
            return {"quality": q(95, 85, 65), "subsampling": q(0, 2, 2), "optimize": True, "progressive": True}
        case "webp":
            return {"quality": q(92, 80, 60), "method": 4}
        case "avif":
            return {"quality": q(85, 65, 45), "speed": 6, "subsampling": q("4:4:4", "4:2:0", "4:2:0")}
        case "heic":
            return {"quality": q(90, 70, 45)}
        case "jxl":
            return {"quality": q(95, 85, 65)}
        case "png":
            return {"compress_level": q(6, 6, 9)}
        case "tiff":
            return {"compression": "tiff_lzw"}
        case "jp2":
            return {"quality_mode": "rates", "quality_layers": [q(4, 12, 30)]}
        case "pdf":
            return {"resolution": 150.0, "quality": q(95, 85, 65)}
        case "tga":
            return {"compression": "tga_rle"}
    return {}


def to_image(ctx: Ctx, dst: Path) -> None:
    if ctx.info.animated and ctx.target in ("gif", "webp", "apng", "mp4", "webm", "mov", "mkv"):
        return _animated(ctx, dst)
    target = "png" if ctx.target == "apng" else ctx.target
    try:
        im = open_image(ctx.src, ctx.info.ext)
        ctx.progress(0.2)
        if target == "pdf" and getattr(im, "n_frames", 1) > 1 and ctx.info.ext == "tiff":
            pages = [normalise(p.copy(), "pdf")[0] for p in ImageSequence.Iterator(im)]
            pages[0].save(dst, "PDF", save_all=True, append_images=pages[1:], **save_args(ctx, "pdf"))
            return
        im, icc, exif = normalise(im, target)
    except ConvertError:
        raise
    except (OSError, SyntaxError, ValueError) as e:
        raise ConvertError("Görsel okunamadı; dosya bozuk olabilir.", "The image could not be read. It may be damaged.") from e
    ctx.progress(0.5)
    kw = save_args(ctx, target)
    if icc and target in KEEPS_ICC:
        kw["icc_profile"] = icc
    if exif and target in KEEPS_EXIF:
        kw["exif"] = exif
    if target in ("ico", "icns"):   # kare olmalı; kenarları saydam doldur
        side = max(im.size)
        square = Image.new("RGBA", (side, side), (0, 0, 0, 0))
        square.paste(im.convert("RGBA"), ((side - im.width) // 2, (side - im.height) // 2))
        im = square
        if target == "ico":
            im = im.resize((256, 256), Image.Resampling.LANCZOS) if side != 256 else im
            kw["sizes"] = [(s, s) for s in (16, 24, 32, 48, 64, 128, 256)]
        else:
            im = im.resize((1024, 1024), Image.Resampling.LANCZOS)
    if target == "gif" and im.mode == "RGB":
        im = im.quantize(256, dither=Image.Dither.FLOYDSTEINBERG)
    im.save(dst, PIL_NAME[target], **kw)


def _animated(ctx: Ctx, dst: Path) -> None:
    """Hareketli GIF/WebP/APNG. ffmpeg WebP okuyamadığı için önce APNG'ye açılır."""
    src = ctx.src
    if ctx.info.ext in ("webp", "avif"):
        src = ctx.outdir / "_frames.png"
        with Image.open(ctx.src) as im:
            frames, times = [], []
            for f in ImageSequence.Iterator(im):
                f.load()                      # süre bilgisi yüklemeden sonra güncellenir
                frames.append(f.convert("RGBA"))
                times.append(f.info.get("duration", 100) or 100)
                ctx.progress(0.3 * len(frames) / im.n_frames)
        frames[0].save(src, "PNG", save_all=True, append_images=frames[1:], duration=times, loop=0,
                       compress_level=1)
    info = media.probe(src, Info(ext="apng", kind="image"))
    if not info.duration:
        with Image.open(src) as im:
            info.duration = sum(f.info.get("duration", 0) for f in ImageSequence.Iterator(im)) / 1000
    orig, ctx.src, ctx.info = (ctx.src, ctx.info), src, info
    try:
        (media.to_animation if ctx.target in ("gif", "webp", "apng") else media.to_video)(ctx, dst)
    finally:
        ctx.src, ctx.info = orig
        if src != orig[0]:
            src.unlink(missing_ok=True)
