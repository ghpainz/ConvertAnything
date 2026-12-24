"""Desteklenen bütün dönüşümleri gerçek dosyalarla dener ve çıktıları geri okuyup doğrular.

Çalıştırma:  python tests/test_convert.py [tür ...]     (ör. audio video image)
"""
import io, json, os, subprocess, sys, tarfile, tempfile, time, zipfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
sys.stdout.reconfigure(encoding="utf-8")
from PIL import Image, ImageDraw
from convertanything import documents, engine, media
from convertanything.common import Ctx
from convertanything.formats import *

T = Path(tempfile.mkdtemp(prefix="ca-test-"))
TR = "Şişli'de güneşli öğle, çığ İĞÜ"


def ff(*a):
    subprocess.run([media.ffmpeg(), "-y", "-loglevel", "error", *map(str, a)], check=True)


def fixtures(kinds):
    f = {k: [] for k in KIND_LABELS}
    if {"audio", "video"} & kinds:
        ff("-f", "lavfi", "-i", "testsrc2=s=641x361:r=30:d=2", "-f", "lavfi", "-i", "sine=440:d=2", "-ac", "2",
           "-vf", "crop=640:360", "-pix_fmt", "yuv420p", "-c:v", "libx264", "-c:a", "aac", T / "v.mp4")
        ff("-i", T / "v.mp4", "-an", "-c", "copy", T / "sessiz.mp4")
        ff("-f", "lavfi", "-i", "testsrc2=s=1080x1920:r=60:d=1", "-f", "lavfi", "-i", "sine=440:d=1", "-c:v", "libx265",
           "-x265-params", "log-level=error:colorprim=bt2020:transfer=arib-std-b67:colormatrix=bt2020nc",
           "-color_primaries", "bt2020", "-color_trc", "arib-std-b67", "-colorspace", "bt2020nc",
           "-pix_fmt", "yuv420p10le", "-tag:v", "hvc1", T / "iphone.mov")
        f["video"] = [T / "v.mp4", T / "iphone.mov"]
        ff("-f", "lavfi", "-i", "sine=440:r=48000:d=2", "-af", "aformat=channel_layouts=5.1", T / "surround.flac")
        ff("-f", "lavfi", "-i", "color=red:s=200x200", "-frames:v", "1", T / "kapak.png")
        ff("-f", "lavfi", "-i", "sine=440:r=44100:d=2", "-i", T / "kapak.png", "-map", "0", "-map", "1", "-ac", "2",
           "-c:v", "copy", "-disposition:v", "attached_pic", "-metadata", f"title={TR}", T / "kapakli.mp3")
        ff("-f", "lavfi", "-i", "sine=440:r=96000:d=2", "-c:a", "pcm_s24le", T / "hires.wav")
        f["audio"] = [T / "kapakli.mp3", T / "surround.flac", T / "hires.wav"]
    if "image" in kinds:
        im = Image.new("RGBA", (300, 200), (0, 0, 0, 0))
        ImageDraw.Draw(im).ellipse((50, 0, 250, 200), fill=(220, 40, 40, 255))
        im.save(T / "saydam.png")
        im.convert("RGB").save(T / "duz.jpg")
        Image.new("CMYK", (300, 200), (0, 255, 255, 0)).save(T / "cmyk.jpg")
        ex = Image.Exif(); ex[0x112] = 6
        Image.linear_gradient("L").resize((300, 200)).convert("RGB").save(T / "yan.jpg", exif=ex)
        frames = [Image.new("RGB", (120, 80), (i * 25, 60, 200)) for i in range(10)]
        for e in ("gif", "webp"):
            frames[0].save(T / f"hareket.{e}", save_all=True, append_images=frames[1:], duration=100, loop=0)
        (T / "logo.svg").write_text('<svg xmlns="http://www.w3.org/2000/svg" width="60" height="40"><rect width="60" height="40" fill="#d22"/></svg>')
        for e in ("heic", "avif", "jxl", "tiff", "bmp", "ico"):
            im.save(T / f"g.{e}")
        f["image"] = [T / n for n in ("saydam.png", "cmyk.jpg", "yan.jpg", "hareket.gif", "hareket.webp", "logo.svg",
                                      "g.heic", "g.avif", "g.jxl", "g.tiff", "g.bmp", "g.ico")]
    if "document" in kinds:
        import pypandoc
        md = f"# {TR}\n\nParagraf **kalın**.\n\n| Ad | Yaş |\n|---|---|\n| Çağrı | 30 |\n\n- bir\n- iki\n"
        (T / "b.md").write_text(md, "utf-8")
        (T / "eski.txt").write_bytes((TR + "\n<b>&\nikinci satır").encode("cp1254"))
        for e in ("docx", "html", "epub", "odt", "rtf", "tex", "rst", "org", "fb2", "ipynb", "pptx"):
            pypandoc.convert_file(str(T / "b.md"), {"tex": "latex"}.get(e, e), outputfile=str(T / f"b.{e}"), extra_args=["-s"])
        import pymupdf
        d = pymupdf.open()
        for n in range(2):
            d.new_page().insert_htmlbox((50, 50, 500, 400), f"<h1>{TR}</h1><p>Sayfa {n + 1}</p>")
        d.save(T / "iki.pdf")
        f["document"] = [T / "eski.txt", T / "iki.pdf", *(T / f"b.{e}" for e in DOC_IN if e != "txt")]
    if "data" in kinds:
        import openpyxl, yaml
        rows = [{"ad": "Çağrı", "no": "007", "yaş": 30}, {"ad": 'a "b", c', "no": "x", "yaş": 4.5}]
        (T / "d.json").write_text(json.dumps(rows, ensure_ascii=False), "utf-8")
        (T / "d.jsonl").write_text("\n".join(json.dumps(r) for r in rows), "utf-8")
        (T / "d.yaml").write_text(yaml.safe_dump(rows, allow_unicode=True), "utf-8")
        (T / "d.csv").write_bytes('ad;no;yaş\nÇağrı;007;30\n"a ""b"", c";x;4.5\n'.encode("cp1254"))
        (T / "d.tsv").write_text('ad\tno\tyaş\nÇağrı\t007\t30\n"a ""b"", c"\tx\t4.5\n', "utf-8")
        (T / "d.xml").write_text('<k><s><ad>Çağrı</ad><no>007</no><yaş>30</yaş></s><s><ad>a "b", c</ad><no>x</no><yaş>4.5</yaş></s></k>', "utf-8")
        wb = openpyxl.Workbook()
        for r in (["ad", "no", "yaş"], *[list(r.values()) for r in rows]):
            wb.active.append(r)
        wb.save(T / "d.xlsx")
        wb.create_sheet("İkinci").append(["x"]); wb.save(T / "cok.xlsx")
        f["data"] = [T / f"d.{e}" for e in DATA] + [T / "cok.xlsx"]
    if "subtitle" in kinds:
        srt = f"1\n00:00:01,000 --> 00:00:02,000\n{TR}\n\n2\n00:00:03,000 --> 00:00:04,500\n<i>son</i>\n"
        (T / "s.srt").write_bytes(srt.encode("cp1254", "replace"))
        (T / "s.sbv").write_text(f"0:00:01.000,0:00:02.000\n{TR}\n\n0:00:03.000,0:00:04.500\nson\n", "utf-8")
        (T / "u.srt").write_text(srt, "utf-8")
        for e in ("vtt", "ass", "ssa", "lrc"):
            ff("-i", T / "u.srt", T / f"s.{e}")
        f["subtitle"] = [T / f"s.{e}" for e in ("srt", "vtt", "ass", "ssa", "lrc", "sbv")]
    if "archive" in kinds:
        import py7zr
        (T / "a").mkdir(); (T / "a/çığ.txt").write_text(TR, "utf-8"); (T / "a/alt").mkdir(); (T / "a/alt/b.bin").write_bytes(os.urandom(5000))
        with zipfile.ZipFile(T / "a.zip", "w") as z, py7zr.SevenZipFile(T / "a.7z", "w") as s:
            for p in sorted((T / "a").rglob("*")):
                z.write(p, p.relative_to(T / "a")); s.write(p, p.relative_to(T / "a").as_posix())
        for e, m in (("tar", "w"), ("tar.gz", "w:gz"), ("tar.bz2", "w:bz2"), ("tar.xz", "w:xz")):
            with tarfile.open(T / f"a.{e}", m) as t:
                t.add(T / "a", "")
        f["archive"] = [T / f"a.{e}" for e in ARCHIVE_OUT]
    if "font" in kinds:
        from fontTools.ttLib import TTFont
        for e in ("woff", "woff2"):
            t = TTFont("C:/Windows/Fonts/arial.ttf"); t.flavor = e; t.save(T / f"arial.{e}")
        f["font"] = [Path("C:/Windows/Fonts/arial.ttf"), T / "arial.woff", T / "arial.woff2"]
    return f


def text_of(p):
    e = p.suffix[1:]
    if e == "pdf":
        import pymupdf
        with pymupdf.open(p) as d:
            return "".join(x.get_text() for x in d)
    import pypandoc
    from convertanything.documents import READERS
    if e in ("txt", "rst"):     # rst okuyucusu tek başlığı üst bilgiye taşıyor
        return p.read_text("utf-8")
    raw = p.read_bytes()
    if e == "rtf":      # pandoc okuyucusunun bilinen hatası, bkz. documents.py
        raw = documents.fix_rtf(raw)
    chk = p.with_name("chk." + e); chk.write_bytes(raw)
    return pypandoc.convert_file(str(chk), "plain", format=READERS[e], extra_args=["--wrap=none", "-s"])


def verify(src, info, t, out):
    k = next(g["kind"] for g in groups_for(info) if t in g["formats"])
    if info.kind in ("audio", "video") or info.animated and k in ("anim", "video"):
        if t in ("webp",) :
            with Image.open(out) as im:
                assert im.n_frames > 5, im.n_frames
            return
        o = media.probe(out, Info(ext=t, kind=k))
        r = subprocess.run([media.ffmpeg(), "-v", "error", "-i", str(out), "-f", "null", "-"], capture_output=True)
        assert not r.returncode, r.stderr[-300:]
        if k == "audio":
            assert o.audio and not o.video, o
        else:
            assert o.video, o
            if k == "video" and info.audio:
                assert o.audio, "ses kayıp"
        if o.duration and info.duration:
            assert abs(o.duration - info.duration) < 0.35, (o.duration, info.duration)
        if info.cover and t in ("mp3", "flac", "m4a", "alac"):
            assert o.cover, "kapak kayıp"
    elif k == "image" and info.kind == "image":
        if t == "pdf":
            import pymupdf
            assert pymupdf.open(out).page_count == 1
            return
        with Image.open(out) as im:
            im.load()
            if src.name == "yan.jpg" and t not in ("ico", "icns"):
                assert im.size == (200, 300), im.size
            if src.name in ("saydam.png", "cmyk.jpg", "logo.svg", "g.heic", "g.avif", "g.jxl"):
                r, g, b = im.convert("RGBA").getpixel((im.width // 2, im.height // 2))[:3]
                assert r > 180 and g < 90 and b < 90, (r, g, b)
            if src.name == "saydam.png":
                px = im.convert("RGBA").getpixel((1, 1))
                assert px[3] == 0 if t in ("png", "webp", "avif", "heic", "jxl", "gif", "tiff", "ico", "jp2", "tga", "icns", "qoi", "dds") \
                    else min(px[:3]) > 245, px
    elif info.kind == "document":
        if out.suffix == ".zip":
            z = zipfile.ZipFile(out); assert len(z.namelist()) == 2
            Image.open(io.BytesIO(z.read(z.namelist()[0]))).load()
        else:
            s = " ".join(text_of(out).split()).replace("’", "'").replace("‘", "'")
            assert TR in s, s[:200]
            if src.name == "eski.txt":
                assert "<b>&" in s, s[:200]
    elif info.kind == "data":
        if src.name == "cok.xlsx" and t in ("csv", "tsv"):
            assert len(zipfile.ZipFile(out).namelist()) == 2
        elif t == "pdf":
            assert "Çağrı" in text_of(out)
        elif t in DATA:
            from convertanything.documents import _records, as_tables, load
            r = next(iter(as_tables(*load(out, t)).values()))
            r = _records(r)
            assert r[0]["ad"] == "Çağrı" and str(r[0]["no"]) == "007" and r[1]["ad"] == 'a "b", c' and r[1]["yaş"] == 4.5, r
        else:
            assert "Çağrı" in out.read_text("utf-8")
    elif info.kind == "subtitle":
        s = out.read_text("utf-8").replace("&apos;", "'").replace("&#39;", "'")
        assert TR in s and "son" in s, s[:300]
    elif info.kind == "archive":
        import shutil, py7zr
        d = out.parent / "chk"; d.mkdir()
        if t == "7z":
            with py7zr.SevenZipFile(out) as z: z.extractall(d)
        elif t == "zip":
            zipfile.ZipFile(out).extractall(d)
        else:
            with tarfile.open(out) as z: z.extractall(d, filter="data")
        assert (d / "çığ.txt").read_text("utf-8") == TR and (d / "alt/b.bin").stat().st_size == 5000
    elif info.kind == "font":
        from fontTools.ttLib import TTFont
        assert len(TTFont(out).getGlyphOrder()) > 1000


def one(a):
    src, t, q = a
    out = Path(tempfile.mkdtemp(dir=T))
    t0 = time.time()
    try:
        info = engine.inspect(src, src.name)
        res = engine.convert(Ctx(src, out, src.stem, info, t, q))
        left = [p.name for p in out.iterdir() if p.name.startswith("_")]
        assert not left, f"artık dosya: {left}"
        took = time.time() - t0
        verify(src, info, t, res)
        return a, None, took
    except Exception as e:
        return a, f"{type(e).__name__}: {str(e)[:260]}", time.time() - t0


if __name__ == "__main__":
    kinds = set(sys.argv[1:]) or set(KIND_LABELS)
    t0 = time.time()
    todo = []
    for k, srcs in fixtures(kinds).items():
        if k in kinds:
            for s in srcs:
                for g in groups_for(engine.inspect(s, s.name)):
                    for i, t in enumerate(g["formats"]):
                        todo.append((s, t, "high"))
                        if k in ("audio", "video", "image"):
                            todo.append((s, t, ("small", "balanced")[i % 2]))
    bad, slow = [], []
    with ThreadPoolExecutor(5) as ex:
        for a, err, took in ex.map(one, todo):
            slow.append((took, a[0].name, a[1], a[2]))
            if err:
                bad.append(a)
                print(f"HATA {a[0].name} -> {a[1]} ({a[2]}): {err}")
    print(f"{sorted(kinds)}: {len(todo) - len(bad)}/{len(todo)} başarılı, {time.time() - t0:.0f} sn; en yavaş:",
          ", ".join(f"{n}->{t}({q}) {s:.1f}s" for s, n, t, q in sorted(slow, reverse=True)[:3]))
    import shutil; shutil.rmtree(T, ignore_errors=True)
    sys.exit(bool(bad))
