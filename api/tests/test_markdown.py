"""BE-08 safe Markdown."""
from app.core.markdown import render


def test_dangerous_things_removed():
    html = render("Hi <script>alert(1)</script> <b onclick=\"x()\">b</b>\n\n[x](javascript:alert(1)) "
                  "[y](JaVaScRiPt:alert(2)) <iframe src=x></iframe>")
    low = html.lower()
    assert "<script" not in low and "onclick" not in low and "javascript:" not in low and "<iframe" not in low
    assert "alert(1)" not in render("<script>alert(1)</script>")


def test_allowed_content_stays():
    md = ("## Vision\n\n- one\n- two\n\n| a | b |\n|---|---|\n| 1 | 2 |\n\n"
          "![pic](/v1/media/123e4567-e89b-12d3-a456-426614174000) ![bad](https://evil.example/x.png)\n\n"
          "[site](/about) [mail](mailto:a@b.co) [web](https://dcaban.org)")
    html = render(md)
    assert "<h2>Vision</h2>" in html and "<li>one</li>" in html and "<table>" in html and "<td>2</td>" in html
    assert 'src="/v1/media/123e4567-e89b-12d3-a456-426614174000"' in html
    assert "evil.example" not in html
    assert 'href="/about"' in html and 'href="mailto:a@b.co"' in html and 'rel="noopener noreferrer"' in html


def test_h1_and_style_removed():
    html = render("# Big\n\n<style>p{}</style>text")
    assert "<h1>" not in html and "<style" not in html and "Big" in html


def test_ordinary_text_kept():
    assert "Key data: 2024" in render("Key data: 2024") and "a &lt; b" in render("a < b")
