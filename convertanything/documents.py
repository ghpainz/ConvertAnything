"""Belgeler (pandoc + tarayıcı motoru + PyMuPDF), tablolar ve veri dosyaları."""
from __future__ import annotations

import csv
import functools
import html
import io
import json
import os
import re
import shutil
import sys
import time
import xml.etree.ElementTree as ET
from pathlib import Path

from .common import ConvertError, Ctx, read_text, zip_files
from .formats import Info

READERS = {"docx": "docx", "html": "html", "md": "gfm+tex_math_dollars+footnotes", "epub": "epub",
           "odt": "odt", "rtf": "rtf", "tex": "latex", "rst": "rst", "org": "org", "fb2": "fb2",
           "ipynb": "ipynb", "pptx": "pptx"}
WRITERS = {"docx": "docx", "html": "html5", "md": "gfm", "txt": "plain", "epub": "epub3", "odt": "odt",
           "rtf": "rtf", "pptx": "pptx", "tex": "latex", "rst": "rst", "org": "org", "fb2": "fb2"}

CSS = """
@page { size: A4; margin: 20mm 18mm; }
body { font: 11pt/1.55 "Segoe UI", "Helvetica Neue", Arial, sans-serif; color: #1b1c26; max-width: 46em;
       margin: 0 auto; padding: 1.5em; overflow-wrap: break-word; }
h1, h2, h3, h4 { line-height: 1.25; margin: 1.4em 0 .5em; break-after: avoid; }
img, svg, video { max-width: 100%; height: auto; }
table { border-collapse: collapse; margin: 1em 0; font-size: .92em; }
th, td { border: 1px solid #cfd2de; padding: .35em .6em; text-align: left; vertical-align: top; }
th { background: #f1f2f8; }
thead { display: table-header-group; } tr { break-inside: avoid; }
pre, code { font-family: Consolas, monospace; font-size: .92em; }
pre { background: #f5f6fa; padding: .8em 1em; border-radius: 6px; white-space: pre-wrap; }
blockquote { margin: 1em 0; padding-left: 1em; border-left: 3px solid #cfd2de; color: #4b4e60; }
@media print { body { max-width: none; padding: 0; } }
"""


# ---------------------------------------------------------------- HTML -> PDF

@functools.cache
def browser() -> str | None:
    """PDF çıktısı için Edge/Chrome; en doğru HTML yerleşimini onlar verir."""
    roots = [os.environ.get(k, "") for k in ("ProgramFiles(x86)", "ProgramFiles", "LOCALAPPDATA")]
    for sub in (r"Microsoft\Edge\Application\msedge.exe", r"Google\Chrome\Application\chrome.exe"):
        for r in roots:
            p = Path(r) / sub
            if r and p.is_file():
                return str(p)
    return next(filter(None, map(shutil.which, ("google-chrome", "chromium", "chromium-browser",
                                                "microsoft-edge"))), None)


def html_to_pdf(ctx: Ctx, page: Path, dst: Path) -> None:
    # Yüklenen HTML güvenilir değil: betik, ağ ve yerel dosya erişimi kapalı.
    policy = ('<meta http-equiv="Content-Security-Policy" content="default-src \'none\'; '
              'img-src data:; font-src data:; style-src \'unsafe-inline\'">')
    page.write_text("<!DOCTYPE html>" + policy + page.read_text("utf-8", "replace"), "utf-8")
    exe = browser()
    if exe:
        profile = ctx.outdir / "_profile"
        try:
            ctx.run([exe, "--headless=new", "--disable-gpu", "--no-first-run", "--disable-extensions",
                     "--disable-background-networking", "--no-pdf-header-footer",
                     "--host-resolver-rules=MAP * ~NOTFOUND", f"--user-data-dir={profile}",
                     f"--print-to-pdf={dst}", page.as_uri()], timeout=120, quiet=True)
        except ConvertError:
            pass
        finally:
            for _ in range(20):     # tarayıcının alt süreçleri dosyaları biraz geç bırakır
                shutil.rmtree(profile, ignore_errors=True)
                if not profile.exists():
                    break
                time.sleep(0.05)
        if dst.is_file() and dst.stat().st_size:
            return
    import pymupdf
    story = pymupdf.Story(html=page.read_text("utf-8"), user_css=CSS)
    writer = pymupdf.DocumentWriter(str(dst))
    box = pymupdf.paper_rect("a4")
    more = 1
    while more:
        ctx.check()
        dev = writer.begin_page(box)
        more, _ = story.place(box + (50, 56, -50, -56))
        story.draw(dev)
        writer.end_page()
    writer.close()


# ---------------------------------------------------------------- pandoc

def pandoc(ctx: Ctx, src: Path, reader: str, target: str, dst: Path, standalone: bool = True) -> None:
    import pypandoc
    args = [pypandoc.get_pandoc_path(), "--sandbox", "-f", reader, "-t", WRITERS[target], src, "-o", dst]
    if standalone:
        args.append("-s")
    if target in ("html", "epub", "fb2"):
        args += ["--metadata", f"pagetitle={ctx.stem}"]
    if target == "html":
        style = ctx.outdir / "_style.html"
        style.write_text(f"<style>{CSS}</style>", "utf-8")
        args += ["--embed-resources", "--mathml", "-H", style, "-V", "document-css=false"]
    if target in ("md", "txt", "rst", "org"):
        args.append("--wrap=none")
    lua = {
        # Markdown'da belge başlığı alanı yok; ilk başlık olarak yaz
        "md": "if d.meta.title then table.insert(d.blocks, 1, pandoc.Header(1, pandoc.utils.blocks_to_inlines("
              "{pandoc.Plain(d.meta.title)}))) d.meta.title = nil end",
        # EPUB başlıksız olamaz; yalnızca belgede yoksa dosya adını kullan
        "epub": f"if not d.meta.title then d.meta.title = {json.dumps(ctx.stem, ensure_ascii=False)} end",
    }.get(target)
    if target == "md" and reader == "html":   # <title> sekme adıdır, sayfada zaten başlık vardır
        lua = "d.meta.title = nil"
    if lua:
        title = ctx.outdir / "_title.lua"
        title.write_text(f"function Pandoc(d) {lua} return d end", "utf-8")
        args += ["-L", title]
    ctx.run(args, timeout=300)
    for extra in ("_style.html", "_title.lua"):
        (ctx.outdir / extra).unlink(missing_ok=True)
    if not dst.is_file():
        raise ConvertError("Belge dönüştürülemedi.", "The document could not be converted.")


def fix_rtf(raw: bytes) -> bytes:
    """Denetim sözcüğüne ayırıcı boşluk ekler; RTF'de anlamı değiştirmez."""
    return re.sub(rb"(\\u-?\d+)(?=[^\s\\{}\d])", rb"\1 ", raw)


def to_document(ctx: Ctx, dst: Path) -> Path:
    if ctx.info.ext == "pdf":
        return from_pdf(ctx, dst)
    src, ext = ctx.src, ctx.info.ext
    tmp: list[Path] = []
    if ext == "txt":        # satır sonlarını koru, işaretleme olarak yorumlama
        body = "".join(f"<p>{html.escape(p).replace(chr(10), '<br>')}</p>"
                       for p in re.split(r"\n\s*\n", read_text(src)) if p.strip())
        src, ext = ctx.outdir / "_in.html", "html"
        src.write_text(f"<meta charset=utf-8>{body}", "utf-8")
        tmp.append(src)
    elif ext in ("md", "html", "tex", "rst", "org"):
        clean = ctx.outdir / f"_in.{ext}"
        clean.write_text(read_text(src), "utf-8")
        src = clean
        tmp.append(clean)
    elif ext == "rtf":      # "\\uN" ardından boşluk yoksa pandoc bir harf fazla yutuyor
        clean = ctx.outdir / "_in.rtf"
        clean.write_bytes(fix_rtf(src.read_bytes()))
        src = clean
        tmp.append(clean)
    ctx.progress(0.15)
    if ctx.target == "pdf":
        page = ctx.outdir / "_page.html"
        if ctx.info.ext == "html":      # kullanıcının kendi stilini koru
            page.write_text(src.read_text("utf-8"), "utf-8")
        else:
            pandoc(ctx, src, READERS[ext], "html", page)
        ctx.progress(0.5)
        html_to_pdf(ctx, page, dst)
        tmp.append(page)
    else:
        pandoc(ctx, src, READERS[ext], ctx.target, dst)
    for t in tmp:
        t.unlink(missing_ok=True)
    return dst


# ---------------------------------------------------------------- PDF okuma

def probe_pdf(path: Path, info: Info) -> Info:
    import pymupdf
    with pymupdf.open(path) as d:
        if d.needs_pass:
            raise ConvertError("Bu PDF parola korumalı. Önce parolasını kaldırman gerekiyor.", "This PDF is password protected. Remove the password first.")
        info.pages = d.page_count
    return info


def from_pdf(ctx: Ctx, dst: Path) -> Path:
    import pymupdf
    t = ctx.target
    if t in ("jpg", "png"):
        dpi, files = ctx.pick(300, 200, 110), []
        with pymupdf.open(ctx.src) as d:
            width = len(str(d.page_count))
            for i, page in enumerate(d, 1):
                name = f"{ctx.stem}-{i:0{width}}.{t}" if d.page_count > 1 else dst.name
                out = ctx.outdir / name
                pix = page.get_pixmap(dpi=dpi)
                pix.save(out, jpg_quality=ctx.pick(95, 88, 75)) if t == "jpg" else pix.save(out)
                files.append(out)
                ctx.progress(i / d.page_count)
        if len(files) == 1:
            return files[0]
        return zip_files(files, ctx.outdir / f"{ctx.stem}-{t}.zip")

    with pymupdf.open(ctx.src) as d:
        texts = [p.get_text("text", sort=True) for p in d]
    if not "".join(texts).strip():
        raise ConvertError("Bu PDF taranmış görsellerden oluşuyor, içinde metin yok. JPG veya PNG seçebilirsin.", "This PDF is made of scanned images and has no text. Try JPG or PNG instead.")
    if t == "txt":
        dst.write_text("\n\n".join(x.strip() for x in texts) + "\n", "utf-8")
        return dst
    # Yerleşimi koruyan DOCX; diğer belge türleri onun üzerinden gider. Ayrı süreç, iptal edilebilsin diye.
    docx = dst if t == "docx" else ctx.outdir / "_pdf.docx"
    code = ("import sys,logging;logging.disable(50);from pdf2docx import Converter;"
            "c=Converter(sys.argv[1]);c.convert(sys.argv[2]);c.close()")
    ctx.progress(0.1)
    ctx.run([sys.executable, "-I", "-W", "ignore", "-c", code, ctx.src, docx], timeout=900)
    if not docx.is_file():
        raise ConvertError("PDF çözümlenemedi.", "The PDF could not be read.")
    if t != "docx":
        ctx.progress(0.7)
        pandoc(ctx, docx, "docx", t, dst)
        docx.unlink()
    return dst


# ---------------------------------------------------------------- tablo ve veri

def _scalar(v: str):
    """CSV metnini sayıya çevirir; baştaki sıfırları ve uzun kimlikleri bozmaz."""
    if re.fullmatch(r"-?(0|[1-9]\d{0,14})", v):
        return int(v)
    if re.fullmatch(r"-?(0|[1-9]\d{0,14})\.\d{1,12}", v):
        return float(v)
    return v


def _read_csv(text: str, ext: str) -> list[list]:
    delim = "\t"
    if ext == "csv":
        first = next((l for l in text.splitlines() if l.strip()), "")
        first = re.sub(r'"[^"]*"', "", first)
        delim = max(",;\t|", key=first.count)
    csv.field_size_limit(2**31 - 1)
    return [[_scalar(c) for c in r] for r in csv.reader(io.StringIO(text), delimiter=delim)]


def _xml_value(el: ET.Element):
    kids = list(el)
    if not kids and not el.attrib:
        return _scalar((el.text or "").strip())
    out: dict = {f"@{k}": v for k, v in el.attrib.items()}
    for k in kids:
        tag, val = k.tag.rpartition("}")[2], _xml_value(k)
        if tag in out:
            if not isinstance(out[tag], list):
                out[tag] = [out[tag]]
            out[tag].append(val)
        else:
            out[tag] = val
    if (el.text or "").strip():
        out["#text"] = el.text.strip()
    return out


def load(path: Path, ext: str):
    """Dosyayı iki biçimden birine okur: {'sayfa': satırlar} veya serbest veri."""
    if ext == "xlsx":
        import openpyxl
        wb = openpyxl.load_workbook(path, read_only=True, data_only=True)
        sheets = {}
        for ws in wb.worksheets:
            rows = [list(r) for r in ws.iter_rows(values_only=True)]
            while rows and all(c is None for c in rows[-1]):
                rows.pop()
            sheets[ws.title] = rows
        wb.close()
        return "table", sheets
    text = read_text(path)
    if ext in ("csv", "tsv"):
        return "table", {"Sheet1": _read_csv(text, ext)}
    if ext == "json":
        return "tree", json.loads(text)
    if ext == "jsonl":
        return "tree", [json.loads(l) for l in text.splitlines() if l.strip()]
    if ext == "yaml":
        import yaml
        docs = list(yaml.load_all(text, getattr(yaml, "CSafeLoader", yaml.SafeLoader)))
        return "tree", docs[0] if len(docs) == 1 else docs
    if ext == "xml":
        if "<!ENTITY" in text:
            raise ConvertError("Varlık tanımı (ENTITY) içeren XML dosyaları güvenlik nedeniyle desteklenmiyor.", "XML files with ENTITY definitions are not supported for security reasons.")
        root = ET.fromstring(text)
        return "tree", {root.tag.rpartition("}")[2]: _xml_value(root)}
    raise ConvertError(f"{ext} okunamıyor.", f"{ext} files cannot be read.")


def _flat(v, prefix="") -> dict:
    out = {}
    for k, x in v.items():
        key = f"{prefix}{k}"
        if isinstance(x, dict) and x:
            out.update(_flat(x, key + "."))
        else:
            out[key] = json.dumps(x, ensure_ascii=False, default=str) if isinstance(x, (list, dict)) else x
    return out


def _records_to_rows(items: list) -> list[list]:
    recs = [_flat(i) if isinstance(i, dict) else {"value": i} for i in items]
    cols = list(dict.fromkeys(k for r in recs for k in r))
    return [cols, *[[r.get(c) for c in cols] for r in recs]]


def as_tables(kind: str, data) -> dict[str, list[list]]:
    if kind == "table":
        return data
    # {"kök": {"satır": [...]}} gibi sarmalayıcıları aç
    while isinstance(data, dict) and len(data) == 1 and isinstance(next(iter(data.values())), (dict, list)):
        data = next(iter(data.values()))
    if isinstance(data, list):
        return {"Sheet1": _records_to_rows(data)}
    if isinstance(data, dict):
        if data and all(isinstance(v, list) and all(isinstance(i, dict) for i in v)
                        for v in data.values()):
            return {str(k): _records_to_rows(v) for k, v in data.items()}
        return {"Sheet1": _records_to_rows([data])}
    return {"Sheet1": [["value"], [data]]}


def _records(rows: list[list]) -> list[dict]:
    if not rows:
        return []
    seen: dict[str, int] = {}
    head = []
    for i, h in enumerate(rows[0]):
        name = str(h) if h not in (None, "") else f"column{i + 1}"
        seen[name] = seen.get(name, 0) + 1
        head.append(name if seen[name] == 1 else f"{name}_{seen[name]}")
    return [dict(zip(head, [*r, *[None] * (len(head) - len(r))])) for r in rows[1:]]


def as_tree(kind: str, data):
    if kind == "tree":
        return data
    if len(data) == 1:
        return _records(next(iter(data.values())))
    return {k: _records(v) for k, v in data.items()}


def _plain(v):
    """YAML/JSON'un doğrudan yazamadığı değerleri (tarih vb.) metne çevirir."""
    if isinstance(v, dict):
        return {str(k): _plain(x) for k, x in v.items()}
    if isinstance(v, (list, tuple)):
        return [_plain(x) for x in v]
    return v if v is None or isinstance(v, (str, int, float, bool)) else (
        v.isoformat() if hasattr(v, "isoformat") else str(v))


def _cell(v) -> str:
    if v is None:
        return ""
    if isinstance(v, bool):
        return "true" if v else "false"
    return v.isoformat(sep=" ") if hasattr(v, "hour") and hasattr(v, "year") else str(v)


def _xml_build(parent: ET.Element, v) -> None:
    if isinstance(v, dict):
        for k, x in v.items():
            if k.startswith("@"):
                parent.set(re.sub(r"[^\w.-]", "_", k[1:]), _cell(x))
            elif k == "#text":
                parent.text = _cell(x)
            else:
                tag = re.sub(r"[^\w.-]", "_", k) or "_"
                tag = tag if re.match(r"[^\W\d]", tag) else "_" + tag
                for item in x if isinstance(x, list) else [x]:
                    _xml_build(ET.SubElement(parent, tag), item)
    elif isinstance(v, list):
        for item in v:
            _xml_build(ET.SubElement(parent, "item"), item)
    else:
        parent.text = re.sub(r"[\x00-\x08\x0b\x0c\x0e-\x1f]", "", _cell(v))


def _table_html(tables: dict[str, list[list]], title: str) -> str:
    out = [f"<html><head><meta charset='utf-8'><title>{html.escape(title)}</title><style>{CSS}"
           "body{max-width:none}@page{size:A4 landscape;margin:12mm}</style></head><body>"]
    for name, rows in tables.items():
        if len(tables) > 1:
            out.append(f"<h2>{html.escape(name)}</h2>")
        out.append("<table>")
        for i, r in enumerate(rows):
            tag = "th" if i == 0 else "td"
            cells = "".join(f"<{tag}>{html.escape(_cell(c))}</{tag}>" for c in r)
            out.append(f"<thead><tr>{cells}</tr></thead><tbody>" if i == 0 else f"<tr>{cells}</tr>")
        out.append("</tbody></table>" if rows else "</table>")
    return "".join(out) + "</body></html>"


def to_data(ctx: Ctx, dst: Path) -> Path:
    try:
        kind, data = load(ctx.src, ctx.info.ext)
    except ConvertError:
        raise
    except Exception as e:
        why = (str(e).splitlines() or [type(e).__name__])[0][:200]
        raise ConvertError(f"Dosya okunamadı: {why}", f"The file could not be read: {why}") from e
    ctx.progress(0.5)
    t = ctx.target
    if t in ("json", "jsonl", "yaml", "xml"):
        tree = _plain(as_tree(kind, data))
        if t == "json":
            dst.write_text(json.dumps(tree, ensure_ascii=False, indent=2), "utf-8")
        elif t == "jsonl":
            if kind == "table" and len(data) > 1:
                tree = [{"sheet": name, **r} for name, rs in tree.items() for r in rs]
            while isinstance(tree, dict) and len(tree) == 1 and isinstance(next(iter(tree.values())), (dict, list)):
                tree = next(iter(tree.values()))
            rows = tree if isinstance(tree, list) else [tree]
            dst.write_text("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in rows), "utf-8")
        elif t == "yaml":
            import yaml
            with dst.open("w", encoding="utf-8") as f:
                yaml.dump(tree, f, getattr(yaml, "CSafeDumper", yaml.SafeDumper), allow_unicode=True,
                          sort_keys=False)
        else:
            if isinstance(tree, dict) and len(tree) == 1 and not isinstance(next(iter(tree.values())), list):
                tag, tree = next(iter(tree.items()))
            else:
                tag = "root"
            root = ET.Element(re.sub(r"[^\w.-]", "_", tag))
            _xml_build(root, tree)
            ET.indent(root)
            ET.ElementTree(root).write(dst, "utf-8", xml_declaration=True)
        return dst

    tables = as_tables(kind, data)
    if t in ("csv", "tsv"):
        files = []
        for name, rows in tables.items():
            safe = re.sub(r'[\\/:*?"<>|]', "_", name)
            out = dst if len(tables) == 1 else ctx.outdir / f"{ctx.stem} - {safe}.{t}"
            # BOM: Excel Türkçe karakterleri doğru açsın
            with out.open("w", encoding="utf-8-sig" if t == "csv" else "utf-8", newline="") as f:
                csv.writer(f, delimiter="," if t == "csv" else "\t").writerows(
                    [_cell(c) for c in r] for r in rows)
            files.append(out)
        return dst if len(files) == 1 else zip_files(files, ctx.outdir / f"{ctx.stem}-{t}.zip", True)
    if t == "xlsx":
        _write_xlsx(ctx, tables, dst)
        return dst
    if t == "md":
        parts = []
        for name, rows in tables.items():
            if len(tables) > 1:
                parts.append(f"## {name}\n")
            for i, r in enumerate(rows):
                parts.append("| " + " | ".join(_cell(c).replace("|", "\\|").replace("\n", "<br>") for c in r) + " |")
                if i == 0:
                    parts.append("|" + " --- |" * len(r))
            parts.append("")
        dst.write_text("\n".join(parts), "utf-8")
        return dst
    page = dst if t == "html" else ctx.outdir / "_page.html"
    page.write_text("<!DOCTYPE html>" + _table_html(tables, ctx.stem), "utf-8")
    if t == "pdf":
        html_to_pdf(ctx, page, dst)
        page.unlink()
    return dst


def _write_xlsx(ctx: Ctx, tables: dict[str, list[list]], dst: Path) -> None:
    import openpyxl
    from openpyxl.cell import WriteOnlyCell
    from openpyxl.cell.cell import ILLEGAL_CHARACTERS_RE
    from openpyxl.styles import Font
    from openpyxl.utils import get_column_letter
    wb = openpyxl.Workbook(write_only=True)
    used: set[str] = set()
    for name, rows in tables.items():
        if len(rows) > 1_048_576:
            raise ConvertError("Excel en fazla 1.048.576 satır tutabilir; bu dosya daha uzun.", "Excel holds at most 1,048,576 rows and this file is longer.")
        title = base = re.sub(r"[\\/*?:\[\]]", "_", name)[:28] or "Sheet"
        n = 2
        while title in used:
            title, n = f"{base}_{n}", n + 1
        used.add(title)
        ws = wb.create_sheet(title)
        for i in range(max((len(r) for r in rows[:200]), default=0)):
            longest = max((len(_cell(r[i])) for r in rows[:200] if i < len(r)), default=8)
            ws.column_dimensions[get_column_letter(i + 1)].width = min(60, max(9, longest + 2))
        ws.freeze_panes = "A2"
        for ri, row in enumerate(rows):
            if ri % 2000 == 0:
                ctx.progress(0.5 + 0.45 * ri / len(rows))
            cells = []
            for v in row:
                if isinstance(v, str):
                    v = ILLEGAL_CHARACTERS_RE.sub("", v)[:32767]
                elif getattr(v, "tzinfo", None):
                    v = v.isoformat()
                c = WriteOnlyCell(ws, v)
                if isinstance(v, str) and v.startswith("="):
                    c.data_type = "s"       # metin, formül olarak çalışmasın
                if ri == 0:
                    c.font = Font(bold=True)
                cells.append(c)
            ws.append(cells)
    wb.save(dst)
