import asyncio
from io import BytesIO
from itertools import islice

from lxml import html
from PIL import Image, ImageOps

from app.errors import AppError
from app.extraction.article import Article
from app.extraction.fetch import PublicFetcher


def prepare_image(data: bytes) -> bytes | None:
    with Image.open(BytesIO(data), formats=("JPEG", "PNG", "WEBP", "GIF")) as image:
        if image.width * image.height > 8_000_000 or min(image.size) < 2:
            return None
        image.thumbnail((1600, 1600))
        frame = ImageOps.exif_transpose(image).convert("RGBA")
        background = Image.new("RGB", frame.size, "white")
        background.paste(frame, mask=frame.getchannel("A"))
        output = BytesIO()
        background.save(output, "JPEG", quality=85)
        return output.getvalue()


async def fetch_images(article: Article, timeout: float) -> dict[str, bytes]:
    sources = dict.fromkeys(html.fromstring(article.html).xpath("//img/@src"))
    fetcher = PublicFetcher(max_bytes=2 * 1024 * 1024, timeout=min(3, timeout))
    images = {}
    try:
        async with asyncio.timeout(timeout):
            for src in islice(sources, 8):
                try:
                    page = await fetcher.fetch(src, image=True)
                except AppError:
                    continue
                try:
                    data = prepare_image(page.content)
                except Exception:
                    # Decoder errors vary by image plugin. Keep the article readable.
                    continue
                if data:
                    images[src] = data
    except TimeoutError:
        pass
    return images
