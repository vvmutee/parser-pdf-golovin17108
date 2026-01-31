import asyncio
import re
import json
import sys
from pathlib import Path
from urllib.parse import urljoin
from playwright.async_api import async_playwright


def log(msg):
    print(msg, flush=True)


BASE_URL = "https://help.fsight.ru"
OUTPUT_DIR = Path("pdf_output")

START_URLS = [
    ("Форсайт. Аналитическая платформа", "https://help.fsight.ru/ru/analyticsplatform.htm"),
    ("Форсайт. Управление инвестициями", "https://help.fsight.ru/ru/investmentmanagement.htm"),
    ("Форсайт. Мобильная платформа", "https://help.fsight.ru/ru/mobileplatform.htm"),
]

HEADLESS = True
DELAY_BETWEEN_PAGES = 0.8


def sanitize_filename(name):
    name = name.replace('\n', ' ').replace('\r', '')
    name = re.sub(r'[<>:"/\\|?*]', '_', name)
    name = re.sub(r'\s+', ' ', name)
    return name[:150].strip(' ._')


async def expand_blocks(page):
    count = 0
    for _ in range(3):
        try:
            elements = await page.query_selector_all('a, span')
            for el in elements:
                try:
                    text = await el.inner_text()
                    if text and text.strip().startswith(('>', '►', '▸', '▶')):
                        if await el.is_visible():
                            await el.click()
                            count += 1
                            await asyncio.sleep(0.2)
                except:
                    pass
        except:
            pass
    return count


async def collect_links(page, current_url):
    links = []
    visited = set()
    
    try:
        anchors = await page.query_selector_all('a[href]')
        for a in anchors:
            try:
                href = await a.get_attribute('href')
                text = await a.inner_text()
                
                if not href or not text:
                    continue
                
                text = text.strip()
                if len(text) < 3:
                    continue
                
                if href.startswith('javascript:') or href.startswith('#'):
                    continue
                
                full_url = urljoin(current_url, href).split('#')[0]
                
                if 'help.fsight.ru' not in full_url:
                    continue
                if not full_url.endswith(('.htm', '.html')):
                    continue
                if 'whskin_' in full_url or 'wht' in full_url:
                    continue
                
                if full_url not in visited:
                    visited.add(full_url)
                    links.append({'text': text, 'url': full_url})
            except:
                pass
    except:
        pass
    
    return links


async def main():
    log("=" * 60)
    log("FORSIGHT DOCUMENTATION PARSER")
    log("=" * 60)
    
    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    log(f"Output: {OUTPUT_DIR.absolute()}")
    
    all_pages = []
    visited = set()
    
    async with async_playwright() as p:
        browser = await p.chromium.launch(headless=HEADLESS)
        log("Browser started")
        
        log("\n[STEP 1] Collecting links...")
        
        for title, url in START_URLS:
            log(f"  Processing: {title}")
            visited.add(url)
            all_pages.append({'text': title, 'url': url})
            
            try:
                context = await browser.new_context()
                page = await context.new_page()
                await page.goto(url, timeout=30000)
                await page.wait_for_load_state('domcontentloaded')
                await asyncio.sleep(1)
                
                links = await collect_links(page, url)
                log(f"    Found links: {len(links)}")
                
                for link in links:
                    if link['url'] not in visited:
                        visited.add(link['url'])
                        all_pages.append(link)
                
                await context.close()
            except Exception as e:
                log(f"    Error: {e}")
        
        log(f"\nTotal pages: {len(all_pages)}")
        
        with open(OUTPUT_DIR / '_pages.json', 'w', encoding='utf-8') as f:
            json.dump(all_pages, f, ensure_ascii=False, indent=2)
        log("Pages list saved to _pages.json")
        
        log(f"\n[STEP 2] Saving PDF files...")
        
        success = 0
        errors = 0
        
        for i, item in enumerate(all_pages, 1):
            try:
                short = item['text'][:40]
                log(f"[{i}/{len(all_pages)}] {short}")
                
                context = await browser.new_context()
                page = await context.new_page()
                await page.goto(item['url'], timeout=30000)
                await page.wait_for_load_state('domcontentloaded')
                await asyncio.sleep(0.5)
                
                exp = await expand_blocks(page)
                if exp > 0:
                    log(f"    Expanded blocks: {exp}")
                
                name = sanitize_filename(item['text'])
                filename = f"{i}. {name}.pdf"
                await page.pdf(
                    path=str(OUTPUT_DIR / filename),
                    format='A4',
                    print_background=True,
                    margin={'top': '15mm', 'bottom': '15mm', 'left': '15mm', 'right': '15mm'}
                )
                log(f"    OK: {filename}")
                success += 1
                
                await context.close()
                await asyncio.sleep(DELAY_BETWEEN_PAGES)
                
            except Exception as e:
                log(f"    ERROR: {str(e)[:50]}")
                errors += 1
        
        await browser.close()
    
    log("\n" + "=" * 60)
    log("RESULTS")
    log("=" * 60)
    log(f"Total: {len(all_pages)}")
    log(f"Success: {success}")
    log(f"Errors: {errors}")
    log(f"PDF files: {OUTPUT_DIR.absolute()}")


if __name__ == "__main__":
    asyncio.run(main())
