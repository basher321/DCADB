"""File storage under STORAGE_ROOT (specs/backend/04_applications.md).

Files live outside the project. A key is private/applications/<application id>/<uuid>.<ext>; it
never contains the uploaded name. Uploads are checked by their content (PDF without active
content, JPEG or PNG that Pillow can open); images are re-saved without metadata. Storage never
deletes a stored file; it only removes the temporary files the same call created.
"""
import hashlib
import os
import pathlib
import re
import tempfile
import uuid
import warnings
from dataclasses import dataclass

from .errors import AppError

KEY_RE = re.compile(r"^[a-z0-9][a-z0-9/_.-]*$")
CHUNK = 64 * 1024
MAX_SIDE = 4000
MAX_PIXELS = 40_000_000
PDF_FORBIDDEN = re.compile(rb"/(JavaScript|JS|Launch|EmbeddedFile)(?![A-Za-z0-9])")
PDF_NAME_ESCAPE = re.compile(rb"#([0-9A-Fa-f]{2})")

_API_DIR = pathlib.Path(__file__).resolve().parents[2]
_root: pathlib.Path | None = None


def _project_dirs() -> list[pathlib.Path]:
    dirs = [_API_DIR]
    if (_API_DIR.parent / ".git").exists():
        dirs.append(_API_DIR.parent)
    return dirs


def configure(path: str | None) -> pathlib.Path:
    """Check and set STORAGE_ROOT; raise RuntimeError (start-up refuses) when it is unusable."""
    global _root
    if not path:
        raise RuntimeError("missing required setting: STORAGE_ROOT")
    p = pathlib.Path(path)
    if not p.is_absolute():
        raise RuntimeError("setting STORAGE_ROOT must be an absolute path")
    if not p.is_dir():
        raise RuntimeError("setting STORAGE_ROOT must be an existing folder")
    p = p.resolve()
    for d in _project_dirs():
        if p == d or d in p.parents:
            raise RuntimeError("setting STORAGE_ROOT must be outside the project folder")
    if not os.access(p, os.W_OK | os.X_OK):
        raise RuntimeError("setting STORAGE_ROOT must be writable")
    _root = p
    return p


def set_root_for_tests(path) -> None:
    global _root
    _root = pathlib.Path(path).resolve()


def root() -> pathlib.Path:
    if _root is None:
        raise AppError("not_configured", "File storage is not set up on this server.", 503)
    return _root


def max_upload_bytes() -> int:
    return int(os.environ.get("UPLOAD_MAX_BYTES") or 5242880)


def path_for(key: str) -> pathlib.Path:
    """The file path of a key; refuses keys that could leave STORAGE_ROOT."""
    if (not isinstance(key, str) or len(key) > 300 or not KEY_RE.fullmatch(key) or ".." in key
            or key.startswith("/")):
        raise ValueError("bad storage key")
    base = root()
    p = (base / key).resolve()
    if base not in p.parents:
        raise ValueError("bad storage key")
    return p


@dataclass
class StoredFile:
    key: str
    content_type: str
    size_bytes: int
    sha256: str
    width: int | None = None
    height: int | None = None


def _mkdirs(folder: pathlib.Path) -> None:
    base = root()
    missing = []
    p = folder
    while p != base and not p.exists():
        missing.append(p)
        p = p.parent
    for d in reversed(missing):
        d.mkdir(mode=0o750, exist_ok=True)
        os.chmod(d, 0o750)


def _sha256(path: pathlib.Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(CHUNK), b""):
            h.update(chunk)
    return h.hexdigest()


def _unsupported():
    return AppError("unsupported_file", "Upload a PDF, JPG or PNG file.", 415)


def _unsupported_document():
    return AppError("unsupported_file", "Upload a PDF or a picture (JPG, PNG, WebP, GIF, BMP or TIFF).", 415)


PDF_STREAM = re.compile(rb"(?<![A-Za-z])stream\r?\n.*?endstream", re.S)
PDF_RAW_FORBIDDEN = re.compile(rb"/(JavaScript|JS|Launch|EmbeddedFile)(?![A-Za-z0-9#])")


def _pdf_outside_streams(data: bytes) -> bytes:
    """The PDF's object dictionaries without stream contents (compressed images, fonts, page text)."""
    return PDF_STREAM.sub(b"stream endstream", data)


def _pdf_defused(data: bytes) -> bytes | None:
    """BE-15 application documents. Scanned PDFs often hold the bytes "/JS" by chance inside compressed
    image streams, so only the object dictionaries are checked. A real script, launch action or embedded
    file there is switched off by renaming its key in place (same length, so the file layout and offsets
    stay valid: /JS -> /JX, /JavaScript -> /JavaScripX, /Launch -> /Launcx, /EmbeddedFile -> /EmbeddedFilx).
    Returns the safe bytes, or None when a hidden (#-escaped) form is left that cannot be renamed."""
    renamed = {b"JavaScript": b"JavaScripX", b"JS": b"JX", b"Launch": b"Launcx", b"EmbeddedFile": b"EmbeddedFilx"}
    out, pos = [], 0
    for m in PDF_STREAM.finditer(data):
        out.append(PDF_RAW_FORBIDDEN.sub(lambda n: b"/" + renamed[n.group(1)], data[pos:m.start()]))
        out.append(data[m.start():m.end()])
        pos = m.end()
    out.append(PDF_RAW_FORBIDDEN.sub(lambda n: b"/" + renamed[n.group(1)], data[pos:]))
    safe = b"".join(out)
    outside = PDF_NAME_ESCAPE.sub(lambda m: bytes([int(m.group(1), 16)]), _pdf_outside_streams(safe))
    return None if PDF_FORBIDDEN.search(outside) else safe


HEIF_BRANDS = {b"heic", b"heix", b"hevc", b"hevx", b"heim", b"heis", b"mif1", b"msf1", b"avif"}


def _unsupported_image():
    return AppError("unsupported_file", "Upload a JPG or PNG image.", 415)


def _pdf_is_safe(path: pathlib.Path) -> bool:
    data = path.read_bytes()
    data = PDF_NAME_ESCAPE.sub(lambda m: bytes([int(m.group(1), 16)]), data)
    return PDF_FORBIDDEN.search(data) is None


IMAGE_TYPES = {"JPEG": ("image/jpeg", "jpg"), "PNG": ("image/png", "png"), "WEBP": ("image/webp", "webp")}


def _clean_image(src: pathlib.Path, folder: pathlib.Path, temps: list, allow_webp: bool = False,
                 square: int | None = None, any_image: bool = False,
                 max_side: int | None = None) -> tuple[pathlib.Path, str, int, int]:
    """Open with Pillow (JPEG or PNG; WebP when allowed) and re-save without metadata;
    optionally centre-cropped to a square of `square` px. Returns (path, type, w, h).
    any_image (BE-15, application documents): phone MPO photos, WebP, GIF, BMP and TIFF are accepted too
    and saved as JPEG (PNG when the picture has transparency)."""
    from PIL import Image, ImageOps

    with warnings.catch_warnings():
        warnings.simplefilter("error", Image.DecompressionBombWarning)
        try:
            with Image.open(src) as probe:
                fmt = probe.format
                allowed = ("JPEG", "PNG", "WEBP") if allow_webp else ("JPEG", "PNG")
                if any_image:
                    allowed += ("MPO", "WEBP", "GIF", "BMP", "TIFF")
                if fmt not in allowed or probe.width * probe.height > MAX_PIXELS:
                    raise _unsupported_document() if any_image else _unsupported()
                probe.verify()
            with Image.open(src) as img:
                img.load()
                img = ImageOps.exif_transpose(img)
                if square:
                    from PIL import ImageOps as _ops
                    img = _ops.fit(img, (square, square), centering=(0.5, 0.5))
                else:
                    img.thumbnail((max_side or MAX_SIDE, max_side or MAX_SIDE))
                if fmt == "MPO" or (fmt not in ("JPEG", "PNG") and not (fmt == "WEBP" and allow_webp)):
                    alpha = img.mode in ("RGBA", "LA", "PA") or (img.mode == "P" and "transparency" in img.info)
                    fmt = "PNG" if alpha else "JPEG"
                    if fmt == "PNG" and img.mode not in ("RGBA", "LA", "RGB", "L"):
                        img = img.convert("RGBA")
                if fmt == "JPEG" and img.mode not in ("RGB", "L", "CMYK"):
                    img = img.convert("RGB")
                fd, out_name = tempfile.mkstemp(dir=folder, prefix=".upload-")
                os.close(fd)
                out = pathlib.Path(out_name)
                temps.append(out)
                if fmt == "JPEG":
                    img.save(out, "JPEG", quality=90, optimize=True)  # no exif=, no icc_profile=
                elif fmt == "WEBP":
                    img.save(out, "WEBP", quality=90)  # no exif=, no icc_profile=
                else:
                    img.save(out, "PNG", optimize=True)  # no pnginfo: text chunks dropped
                width, height = img.size
        except AppError:
            raise
        except Exception:
            raise (_unsupported_document() if any_image else _unsupported()) from None
    return out, IMAGE_TYPES[fmt][0], width, height


MP4_BRANDS = {b"isom", b"iso2", b"iso4", b"iso5", b"iso6", b"mp41", b"mp42", b"avc1", b"M4V ", b"M4A ", b"dash",
              b"mmp4", b"f4v "}


def is_mp4(head: bytes) -> bool:
    """BE-08: bytes 4..8 are 'ftyp' and the major brand is an MP4 brand."""
    return len(head) >= 12 and head[4:8] == b"ftyp" and head[8:12] in MP4_BRANDS


def save_upload(fileobj, folder_key: str, max_bytes: int | None = None, images_only: bool = False,
                limits: dict | None = None, allow_webp: bool = False, square: int | None = None,
                any_image: bool = False) -> StoredFile:
    """Store an upload under root/folder_key/<uuid>.<ext>. Raises 413 file_too_large or
    415 unsupported_file. Only temporary files made by this call are ever removed."""
    if limits:  # BE-08 media library: per-kind limits {"image": n, "pdf": n, "video": n}
        max_bytes = max(limits.values())
    max_bytes = max_bytes or max_upload_bytes()
    folder = path_for(folder_key + "/x").parent
    _mkdirs(folder)
    temps: list[pathlib.Path] = []
    try:
        fd, tmp_name = tempfile.mkstemp(dir=folder, prefix=".upload-")
        tmp = pathlib.Path(tmp_name)
        temps.append(tmp)
        size = 0
        with os.fdopen(fd, "wb") as out:
            while True:
                chunk = fileobj.read(CHUNK)
                if not chunk:
                    break
                size += len(chunk)
                if size > max_bytes:
                    raise AppError("file_too_large", f"The file is larger than {max_bytes // (1024 * 1024)} MB.",
                                   413)
                out.write(chunk)
        if size == 0:
            raise _unsupported()
        with open(tmp, "rb") as f:
            head = f.read(16)
        width = height = None
        if head.startswith(b"%PDF-") and (images_only or (limits is not None and "pdf" not in limits)):
            raise _unsupported_image()
        if any_image and head[4:8] == b"ftyp" and head[8:12] in HEIF_BRANDS:
            raise AppError("unsupported_file", "iPhone HEIC photos cannot be read. On the iPhone choose Settings > "
                           "Camera > Formats > Most Compatible, or upload a screenshot or a PDF instead.", 415)
        if head.startswith(b"%PDF-"):
            if any_image:
                raw = tmp.read_bytes()
                safe = _pdf_defused(raw)
                if safe is None:
                    raise AppError("unsupported_file", "This PDF contains scripts or attached files. Save or print "
                                   "it as a new PDF, or upload a photo of the document.", 415)
                if safe != raw:
                    tmp.write_bytes(safe)
            elif not _pdf_is_safe(tmp):
                raise _unsupported()
            final_tmp, content_type, ext = tmp, "application/pdf", "pdf"
        elif limits is not None and "video" in limits and is_mp4(head):
            final_tmp, content_type, ext = tmp, "video/mp4", "mp4"
        else:
            if limits is not None and "image" not in limits:
                raise _unsupported()
            final_tmp, content_type, width, height = _clean_image(tmp, folder, temps, allow_webp=allow_webp,
                                                                  square=square, any_image=any_image)
            ext = {"image/jpeg": "jpg", "image/png": "png", "image/webp": "webp"}[content_type]
        if limits is not None:
            kind = {"application/pdf": "pdf", "video/mp4": "video"}.get(content_type, "image")
            if final_tmp.stat().st_size > limits[kind] or size > limits[kind]:
                raise AppError("file_too_large", f"This {kind} is larger than {limits[kind] // (1024 * 1024)} MB.",
                               413)
        key = f"{folder_key}/{uuid.uuid4()}.{ext}"
        target = path_for(key)
        digest, final_size = _sha256(final_tmp), final_tmp.stat().st_size
        if final_size > max_bytes:
            raise AppError("file_too_large", f"The file is larger than {max_bytes // (1024 * 1024)} MB.", 413)
        os.replace(final_tmp, target)
        temps.remove(final_tmp)
        os.chmod(target, 0o640)
        return StoredFile(key, content_type, final_size, digest, width, height)
    finally:
        for t in temps:  # only the temporary files this call created
            try:
                t.unlink()
            except FileNotFoundError:
                pass


def write_new(key: str, data: bytes) -> tuple[int, str]:
    """Write bytes the server made itself (for example a receipt PDF) under a fixed key, via a temp
    file and os.replace. Returns (size, sha256). Never deletes anything else."""
    target = path_for(key)
    _mkdirs(target.parent)
    fd, tmp_name = tempfile.mkstemp(dir=target.parent, prefix=".write-")
    tmp = pathlib.Path(tmp_name)
    try:
        with os.fdopen(fd, "wb") as out:
            out.write(data)
        os.replace(tmp, target)
    finally:
        try:
            tmp.unlink()
        except FileNotFoundError:
            pass
    os.chmod(target, 0o640)
    return len(data), hashlib.sha256(data).hexdigest()


def range_response(path: pathlib.Path, range_header: str | None, media_type: str, headers: dict):
    """BE-08: serve a file, honouring one HTTP Range ("bytes=a-b", "a-" or "-n") with 206 and exactly
    the requested bytes (read in chunks); an unusable range gives 416; no range gives 200."""
    from starlette.responses import FileResponse, Response, StreamingResponse

    size = path.stat().st_size
    headers = {**headers, "Accept-Ranges": "bytes"}
    m = re.fullmatch(r"bytes=(\d*)-(\d*)", (range_header or "").strip())
    if not range_header:
        return FileResponse(path, media_type=media_type, headers=headers)
    if not m or (m.group(1) == "" and m.group(2) == ""):
        return Response(status_code=416, headers={**headers, "Content-Range": f"bytes */{size}"})
    if m.group(1) == "":
        start, end = max(0, size - int(m.group(2))), size - 1
    else:
        start = int(m.group(1))
        end = min(int(m.group(2)), size - 1) if m.group(2) else size - 1
    if start >= size or start > end:
        return Response(status_code=416, headers={**headers, "Content-Range": f"bytes */{size}"})
    length = end - start + 1

    def chunks():
        with open(path, "rb") as f:
            f.seek(start)
            left = length
            while left > 0:
                data = f.read(min(CHUNK, left))
                if not data:
                    break
                left -= len(data)
                yield data

    return StreamingResponse(chunks(), status_code=206, media_type=media_type,
                             headers={**headers, "Content-Range": f"bytes {start}-{end}/{size}",
                                      "Content-Length": str(length)})


# --- BE-17 chat files -----------------------------------------------------------------------------------------------

OOXML = {"word/document.xml": ("application/vnd.openxmlformats-officedocument.wordprocessingml.document", "docx"),
         "xl/workbook.xml": ("application/vnd.openxmlformats-officedocument.spreadsheetml.sheet", "xlsx"),
         "ppt/presentation.xml": ("application/vnd.openxmlformats-officedocument.presentationml.presentation", "pptx")}
CHAT_EXT = {"image/jpeg": "jpg", "image/png": "png", "image/webp": "webp", "video/mp4": "mp4", "video/webm": "webm",
            "audio/webm": "weba", "audio/ogg": "ogg", "audio/mp4": "m4a", "audio/mpeg": "mp3", "audio/wav": "wav",
            "application/pdf": "pdf", "text/plain": "txt", "text/csv": "csv"}
CHAT_EXT.update({ct: ext for ct, ext in OOXML.values()})
CHAT_IMAGE_SIDE = 2000


def chat_max_bytes() -> int:
    return int(os.environ.get("CHAT_UPLOAD_MAX_BYTES") or 16 * 1024 * 1024)


def _chat_unsupported():
    return AppError("unsupported_file", "This kind of file cannot be sent. Send a picture, PDF, Word, Excel, "
                    "PowerPoint, text or CSV file, audio or an MP4 video.", 415)


def _ooxml_type(path: pathlib.Path) -> str | None:
    """A .docx/.xlsx/.pptx: a ZIP with its main part, no macros. Nothing is extracted."""
    import zipfile
    try:
        with zipfile.ZipFile(path) as z:
            names = z.namelist()
            if len(names) > 20000:
                return None
            lowered = {n.lower() for n in names}
            if any(n.endswith("vbaproject.bin") or n.endswith(".bin") and "activex" in n for n in lowered):
                return None
            if "[content_types].xml" not in lowered:
                return None
            types = z.read("[Content_Types].xml")[:200_000].lower()
            if b"macroenabled" in types:
                return None
            for part, (ct, _) in OOXML.items():
                if part in names:
                    return ct
    except Exception:
        return None
    return None


def _sniff_chat(path: pathlib.Path, head: bytes, filename: str, voice: bool) -> str | None:
    """Content type of a non-picture chat file, from its bytes (the name only picks text vs CSV)."""
    if head.startswith(b"%PDF-"):
        return "application/pdf"
    if head[4:8] == b"ftyp":
        if head[8:12] in (b"M4A ", b"M4B ") or voice:
            return "audio/mp4"
        return "video/mp4" if is_mp4(head) else None
    if head.startswith(b"\x1a\x45\xdf\xa3"):  # EBML (WebM)
        if voice:
            return "audio/webm"
        with open(path, "rb") as f:
            start = f.read(8192)
        return "video/webm" if re.search(rb"V_(VP8|VP9|AV1)", start) else "audio/webm"
    if head.startswith(b"OggS"):
        return "audio/ogg"
    if head.startswith(b"ID3") or head[:2] in (b"\xff\xfb", b"\xff\xf3", b"\xff\xf2"):
        return "audio/mpeg"
    if head.startswith(b"RIFF") and head[8:12] == b"WAVE":
        return "audio/wav"
    if head.startswith(b"PK\x03\x04"):
        return _ooxml_type(path)
    low = filename.lower()
    if low.endswith((".txt", ".csv")):
        data = path.read_bytes()
        if b"\x00" in data:
            return None
        try:
            data.decode("utf-8")
        except UnicodeDecodeError:
            return None
        return "text/csv" if low.endswith(".csv") else "text/plain"
    return None


IMAGE_MAGIC = (b"\xff\xd8\xff", b"\x89PNG", b"GIF8", b"BM", b"II*\x00", b"MM\x00*")


def save_chat_file(fileobj, folder_key: str, filename: str, voice: bool = False) -> tuple[StoredFile, str]:
    """BE-17: store a chat file under root/folder_key/<uuid>.<ext>. Returns (stored, kind) with kind
    image|video|audio|voice|document. Pictures are re-saved without metadata (at most 2000 px); PDFs have
    scripts switched off (as BE-15); Office files must be macro-free .docx/.xlsx/.pptx. Raises 413/415."""
    max_bytes = chat_max_bytes()
    folder = path_for(folder_key + "/x").parent
    _mkdirs(folder)
    temps: list[pathlib.Path] = []
    try:
        fd, tmp_name = tempfile.mkstemp(dir=folder, prefix=".upload-")
        tmp = pathlib.Path(tmp_name)
        temps.append(tmp)
        size = 0
        with os.fdopen(fd, "wb") as out:
            while True:
                chunk = fileobj.read(CHUNK)
                if not chunk:
                    break
                size += len(chunk)
                if size > max_bytes:
                    raise AppError("file_too_large", f"The file is larger than {max_bytes // (1024 * 1024)} MB.",
                                   413)
                out.write(chunk)
        if size == 0:
            raise _chat_unsupported()
        with open(tmp, "rb") as f:
            head = f.read(16)
        width = height = None
        if head[4:8] == b"ftyp" and head[8:12] in HEIF_BRANDS:
            raise AppError("unsupported_file", "iPhone HEIC photos cannot be read. On the iPhone choose Settings > "
                           "Camera > Formats > Most Compatible, or send a screenshot instead.", 415)
        is_image = head.startswith(IMAGE_MAGIC) or (head.startswith(b"RIFF") and head[8:12] == b"WEBP")
        if is_image:
            final_tmp, content_type, width, height = _clean_image(tmp, folder, temps, allow_webp=True, any_image=True,
                                                                  max_side=CHAT_IMAGE_SIDE)
            kind = "image"
        else:
            content_type = _sniff_chat(tmp, head, filename, voice)
            if content_type is None:
                raise _chat_unsupported()
            if content_type == "application/pdf":
                raw = tmp.read_bytes()
                safe = _pdf_defused(raw)
                if safe is None:
                    raise AppError("unsupported_file", "This PDF contains scripts or attached files. Save or print "
                                   "it as a new PDF and send that.", 415)
                if safe != raw:
                    tmp.write_bytes(safe)
            final_tmp = tmp
            kind = ("voice" if voice else "audio") if content_type.startswith("audio/") else \
                "video" if content_type.startswith("video/") else "document"
        key = f"{folder_key}/{uuid.uuid4()}.{CHAT_EXT[content_type]}"
        target = path_for(key)
        digest, final_size = _sha256(final_tmp), final_tmp.stat().st_size
        os.replace(final_tmp, target)
        temps.remove(final_tmp)
        os.chmod(target, 0o640)
        return StoredFile(key, content_type, final_size, digest, width, height), kind
    finally:
        for t in temps:  # only the temporary files this call created
            try:
                t.unlink()
            except FileNotFoundError:
                pass
