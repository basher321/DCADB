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


def _unsupported_image():
    return AppError("unsupported_file", "Upload a JPG or PNG image.", 415)


def _pdf_is_safe(path: pathlib.Path) -> bool:
    data = path.read_bytes()
    data = PDF_NAME_ESCAPE.sub(lambda m: bytes([int(m.group(1), 16)]), data)
    return PDF_FORBIDDEN.search(data) is None


def _clean_image(src: pathlib.Path, folder: pathlib.Path, temps: list) -> tuple[pathlib.Path, str, int, int]:
    """Open with Pillow (JPEG or PNG only) and re-save without metadata; returns (path, type, w, h)."""
    from PIL import Image, ImageOps

    with warnings.catch_warnings():
        warnings.simplefilter("error", Image.DecompressionBombWarning)
        try:
            with Image.open(src) as probe:
                fmt = probe.format
                if fmt not in ("JPEG", "PNG") or probe.width * probe.height > MAX_PIXELS:
                    raise _unsupported()
                probe.verify()
            with Image.open(src) as img:
                img.load()
                img = ImageOps.exif_transpose(img)
                img.thumbnail((MAX_SIDE, MAX_SIDE))
                if fmt == "JPEG" and img.mode not in ("RGB", "L", "CMYK"):
                    img = img.convert("RGB")
                fd, out_name = tempfile.mkstemp(dir=folder, prefix=".upload-")
                os.close(fd)
                out = pathlib.Path(out_name)
                temps.append(out)
                if fmt == "JPEG":
                    img.save(out, "JPEG", quality=90, optimize=True)  # no exif=, no icc_profile=
                else:
                    img.save(out, "PNG", optimize=True)  # no pnginfo: text chunks dropped
                width, height = img.size
        except AppError:
            raise
        except Exception:
            raise _unsupported() from None
    return out, ("image/jpeg" if fmt == "JPEG" else "image/png"), width, height


def save_upload(fileobj, folder_key: str, max_bytes: int | None = None, images_only: bool = False) -> StoredFile:
    """Store an upload under root/folder_key/<uuid>.<ext>. Raises 413 file_too_large or
    415 unsupported_file. Only temporary files made by this call are ever removed."""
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
            head = f.read(8)
        width = height = None
        if head.startswith(b"%PDF-") and images_only:
            raise _unsupported_image()
        if head.startswith(b"%PDF-"):
            if not _pdf_is_safe(tmp):
                raise _unsupported()
            final_tmp, content_type, ext = tmp, "application/pdf", "pdf"
        else:
            final_tmp, content_type, width, height = _clean_image(tmp, folder, temps)
            ext = "jpg" if content_type == "image/jpeg" else "png"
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
