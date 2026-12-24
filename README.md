# ConvertAnything

Convert videos, audio, images, documents, spreadsheets, subtitles, archives and fonts from one format to another. It runs on your own PC, so your files are never uploaded to the internet.

![ConvertAnything demo](docs/demo.webp)

## Features

- **Fast.** Streams are copied without re-encoding when the formats allow it, and video encoding uses NVIDIA NVENC when available.
- **Batch conversion.** Drop in many files at once, pick a target per type or per file, and download everything as one ZIP.
- **Three quality levels.** Best, Balanced and Small.
- **Liquid glass interface.** Real-time refraction in WebGL2, spring physics and an iOS-style format wheel.
- **English and Turkish.** Switch in the top left corner.

## Screenshots

| Pick a format | Colours follow the file type |
|---|---|
| ![Home screen](docs/home.png) | ![Changing the file type](docs/color.png) |
| **All target formats** | **Progress shown as flowing liquid** |
| ![Format list](docs/formats.png) | ![Converting files](docs/converting.png) |

## Getting started

You need Windows and [Python](https://www.python.org/downloads/) with "Add python.exe to PATH" ticked during setup.

1. Download or clone this repository.
2. Double-click `baslat.bat`.

The first start installs the required packages, including ffmpeg, into `%USERPROFILE%\.convertanything`. The app then opens at `http://127.0.0.1:8420`.

PDF output from documents uses Microsoft Edge or Google Chrome in the background.

## Supported formats

| Type | Reads | Writes |
|---|---|---|
| Video | mp4, mkv, webm, mov, avi, wmv, flv, mpg, ts, 3gp, mts, vob, rmvb and more | mp4, mkv, webm, mov, avi, wmv, flv, m4v, mpg, ts, 3gp, ogv, gif, webp, apng and every audio format |
| Audio | mp3, wav, flac, m4a, ogg, opus, wma, ape, dsf, amr and more | mp3, wav, flac, m4a, ogg, opus, aac, wma, aiff, alac, ac3, mp2, amr, wv, tta, caf, au, mka |
| Image | jpg, png, webp, avif, heic, jxl, gif, svg, psd, camera RAW and more | jpg, png, webp, avif, heic, jxl, gif, tiff, bmp, ico, pdf, jp2, tga, icns, qoi, ppm, pcx, dds |
| Document | pdf, docx, pptx, odt, rtf, epub, html, md, txt, tex, ipynb and more | pdf, docx, pptx, odt, rtf, epub, html, md, txt, tex, rst, org, fb2 |
| Tables and data | xlsx, csv, tsv, json, jsonl, xml, yaml | the same, plus pdf, html, md |
| Subtitles | srt, vtt, ass, ssa, ttml, lrc, sub, sbv, smi | srt, vtt, ass, ssa, ttml, lrc, txt |
| Archive | zip, 7z, tar, tar.gz, tar.bz2, tar.xz | the same |
| Font | ttf, otf, woff, woff2 | the same |

Targets depend on the source file. Password-protected files, RAR archives and scanned PDFs without text (to document formats) are not supported.

## Settings

Set these environment variables before starting the app.

| Variable | Default | Meaning |
|---|---|---|
| `CA_PORT` | `8420` | Port |
| `CA_HOST` | `127.0.0.1` | Address to listen on |
| `CA_MAX_GB` | `10` | Largest file size in GB |
| `CA_ALLOWED_HOSTS` | | Comma-separated host names to accept when `CA_HOST` is not local |

## Project layout

- `convertanything/`: server and converters. `media.py` (ffmpeg), `images.py`, `documents.py`, `files.py`, `engine.py` (job queue), `server.py`
- `web/`: interface without a build step. `stage.js` (wallpaper and glass shaders), `motion.js` (springs), `wheel.js` (format wheel), `i18n.js` (texts), `app.js`
- `tests/test_convert.py`: runs every conversion on generated files and checks the output. `python tests/test_convert.py [type]`

## License

[MIT](LICENSE). The packages installed on first start keep their own licenses; PyMuPDF, for example, is AGPL or commercial.
