"""Format kayıt defteri: hangi uzantı hangi türe girer, neye dönüşebilir."""
from __future__ import annotations

from dataclasses import dataclass, field


@dataclass
class Info:
    """Yüklenen dosya hakkında bildiklerimiz."""
    ext: str
    kind: str
    duration: float = 0.0
    video: str | None = None      # video codec
    audio: str | None = None      # ses codec
    pix_fmt: str = ""
    width: int = 0
    height: int = 0
    fps: float = 0.0
    cover: str | None = None      # albüm kapağı codec'i
    pages: int = 0
    animated: bool = False
    sfnt: str = ""                # fontlar: ttf | otf
    extra: dict = field(default_factory=dict)


ALIASES = {
    "jpeg": "jpg", "jfif": "jpg", "jpe": "jpg", "tif": "tiff", "heif": "heic", "hif": "heic",
    "htm": "html", "xhtml": "html", "markdown": "md", "mdown": "md", "yml": "yaml",
    "oga": "ogg", "aif": "aiff", "aifc": "aiff", "mpeg": "mpg", "mpe": "mpg",
    "tgz": "tar.gz", "tbz2": "tar.bz2", "txz": "tar.xz", "j2k": "jp2", "jpx": "jp2",
    "text": "txt", "log": "txt", "latex": "tex", "ndjson": "jsonl", "xlsm": "xlsx",
}

AUDIO_OUT = ["mp3", "wav", "flac", "m4a", "ogg", "opus", "aac", "wma", "aiff", "alac",
             "ac3", "mp2", "amr", "wv", "tta", "caf", "au", "mka"]
AUDIO_IN = AUDIO_OUT + ["ape", "m4b", "m4r", "weba", "dsf", "dff", "mpc", "ra", "shn", "tak",
                        "dts", "eac3", "awb", "gsm", "voc", "w64", "spx", "3ga"]

VIDEO_OUT = ["mp4", "mkv", "webm", "mov", "avi", "wmv", "flv", "m4v", "mpg", "ts", "3gp", "ogv"]
VIDEO_ANIM = ["gif", "webp", "apng"]
VIDEO_IN = VIDEO_OUT + ["mts", "m2ts", "mxf", "asf", "rm", "rmvb", "divx", "f4v", "3g2", "vob",
                        "dv", "wtv", "m2v", "mjpeg", "y4m"]

IMAGE_OUT = ["jpg", "png", "webp", "avif", "heic", "jxl", "gif", "tiff", "bmp", "ico", "pdf",
             "jp2", "tga", "icns", "qoi", "ppm", "pcx", "dds"]
RAW_IN = ["cr2", "cr3", "nef", "arw", "dng", "orf", "rw2", "raf", "pef", "srw"]
IMAGE_IN = [f for f in IMAGE_OUT if f != "pdf"] + ["apng", "svg", "psd", "pgm", "pbm", "xbm",
                                                   "cur"] + RAW_IN

DOC_OUT = ["pdf", "docx", "html", "md", "txt", "epub", "odt", "rtf", "pptx", "tex", "rst", "org",
           "fb2"]
DOC_IN = ["docx", "html", "md", "txt", "epub", "odt", "rtf", "tex", "rst", "org", "fb2", "ipynb",
          "pptx"]
PDF_OUT = ["docx", "jpg", "png", "txt", "html", "md", "epub", "odt", "rtf"]

DATA = ["xlsx", "csv", "json", "xml", "yaml", "tsv", "jsonl"]
DATA_OUT = DATA + ["html", "md", "pdf"]

SUB = ["srt", "vtt", "ass", "ssa", "ttml", "lrc"]
SUB_OUT = SUB + ["txt"]
SUB_IN = SUB + ["sub", "sbv", "smi"]

ARCHIVE_OUT = ["zip", "7z", "tar", "tar.gz", "tar.bz2", "tar.xz"]
FONT = ["ttf", "otf", "woff", "woff2"]

KIND_LABELS = {
    "audio": "Ses", "video": "Video", "anim": "Hareketli", "image": "Görsel", "document": "Belge",
    "data": "Tablo ve veri", "subtitle": "Altyazı", "archive": "Arşiv", "font": "Font",
}

KIND_OF: dict[str, str] = {}
for _kind, _exts in (("archive", ARCHIVE_OUT), ("font", FONT), ("subtitle", SUB_IN), ("data", DATA),
                     ("document", DOC_IN + ["pdf"]), ("image", IMAGE_IN), ("video", VIDEO_IN),
                     ("audio", AUDIO_IN)):
    for _e in _exts:
        KIND_OF[_e] = _kind


def split_name(name: str) -> tuple[str, str]:
    """'a.b.tar.gz' -> ('a.b', 'tar.gz'); uzantı kanonik hale getirilir."""
    low = name.lower()
    for comp in ("tar.gz", "tar.bz2", "tar.xz"):
        if low.endswith("." + comp):
            return name[: -len(comp) - 1], comp
    stem, dot, ext = name.rpartition(".")
    if not dot or not stem:
        return name, ""
    ext = ext.lower()
    return stem, ALIASES.get(ext, ext)


def out_ext(target: str) -> str:
    """Hedef formatın dosya uzantısı (ALAC, m4a kabında durur)."""
    return "m4a" if target == "alac" else target


def groups_for(info: Info) -> list[dict]:
    """Bu dosya için seçilebilecek hedefler, arayüzdeki gruplarıyla."""
    k, ext = info.kind, info.ext
    g: list[tuple[str, list[str]]] = []
    if k == "audio":
        g = [("audio", AUDIO_OUT)]
    elif k == "video":
        if info.audio:
            g.append(("audio", AUDIO_OUT))
        if info.video:
            g = [("video", VIDEO_OUT), *g, ("anim", VIDEO_ANIM)]
    elif k == "image":
        g = [("image", IMAGE_OUT)]
        if info.animated:
            g = [("anim", VIDEO_ANIM), ("video", ["mp4", "webm", "mov", "mkv"]),
                 ("image", [f for f in IMAGE_OUT if f not in VIDEO_ANIM])]
    elif k == "document":
        if ext == "pdf":
            g = [("document", [f for f in PDF_OUT if f not in ("jpg", "png")]),
                 ("image", ["jpg", "png"])]
        else:
            g = [("document", DOC_OUT)]
    elif k == "data":
        g = [("data", DATA), ("document", ["pdf", "html", "md"])]
    elif k == "subtitle":
        g = [("subtitle", SUB), ("document", ["txt"])]
    elif k == "archive":
        g = [("archive", ARCHIVE_OUT)]
    elif k == "font":
        g = [("font", [info.sfnt or "ttf", "woff2", "woff"])]
    # Aynı formata dönüştürmek yalnızca medya için anlamlı (yeniden sıkıştırma).
    keep_same = k in ("audio", "video", "image")
    out = []
    for kind, fmts in g:
        fmts = [f for f in fmts if keep_same or f != ext]
        if fmts:
            out.append({"kind": kind, "label": KIND_LABELS[kind], "formats": fmts})
    return out


DEFAULTS = {
    "video": ["mp3", "mp4"], "audio": ["mp3", "wav"], "image": ["png", "jpg"],
    "document": ["pdf", "docx"], "data": ["xlsx", "csv"], "subtitle": ["srt", "vtt"],
    "archive": ["zip", "7z"], "font": ["woff2", "ttf", "otf"],
}


def default_target(info: Info, groups: list[dict]) -> str | None:
    allowed = [f for g in groups for f in g["formats"]]
    for f in DEFAULTS.get(info.kind, []):
        if f in allowed and f != info.ext:
            return f
    return next((f for f in allowed if f != info.ext), None)
