from io import BytesIO
from pathlib import Path
from zipfile import ZipFile

import pytest
from lxml import etree
from PIL import Image
from pypdf import PdfReader

from app.conversion.documents import convert
from app.extraction.article import TrafilaturaExtractor
from app.extraction.fetch import FetchedPage, PublicFetcher
from app.extraction.images import fetch_images


@pytest.mark.parametrize("format", ["epub", "pdf"])
async def test_inline_images_survive_conversion_offline(format, monkeypatch):
    fixture = (Path(__file__).parent / "fixtures/article.html").read_bytes()
    content = fixture.replace(
        b"<h2>Learning to look",
        b'<img src="/garden.png" alt="Garden plan"><img src="/bad.png" alt="Missing plan">'
        b"<h2>Learning to look",
    )
    article = TrafilaturaExtractor().extract(content, "https://example.org/story", images=True)
    png = BytesIO()
    Image.new("RGB", (128, 64), "green").save(png, "PNG")

    async def fetch(self, url, *, image):
        assert image
        return FetchedPage(png.getvalue() if url.endswith("/garden.png") else b"invalid", url)

    monkeypatch.setattr(PublicFetcher, "fetch", fetch)
    images = await fetch_images(article, timeout=3)
    assert images.keys() == {"https://example.org/garden.png"}
    output = BytesIO(convert(article, format, images=images).data)
    if format == "pdf":
        pages = PdfReader(output).pages
        embedded = {image.data for page in pages for image in page.images}
        assert len(embedded) == 1
        assert Image.open(BytesIO(embedded.pop())).size == (128, 64)
        assert "Missing plan" in " ".join(page.extract_text() for page in pages)
    else:
        with ZipFile(output) as book:
            chapter = etree.fromstring(book.read("EPUB/article.xhtml"))
            (img,) = chapter.xpath("//*[local-name()='img']")
            assert img.get("alt") == "Garden plan"
            assert img.xpath("following::*[local-name()='h2']")
            path = img.get("src")
            assert book.read("EPUB/" + path) == images["https://example.org/garden.png"]
            manifest = etree.fromstring(book.read("EPUB/content.opf"))
            assert manifest.xpath("//*[@href=$path]/@media-type", path=path) == ["image/jpeg"]
            assert "Missing plan" in "".join(chapter.itertext())
