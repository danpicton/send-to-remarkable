import io
from html import escape
from uuid import uuid4

from ebooklib import epub
from lxml import etree, html
from weasyprint import HTML
from weasyprint.urls import URLFetcher, URLFetcherResponse

from app.document import Document
from app.extraction.article import Article, sanitize_html
from app.filenames import safe_filename

CSS = """
@page { size: A5; margin: 16mm 14mm 18mm;
  @bottom-center { content: counter(page); font-size: 9pt; color: #555; }
}
body { font-family: "DejaVu Serif", Georgia, serif;
  line-height: 1.5; color: #111; }
h1 { font-size: 1.833333rem; line-height: 1.2; }
h2 { font-size: 1.416667rem; } h3 { font-size: 1.166667rem; }
h1, h2, h3, h4 { break-after: avoid; } p { margin: 0 0 .8em; orphans: 3; widows: 3; }
a { color: inherit; text-decoration: underline; overflow-wrap: anywhere; }
.byline, .source { font-family: sans-serif; font-size: 9pt; color: #444; }
header { border-bottom: 1px solid #aaa; margin-bottom: 1.5em; padding-bottom: .7em; }
blockquote { border-left: 2px solid #888; margin: 1em 0; padding-left: 1em; }
li { margin-bottom: .35em; } pre { white-space: pre-wrap; } code { overflow-wrap: anywhere; }
table { border-collapse: collapse; width: 100%; font-size: .85em; }
img { max-width: 100%; max-height: 160mm; object-fit: contain; }
td, th { border: 1px solid #aaa; padding: .3em; overflow-wrap: anywhere; }
"""


class ImageFetcher(URLFetcher):
    def __init__(self, assets: dict[str, bytes]):
        super().__init__()
        self.assets = assets

    def fetch(self, url, headers=None):
        if url not in self.assets:
            raise ValueError("Unknown document resource")
        return URLFetcherResponse(url, self.assets[url], {"Content-Type": "image/jpeg"})


def article_body(article: Article, paths: dict[str, str] | None = None) -> str:
    content = html.fromstring(sanitize_html(article.html, article.url, images=True))
    for node in content.iter("img"):
        path = (paths or {}).get(node.get("src"))
        if path:
            node.set("src", path)
        else:
            node.tag = "span"
            node.text = node.get("alt", "")
            node.attrib.clear()
    heading = content.find(".//h1")
    if heading is not None and " ".join(heading.text_content().split()) == " ".join(
        article.title.split()
    ):
        heading.drop_tree()
    body = etree.tostring(content, encoding="unicode", method="xml")
    byline = " · ".join(escape(x) for x in (article.author, article.published) if x)
    return (
        f'<header><h1>{escape(article.title)}</h1><p class="byline">{byline}</p>'
        f'<p class="source">Source: <a href="{escape(article.url, quote=True)}">'
        f"{escape(article.url)}</a></p></header>" + body
    )


def convert(
    article: Article, format: str, pdf_font_size: int = 12, images: dict[str, bytes] | None = None
) -> Document:
    images = images or {}
    prefix = "asset:" if format == "pdf" else "images/"
    paths = {src: f"{prefix}{i}.jpg" for i, src in enumerate(images)}
    assets = {paths[src]: data for src, data in images.items()}
    body = article_body(article, paths)
    if format == "pdf":
        if pdf_font_size not in (10, 11, 12):
            raise ValueError("Unsupported PDF text size")
        markup = (
            f'<!doctype html><html lang="en"><head><meta charset="utf-8">'
            f'<title>{escape(article.title)}</title><meta name="author" '
            f'content="{escape(article.author or "", quote=True)}">'
            f"<style>html {{ font-size: {pdf_font_size}pt; }}{CSS}</style></head>"
            f"<body>{body}</body></html>"
        )
        data = HTML(string=markup, url_fetcher=ImageFetcher(assets)).write_pdf()
        mime = "application/pdf"
    elif format == "epub":
        book = epub.EpubBook()
        book.set_identifier(str(uuid4()))
        book.set_title(article.title)
        book.set_language(article.language)
        if article.author:
            book.add_author(article.author)
        if article.published:
            book.add_metadata("DC", "date", article.published)
        book.add_metadata("DC", "source", article.url)
        chapter = epub.EpubHtml(
            title=article.title, file_name="article.xhtml", lang=article.language
        )
        chapter.content = body
        style = epub.EpubItem(
            uid="style",
            file_name="style.css",
            media_type="text/css",
            content=b"body { line-height: 1.5; } p { margin: 0 0 .8em; } "
            b"img { max-width: 100%; height: auto; } "
            b"blockquote { margin: 1em; } a { overflow-wrap: anywhere; }",
        )
        chapter.add_item(style)
        book.add_item(style)
        book.add_item(chapter)
        for path, data in assets.items():
            book.add_item(epub.EpubItem(file_name=path, media_type="image/jpeg", content=data))
        book.toc = (epub.Link("article.xhtml", article.title, "article"),)
        book.spine = ["nav", chapter]
        book.add_item(epub.EpubNcx())
        book.add_item(epub.EpubNav())
        output = io.BytesIO()
        epub.write_epub(output, book, {})
        data = output.getvalue()
        mime = "application/epub+zip"
    else:
        raise ValueError("Unknown document format")
    return Document(data=data, filename=safe_filename(article.title, format), media_type=mime)
