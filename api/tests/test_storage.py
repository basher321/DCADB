"""BE-04 file storage (specs/backend/04_applications.md). Files go to a pytest tmp_path."""
import io
import uuid

import pytest
from PIL import Image

from app.core import storage
from app.core.errors import AppError
from conftest import make_image, make_pdf


def _folder():
    return f"private/applications/{uuid.uuid4()}"


def _files(root):
    return sorted(p.relative_to(root).as_posix() for p in root.rglob("*") if p.is_file())


def test_pdf_ok_and_key_shape(_temporary_storage):
    folder = _folder()
    f = storage.save_upload(io.BytesIO(make_pdf()), folder)
    assert f.content_type == "application/pdf" and f.key.startswith(folder + "/") and f.key.endswith(".pdf")
    assert len(f.sha256) == 64 and f.size_bytes == len(make_pdf())
    assert _files(_temporary_storage) == [f.key]
    assert storage.path_for(f.key).read_bytes() == make_pdf()


@pytest.mark.parametrize("data", [b"MZ\x90\x00\x03\x00\x00\x00" + b"\x00" * 200,  # a Windows .exe
                                  b"GIF89a" + b"\x00" * 100, b"hello, I am text", b""])
def test_not_pdf_jpeg_or_png_is_415(_temporary_storage, data):
    with pytest.raises(AppError) as e:
        storage.save_upload(io.BytesIO(data), _folder())
    assert e.value.code == "unsupported_file" and e.value.status == 415
    assert _files(_temporary_storage) == []


@pytest.mark.parametrize("bad", [b"<< /S /JavaScript /JS (app.alert(1)) >>", b"<< /OpenAction << /S /Launch >> >>",
                                 b"<< /EmbeddedFile 3 0 R >>", b"<< /S /J#61vaScript >>"])
def test_pdf_with_active_content_is_415(_temporary_storage, bad):
    with pytest.raises(AppError) as e:
        storage.save_upload(io.BytesIO(make_pdf(bad)), _folder())
    assert e.value.code == "unsupported_file"
    assert _files(_temporary_storage) == []


def test_jpeg_gps_removed_and_png_ok(_temporary_storage):
    original = make_image("JPEG", gps=True)
    assert Image.open(io.BytesIO(original)).getexif().get_ifd(0x8825)  # the sample really has GPS
    f = storage.save_upload(io.BytesIO(original), _folder())
    assert f.content_type == "image/jpeg" and f.key.endswith(".jpg") and (f.width, f.height) == (64, 48)
    with Image.open(storage.path_for(f.key)) as saved:
        assert len(saved.getexif()) == 0 and "exif" not in saved.info
    p = storage.save_upload(io.BytesIO(make_image("PNG")), _folder())
    assert p.content_type == "image/png" and p.key.endswith(".png")


def test_big_image_is_shrunk(_temporary_storage):
    f = storage.save_upload(io.BytesIO(make_image("PNG", size=(4500, 300))), _folder())
    assert max(f.width, f.height) == 4000


def test_six_mb_is_413_and_leaves_nothing(_temporary_storage):
    data = b"%PDF-1.4\n" + b"0" * (6 * 1024 * 1024)
    with pytest.raises(AppError) as e:
        storage.save_upload(io.BytesIO(data), _folder())
    assert e.value.code == "file_too_large" and e.value.status == 413
    assert _files(_temporary_storage) == []  # the temp file is gone too


@pytest.mark.parametrize("key", ["private/../x", "../etc/passwd", "/etc/passwd", "Private/A.pdf", "a" * 301, ""])
def test_bad_keys_refused(key):
    with pytest.raises(ValueError):
        storage.path_for(key)


def test_configure_refuses_bad_roots(tmp_path):
    with pytest.raises(RuntimeError):
        storage.configure("relative/path")
    with pytest.raises(RuntimeError):
        storage.configure(str(tmp_path / "missing"))
    with pytest.raises(RuntimeError):
        storage.configure(str(storage._API_DIR))  # inside the project
    with pytest.raises(RuntimeError):
        storage.configure(None)
