"""
TJSC Informativo Scraper
------------------------
Downloads PDF editions of "Informativo da Jurisprudência Catarinense" from the TJSC portal.

Uses Playwright with a real browser to bypass JS-based bot detection.
Goes directly to busca.tjsc.jus.br/jurisprudencia/infojurisprudencia.jsp
and clicks Pesquisar to list all editions.

Usage:
    uv run scraper/tjsc_informativos.py            # downloads up to 50 editions
    uv run scraper/tjsc_informativos.py --max 5    # downloads up to 5 editions
    uv run scraper/tjsc_informativos.py --headless # headless mode (future automation)
"""

import argparse
import asyncio
import base64
import logging
import re
from pathlib import Path
from urllib.parse import urljoin

from logging.handlers import TimedRotatingFileHandler
logger = logging.getLogger(__name__)

from playwright.async_api import Page, async_playwright

DATA_DIR = Path(__file__).parent.parent / "data" / "informativos"
SEARCH_URL = "http://busca.tjsc.jus.br/jurisprudencia/infojurisprudencia.jsp" # Futuro busca.tjsc.jus.br/jurisprudencia/
DELAY_BETWEEN_DOWNLOADS = 1500


async def navigate_to_results(page: Page) -> None:
    """
    Navigate directly to the informativo search page and trigger a search.
    """
    logger.info("Opening informativo search page...")
    await page.goto(SEARCH_URL, wait_until="domcontentloaded", timeout=30000)
    await page.wait_for_timeout(1000)

    logger.info("Clicking 'Pesquisar'...")
    await page.get_by_role("button", name=re.compile(r"pesquisar", re.IGNORECASE)).click()
    await page.wait_for_load_state("domcontentloaded")
    await page.wait_for_timeout(2000)


async def _collect_entries_on_page(page: Page, seen_editions: set[str]) -> list[dict]:
    """
    Collect unique informativo editions from the current results page.
    Deduplicates by edition number (e.g. '158'), not by URL.
    """
    all_links = page.get_by_role("link")
    count = await all_links.count()
    new_items = []
    for i in range(count):
        link = all_links.nth(i)
        text = (await link.inner_text()).strip()
        href = await link.get_attribute("href") or ""
        if not text or "categoria=informativo" not in href:
            continue
        edition = parse_edition(text)
        if edition in seen_editions:
            continue
        seen_editions.add(edition)
        full_url = urljoin(page.url, href)
        new_items.append({
            "text": text,
            "href": full_url,
            "edition": edition,
        })
    return new_items


# Base URL template for pagination (ps=50 for max results per page)
_AJAX_URL = (
    "infoajax.do?q=&only_ementa=&frase=&excluir=&qualquer=&&prox1=&prox2=&proxc="
    "&sort=dtJulgamento desc&ps=50&busca=avancada&pg={pg}"
    "&categoria=informativo&flapto=1"
    "&radio_campo=ementa&radio_campo=tituloInformativo"
)


async def discover_links(page: Page, target: int) -> list[dict]:
    """
    Paginate through search results collecting unique editions until we have enough.
    """
    seen: set[str] = set()
    informativos: list[dict] = []

    # Page 1 is already loaded
    new = await _collect_entries_on_page(page, seen)
    informativos.extend(new)
    logger.info("page 1: +%d editions (total %d)", len(new), len(informativos))

    pg = 2
    while len(informativos) < target and pg <= 500:
        ajax_url = _AJAX_URL.format(pg=pg)
        await page.evaluate(f'loadResultados("{ajax_url}")')
        await page.wait_for_timeout(2000)

        new = await _collect_entries_on_page(page, seen)
        if not new:
            # No new editions found — might still be same edition, keep going
            # But if we've gone 5 pages with nothing new, stop
            lookahead = 0
            while lookahead < 5 and not new and pg + lookahead <= 500:
                lookahead += 1
                pg += 1
                ajax_url = _AJAX_URL.format(pg=pg)
                await page.evaluate(f'loadResultados("{ajax_url}")')
                await page.wait_for_timeout(1500)
                new = await _collect_entries_on_page(page, seen)
            if not new:
                logger.info("No more editions found after page %d", pg)
                break

        informativos.extend(new)
        logger.info("page %d: +%d editions (total %d)", pg, len(new), len(informativos))
        pg += 1

    return informativos


def parse_edition(text: str) -> str:
    """
    Extract edition number from link text, e.g. 'Informativo n. 159' → '159'.
    """
    match = re.search(r"\d+", text)
    return match.group().zfill(3) if match else "000"


async def save_as_pdf(page: Page, url: str, output_path: Path) -> None:
    """
    Navigate to the full informativo page and print to PDF via CDP.
    """
    await page.goto(url, wait_until="domcontentloaded", timeout=30000)
    await page.wait_for_timeout(2000)

    # Ctrl+P → Save as PDF via Chrome DevTools Protocol
    cdp = await page.context.new_cdp_session(page)
    result = await cdp.send("Page.printToPDF", {
        "printBackground": True,
        "paperWidth": 8.27,
        "paperHeight": 11.69,
        "marginTop": 0.59,
        "marginBottom": 0.59,
        "marginLeft": 0.59,
        "marginRight": 0.59,
    })
    await cdp.detach()
    output_path.write_bytes(base64.b64decode(result["data"]))


async def scrape(max_editions: int, headless: bool) -> None:
    """
    Search TJSC informativos, paginate to collect entries, and download each as PDF.
    """
    DATA_DIR.mkdir(parents=True, exist_ok=True)

    async with async_playwright() as p:
        browser = await p.chromium.launch(
            headless=headless,
            args=["--disable-blink-features=AutomationControlled"],
        )
        context = await browser.new_context(
            viewport={"width": 1280, "height": 900},
            user_agent=(
                "Mozilla/5.0 (X11; Linux x86_64) "
                "AppleWebKit/537.36 (KHTML, like Gecko) "
                "Chrome/120.0.0.0 Safari/537.36"
            ),
        )
        # Mask webdriver flag to reduce bot fingerprint
        await context.add_init_script(
            "Object.defineProperty(navigator, 'webdriver', {get: () => undefined})"
        )

        page = await context.new_page()

        try:
            await navigate_to_results(page)
        except Exception as e:
            logger.error("Navigation failed: %s", e)
            await page.screenshot(path="debug_navigation_error.png")
            logger.info("Screenshot saved to debug_navigation_error.png")
            await browser.close()
            return

        logger.info("Discovering informativo editions (paginating)...")
        informativos = await discover_links(page, target=max_editions)

        if not informativos:
            logger.warning("No informativo links found.")
            await page.screenshot(path="debug_no_links.png")
            logger.info("Current URL: %s", page.url)
            logger.info("Screenshot saved to debug_no_links.png")
            await browser.close()
            return

        logger.info("Found %d editions", len(informativos))
        for item in informativos[:max_editions]:
            logger.info("[%s] %s", parse_edition(item['text']), item['text'])

        logger.info("Downloading up to %d editions...", max_editions)
        downloaded = 0
        skipped = 0

        for item in informativos[:max_editions]:
            fname = f"informativo-{item['edition']}.pdf"
            output_path = DATA_DIR / fname

            if output_path.exists():
                logger.info("skip %s (already exists)", fname)
                skipped += 1
                continue

            try:
                await save_as_pdf(page, item["href"], output_path)
                logger.info("downloaded %s", fname)
                downloaded += 1
                await page.wait_for_timeout(DELAY_BETWEEN_DOWNLOADS)
            except Exception as e:
                logger.error("failed %s: %s", fname, e)

        logger.info("Done. %d downloaded, %d skipped -> %s/", downloaded, skipped, DATA_DIR)
        await browser.close()


def main() -> None:
    parser = argparse.ArgumentParser(description="Download TJSC informativos as PDFs")
    parser.add_argument("--max", type=int, default=50, help="Max editions to download")
    parser.add_argument("--no-headless", action="store_true", help="Show browser window (for debugging)")
    args = parser.parse_args()

    log_dir = Path("logs")
    log_dir.mkdir(exist_ok=True)

    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
        handlers=[
            logging.StreamHandler(),
            TimedRotatingFileHandler(
                log_dir / "scraper.log",
                when="midnight",
                backupCount=30,
            ),
        ],
    )

    asyncio.run(scrape(max_editions=args.max, headless=not args.no_headless))


if __name__ == "__main__":
    main()
