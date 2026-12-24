"""Ses ve video: ffmpeg üzerinden, mümkünse kayıpsız kopyalama veya GPU ile."""
from __future__ import annotations

import collections
import functools
import re
import shutil
import subprocess
import threading
from pathlib import Path

from .common import NO_WINDOW, ConvertError, Ctx, read_text
from .formats import Info

ROOT = Path(__file__).resolve().parent.parent


@functools.cache
def ffmpeg() -> str:
    local = ROOT / "ffmpeg.exe"
    found = str(local) if local.is_file() else shutil.which("ffmpeg")
    if not found:
        try:                    # requirements.txt ile gelen hazır ffmpeg
            import imageio_ffmpeg
            found = imageio_ffmpeg.get_ffmpeg_exe()
        except (ImportError, RuntimeError):
            pass
    if not found:
        raise ConvertError("ffmpeg bulunamadı. ffmpeg.exe dosyasını proje klasörüne koy.", "ffmpeg was not found. Put ffmpeg.exe in the project folder.")
    return found


@functools.cache
def has_gpu(codec: str) -> bool:
    """NVENC kodlayıcısı bu bilgisayarda gerçekten çalışıyor mu?"""
    try:
        r = subprocess.run([ffmpeg(), "-hide_banner", "-loglevel", "error", "-f", "lavfi", "-i",
                            "color=s=320x240:d=0.1", "-pix_fmt", "yuv420p", "-c:v", codec, "-f",
                            "null", "-"], capture_output=True, timeout=20, creationflags=NO_WINDOW)
        return r.returncode == 0
    except Exception:
        return False


# ---------------------------------------------------------------- inceleme

_STREAM = re.compile(r"Stream #0:(\d+)\S*?: (Video|Audio|Subtitle): (\w+)(.*)")


def probe(path: Path, info: Info) -> Info:
    r = subprocess.run([ffmpeg(), "-hide_banner", "-protocol_whitelist", "file", "-i", str(path)],
                       capture_output=True, timeout=60, creationflags=NO_WINDOW)
    text = r.stderr.decode("utf-8", "replace")
    if m := re.search(r"Duration: (\d+):(\d+):([\d.]+)", text):
        info.duration = int(m[1]) * 3600 + int(m[2]) * 60 + float(m[3])
    subs = []
    for m in _STREAM.finditer(text):
        typ, codec, rest = m[2], m[3], m[4]
        if typ == "Video":
            if "attached pic" in rest:
                info.cover = info.cover or codec
            elif not info.video:
                info.video = codec
                if p := re.search(r", (\w+)\(?", rest):
                    info.pix_fmt = p[1]
                if s := re.search(r"\b(\d{1,5})x(\d{1,5})\b", rest):
                    info.width, info.height = int(s[1]), int(s[2])
                if f := re.search(r"([\d.]+) fps", rest):
                    info.fps = float(f[1])
                info.extra["hdr"] = bool(re.search(r"smpte2084|arib-std-b67", rest))
        elif typ == "Audio" and not info.audio:
            info.audio = codec
            info.extra["deep"] = "(24 bit)" in rest or bool(re.match(r"pcm_(s24|s32|f32|f64)", codec))
            info.extra["dsd"] = codec.startswith("dsd")
        elif typ == "Subtitle":
            subs.append(codec)
    info.extra["subs"] = subs
    return info


# ---------------------------------------------------------------- çalıştırma

def run_ffmpeg(ctx: Ctx, args: list, dst: Path, duration: float = 0, lo: float = 0, hi: float = 1,
               pre: list | None = None, src: Path | None = None) -> None:
    ctx.check()
    cmd = [ffmpeg(), "-hide_banner", "-nostdin", "-y", "-loglevel", "error", "-progress", "pipe:1",
           "-nostats", "-protocol_whitelist", "file", *(pre or []), "-i", src or ctx.src, *args, dst]
    p = subprocess.Popen([str(c) for c in cmd], stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                         stderr=subprocess.PIPE, creationflags=NO_WINDOW)
    ctx.proc = p
    tail: collections.deque[str] = collections.deque(maxlen=12)

    def drain():
        for line in p.stderr:
            tail.append(line.decode("utf-8", "replace").strip())

    t = threading.Thread(target=drain, daemon=True)
    t.start()
    try:
        ctx.check()
        for raw in p.stdout:
            key, _, val = raw.decode("ascii", "replace").strip().partition("=")
            if key == "out_time_us" and duration and val.lstrip("-").isdigit():
                ctx.progress(lo + (hi - lo) * min(1.0, int(val) / 1e6 / duration))
        code = p.wait()
    finally:
        if p.poll() is None:
            p.kill()
            p.wait()
    t.join(2)
    ctx.check()
    if code or not dst.is_file() or not dst.stat().st_size:
        dst.unlink(missing_ok=True)
        raise ConvertError(*_friendly(list(tail)))


def _friendly(tail: list[str]) -> tuple[str, ...]:
    text = "\n".join(tail)
    if "Invalid data found" in text or "moov atom not found" in text:
        return "Dosya bozuk ya da içeriği uzantısıyla uyuşmuyor.", "The file is damaged or has the wrong extension."
    if "does not contain any stream" in text or "matches no streams" in text:
        return "Dosyada dönüştürülecek ses veya görüntü bulunamadı.", "No audio or video to convert was found."
    last = next((l for l in reversed(tail) if l), "")[:300]
    return (last,) if last else ("Dönüştürme başarısız oldu.", "The conversion failed.")


# ---------------------------------------------------------------- ses

# hedef -> kayıpsız kopyalanabilecek kaynak codec'ler
AUDIO_COPY = {
    "mp3": {"mp3"}, "m4a": {"aac"}, "aac": {"aac"}, "ogg": {"vorbis"}, "opus": {"opus"},
    "flac": {"flac"}, "alac": {"alac"}, "ac3": {"ac3"}, "mp2": {"mp2"}, "wma": {"wmav2"},
    "wv": {"wavpack"}, "tta": {"tta"},
}


def audio_codec(ctx: Ctx, target: str) -> list[str]:
    q, deep = ctx.pick, ctx.info.extra.get("deep") or ctx.info.extra.get("dsd")
    match target:
        case "mp3":
            return ["-c:a", "libmp3lame", *q(["-b:a", "320k"], ["-q:a", "2"], ["-b:a", "128k"]),
                    "-id3v2_version", "3"]
        case "m4a" | "aac":
            return ["-c:a", "aac", "-b:a", q("256k", "192k", "112k")]
        case "ogg":
            return ["-c:a", "libvorbis", "-q:a", q("8", "5", "2")]
        case "opus":
            return ["-c:a", "libopus", "-b:a", q("256k", "160k", "80k"),
                    "-af", "aformat=channel_layouts=7.1|5.1|stereo|mono"]
        case "wma":
            return ["-c:a", "wmav2", "-ac", "2", "-ar", "44100", "-b:a", q("320k", "192k", "96k")]
        case "ac3":
            return ["-c:a", "ac3", "-b:a", q("640k", "384k", "192k")]
        case "mp2":
            return ["-c:a", "mp2", "-ac", "2", "-b:a", q("384k", "256k", "160k")]
        case "amr":
            return ["-c:a", "libopencore_amrnb", "-ar", "8000", "-ac", "1", "-b:a", "12.2k"]
        case "wav" | "caf":
            return ["-c:a", "pcm_s24le" if deep else "pcm_s16le"]
        case "aiff" | "au":
            return ["-c:a", "pcm_s24be" if deep else "pcm_s16be"]
        case "flac":
            return ["-c:a", "flac", "-compression_level", "8", "-sample_fmt", "s32" if deep else "s16"]
        case "alac":
            return ["-c:a", "alac", "-sample_fmt", "s32p" if deep else "s16p"]
        case "wv":
            # Kare boyutu verilmezse yeni ffmpeg sürümleri bazı MP3'lerde hata veriyor
            return ["-c:a", "wavpack", "-frame_size", "4096", "-sample_fmt", "s32p" if deep else "s16p"]
        case "tta":
            return ["-c:a", "tta", "-sample_fmt", "s32" if deep else "s16"]
    raise ConvertError(f"{target} desteklenmiyor.", f"{target} is not supported.")


LOSSLESS = {"wav", "flac", "alac", "aiff", "wv", "tta", "caf", "au"}
MUXER = {"alac": "ipod", "m4a": "ipod", "aac": "adts", "wma": "asf", "mka": "matroska", "ts": "mpegts",
         "mpg": "mpeg", "wmv": "asf", "mkv": "matroska"}


def fmt(target: str) -> list[str]:
    return ["-f", MUXER[target]] if target in MUXER else []


def to_audio(ctx: Ctx, dst: Path) -> None:
    info, target = ctx.info, ctx.target
    if not info.audio:
        raise ConvertError("Bu dosyada ses kanalı yok.", "This file has no audio track.")
    same = target == info.ext
    copy = target == "mka" or (info.audio in AUDIO_COPY.get(target, ()) and
                               (ctx.quality == "high" or (ctx.quality == "balanced" and not same)))
    base = ["-map", "0:a:0", "-map_metadata", "0"]
    cover = []
    if info.cover in ("mjpeg", "png") and target in ("mp3", "flac", "m4a", "alac"):
        cover = ["-map", "0:v:0", "-c:v", "copy", "-disposition:v:0", "attached_pic"]
    codec = ["-c:a", "copy"] if copy else audio_codec(ctx, target)
    if info.extra.get("dsd") and target in LOSSLESS:
        codec += ["-ar", "88200"]

    attempts = [[*base, *cover, *codec]]
    if cover:
        attempts.append([*base, "-vn", *codec])
    if copy and target != "mka":
        attempts.append([*base, "-vn", *audio_codec(ctx, target)])
    if not cover:
        attempts = [[*a, "-vn"] if "-vn" not in a else a for a in attempts]
    try_each(ctx, [([], a) for a in attempts], dst, info.duration)


def try_each(ctx: Ctx, attempts: list[tuple[list, list]], dst: Path, duration: float, **kw) -> None:
    """Hızlı yolu dene; bu dosyada çalışmazsa bir sonrakine düş."""
    for i, (pre, args) in enumerate(attempts):
        try:
            return run_ffmpeg(ctx, [*args, *fmt(ctx.target)], dst, duration, pre=pre, **kw)
        except ConvertError:
            if i == len(attempts) - 1:
                raise


# ---------------------------------------------------------------- video

ANY = object()
MP4_V, MP4_A = {"h264", "hevc", "av1", "mpeg4"}, {"aac", "mp3", "ac3", "alac"}
VIDEO_COPY = {
    "mp4": (MP4_V, MP4_A), "m4v": ({"h264", "hevc", "mpeg4"}, {"aac", "ac3"}),
    "mov": ({"h264", "hevc", "mpeg4", "prores"}, MP4_A | {"pcm_s16le", "pcm_s24le"}),
    "mkv": (ANY, ANY), "webm": ({"vp8", "vp9", "av1"}, {"opus", "vorbis"}),
    "ts": ({"h264", "hevc", "mpeg2video"}, {"aac", "mp3", "ac3", "mp2"}),
    "flv": ({"h264"}, {"aac", "mp3"}), "3gp": ({"h264"}, {"aac"}),
    "avi": ({"mpeg4", "mjpeg"}, {"mp3", "ac3", "pcm_s16le"}),
    "mpg": ({"mpeg2video", "mpeg1video"}, {"mp2", "ac3"}), "wmv": ({"wmv2", "wmv3", "vc1"}, {"wmav2"}),
    "ogv": ({"theora"}, {"vorbis"}),
}
TEXT_SUBS = {"subrip", "ass", "ssa", "mov_text", "webvtt"}
TONEMAP = ("zscale=t=linear:npl=100,format=gbrpf32le,zscale=p=bt709,tonemap=hable:desat=0,"
           "zscale=t=bt709:m=bt709:r=tv")


def can_copy_video(info: Info, target: str) -> bool:
    ok = VIDEO_COPY[target][0]
    if ok is ANY:
        return info.video not in ("gif", "apng", "rawvideo")
    if info.video == "h264" and not info.pix_fmt.startswith(("yuv420p", "yuvj420p")):
        return False
    if info.video == "h264" and "10" in info.pix_fmt:
        return False
    return info.video in ok


def to_video(ctx: Ctx, dst: Path) -> None:
    info, target, q = ctx.info, ctx.target, ctx.pick
    same = target == info.ext
    vcopy = can_copy_video(info, target) and (ctx.quality == "high" or
                                              (ctx.quality == "balanced" and not same))
    a_ok = VIDEO_COPY[target][1]
    acopy = bool(info.audio) and (a_ok is ANY or info.audio in a_ok) and ctx.quality != "small"

    maps = ["-map", "0:v:0", "-map_metadata", "0"]
    audio: list[str] = []
    if info.audio:
        maps += ["-map", "0:a" if target in ("mp4", "mkv", "mov") else "0:a:0"]
        acodec = {"webm": "opus", "avi": "mp3", "wmv": "wma", "mpg": "mp2", "ogv": "ogg"}.get(target, "m4a")
        encoded = [x for x in audio_codec(ctx, acodec) if x not in ("-id3v2_version", "3")]
        audio = ["-c:a", "copy"] if acopy else encoded
    subs = info.extra.get("subs") or []
    sub_args: list[str] = []
    if subs and target in ("mp4", "mkv", "mov") and all(s in TEXT_SUBS for s in subs):
        sub_args = ["-map", "0:s", "-c:s", "mov_text" if target != "mkv" else
                    ("srt" if "mov_text" in subs else "copy")]

    tail = []
    if target in ("mp4", "mov", "m4v"):
        tail = ["-movflags", "+faststart"]
    if target == "avi":
        tail = ["-vtag", "xvid"] if not vcopy else []

    attempts: list[tuple[list, list]] = []
    if vcopy:
        tag = ["-tag:v", "hvc1"] if info.video == "hevc" and target in ("mp4", "mov", "m4v") else []
        attempts.append(([], [*maps, *sub_args, "-c:v", "copy", *tag, *audio, *tail]))

    def add(vcodec: list[str], pre: list[str] = [], vf: str | None = "", pix: str = "yuv420p"):
        filters = [TONEMAP] if info.extra.get("hdr") else []
        filters += ["scale=trunc(iw/2)*2:trunc(ih/2)*2", f"format={pix}"]
        if vf:
            filters.append(vf)
        chain = [] if vf is None else ["-vf", ",".join(filters)]
        attempts.append((pre, [*maps, *sub_args, *chain, *vcodec, *audio, *tail]))

    if target in ("mp4", "mkv", "mov", "m4v", "ts", "flv", "3gp", "webm"):
        web = target == "webm"
        gpu = "av1_nvenc" if web else "h264_nvenc"
        if has_gpu(gpu):
            nv = ["-c:v", gpu, "-preset", "p5", "-tune", "hq", "-rc", "vbr", "-b:v", "0", "-cq",
                  q("24", "31", "38") if web else q("19", "25", "31"), "-spatial-aq", "1"]
            simple = (info.pix_fmt == "yuv420p" and not info.extra.get("hdr") and
                      info.width % 2 == 0 and info.height % 2 == 0 and
                      info.video in ("h264", "hevc", "vp9", "av1", "mpeg2video"))
            if simple:  # kod çözme de kodlama da ekran kartında
                add(nv, ["-hwaccel", "cuda", "-hwaccel_output_format", "cuda"], vf=None)
            add(nv)
        if web:
            add(["-c:v", "libvpx-vp9", "-crf", q("26", "32", "40"), "-b:v", "0", "-row-mt", "1",
                 "-deadline", "good", "-cpu-used", "5", "-tile-columns", "2"])
        else:
            add(["-c:v", "libx264", "-preset", q("fast", "fast", "medium"), "-crf", q("18", "23", "29")])
    elif target == "avi":
        add(["-c:v", "mpeg4", "-q:v", q("2", "4", "8")])
    elif target == "wmv":
        add(["-c:v", "wmv2", "-q:v", q("2", "4", "8")])
    elif target == "ogv":
        add(["-c:v", "libtheora", "-q:v", q("9", "7", "4")])
    elif target == "mpg":
        rates = (23.98, 24, 25, 29.97, 30, 50, 59.94, 60)
        near = min(rates, key=lambda r: abs(r - (info.fps or 25)))
        std = {23.98: "24000/1001", 29.97: "30000/1001", 59.94: "60000/1001"}
        add(["-c:v", "mpeg2video", "-q:v", q("2", "4", "8"), "-r", std.get(near, str(near)),
             "-maxrate", "40M", "-bufsize", "20M"])
    try_each(ctx, attempts, dst, info.duration)


def to_animation(ctx: Ctx, dst: Path) -> None:
    info, d = ctx.info, ctx.info.duration
    fps, width = ctx.pick((20, 720), (15, 540), (10, 360))
    if info.kind == "image":        # zaten hareketli görsel: boyutuna ve hızına dokunma
        base = f"scale={info.width or -1}:-1" if info.width else "null"
    else:
        rate = f"fps={min(fps, info.fps or fps):g}"
        tone = TONEMAP + "," if info.extra.get("hdr") else ""
        base = f"{tone}{rate},scale='min({width},iw)':-2:flags=lanczos"
    if ctx.target == "gif":
        pal = ctx.outdir / "_palette.png"
        run_ffmpeg(ctx, ["-map", "0:v:0", "-vf", f"{base},palettegen=stats_mode=diff", "-frames:v", "1",
                         "-update", "1"], pal, d, 0, 0.4)
        run_ffmpeg(ctx, ["-i", pal, "-lavfi", f"[0:v:0]{base}[x];[x][1:v]paletteuse=dither=sierra2_4a:"
                         "diff_mode=rectangle", "-loop", "0", "-an"], dst, d, 0.4, 1)
        pal.unlink(missing_ok=True)
    elif ctx.target == "webp":
        run_ffmpeg(ctx, ["-map", "0:v:0", "-vf", base, "-c:v", "libwebp_anim", "-q:v",
                         ctx.pick("88", "75", "55"), "-loop", "0", "-an"], dst, d)
    else:
        run_ffmpeg(ctx, ["-map", "0:v:0", "-vf", base, "-plays", "0", "-an", "-f", "apng"], dst, d)


# ---------------------------------------------------------------- altyazı

_SBV = re.compile(r"^(\d+):(\d\d):(\d\d)\.(\d{3}),(\d+):(\d\d):(\d\d)\.(\d{3})$", re.M)


def to_subtitle(ctx: Ctx, dst: Path) -> None:
    text = read_text(ctx.src)
    ext = ctx.info.ext
    if ext == "sbv":
        text = "WEBVTT\n\n" + _SBV.sub(lambda m: "{:0>2}:{}:{}.{} --> {:0>2}:{}:{}.{}".format(*m.groups()), text)
        ext = "vtt"
    clean = ctx.outdir / f"_in.{ext}"
    clean.write_text(text, "utf-8")
    ctx.src = clean
    if ctx.target == "txt":
        tmp = ctx.outdir / "_tmp.srt"
        run_ffmpeg(ctx, ["-map", "0:s:0"], tmp)
        blocks = tmp.read_text("utf-8", "replace").strip().split("\n\n")
        lines = ["\n".join(b.splitlines()[2:]) for b in blocks]
        dst.write_text(re.sub(r"<[^>]+>|\{\\[^}]*\}", "", "\n".join(lines)).strip() + "\n", "utf-8")
        tmp.unlink()
    else:
        run_ffmpeg(ctx, ["-map", "0:s:0"], dst)
    clean.unlink()
