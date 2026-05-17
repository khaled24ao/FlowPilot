import base64
import logging
import asyncio
from typing import List, Dict, Any, Optional
from playwright.async_api import async_playwright, Browser, BrowserContext, Page
from app.config import settings
from app.schema import BrowserState, InteractiveElement

logger = logging.getLogger("BrowserManager")

class BrowserManager:
    def __init__(self):
        self.playwright = None
        self.browser: Optional[Browser] = None
        self.context: Optional[BrowserContext] = None
        self.page: Optional[Page] = None

    async def start(self):
        """Start Playwright and open browser instance."""
        if not self.playwright:
            logger.info("Starting Playwright...")
            self.playwright = await async_playwright().start()
            
            logger.info(f"Launching browser (headless={settings.HEADLESS})...")
            self.browser = await self.playwright.chromium.launch(
                headless=settings.HEADLESS,
                args=[
                    "--disable-web-security",
                    "--disable-features=IsolateOrigins,site-per-process",
                    "--disable-blink-features=AutomationControlled",
                ]
            )
            
            # Setup viewport and anti-detection headers
            self.context = await self.browser.new_context(
                viewport={"width": 1280, "height": 800},
                user_agent="Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36",
                ignore_https_errors=True
            )
            
            # Avoid simple automation detection
            await self.context.add_init_script(
                "Object.defineProperty(navigator, 'webdriver', {get: () => undefined})"
            )
            
            self.page = await self.context.new_page()
            self.page.set_default_timeout(settings.BROWSER_TIMEOUT_MS)
            logger.info("Browser initialized successfully.")

    async def stop(self):
        """Close browser context and stop Playwright."""
        if self.page:
            await self.page.close()
        if self.context:
            await self.context.close()
        if self.browser:
            await self.browser.close()
        if self.playwright:
            await self.playwright.stop()
            
        self.page = None
        self.context = None
        self.browser = None
        self.playwright = None
        logger.info("Browser closed completely.")

    async def get_state(self) -> BrowserState:
        """Capture the current state of the page (screenshot, metadata, elements)."""
        if not self.page:
            raise RuntimeError("Browser not started. Call start() first.")

        try:
            url = self.page.url
            title = await self.page.title()
            
            # 1. Capture screenshot (JPEG, base64)
            screenshot_bytes = await self.page.screenshot(
                type="jpeg",
                quality=65,
                scale="css"  # Optimizes screenshot size/resolution
            )
            screenshot_base64 = base64.b64encode(screenshot_bytes).decode("utf-8")
            
            # 2. Extract interactive elements with JavaScript
            interactive_elements = await self.extract_interactive_elements()
            
            return BrowserState(
                url=url,
                title=title,
                screenshot=screenshot_base64,
                interactive_elements=interactive_elements,
                error=None
            )
        except Exception as e:
            logger.exception("Failed to get browser state")
            return BrowserState(
                url=self.page.url if self.page else "",
                title="",
                screenshot=None,
                interactive_elements=[],
                error=str(e)
            )

    async def extract_interactive_elements(self) -> List[InteractiveElement]:
        """Runs in-page JS to find and score clickable / input elements."""
        js_extractor = """
        () => {
            const elements = Array.from(document.querySelectorAll(
                'button, a, input, textarea, select, [role="button"], [role="link"], [onclick]'
            ));
            
            const results = [];
            
            function getCssSelector(el) {
                if (el.id) {
                    return `#${CSS.escape(el.id)}`;
                }
                
                // Check name attributes for inputs
                if (el.getAttribute('name')) {
                    return `${el.tagName.toLowerCase()}[name="${CSS.escape(el.getAttribute('name'))}"]`;
                }

                // Placeholder attribute
                if (el.getAttribute('placeholder')) {
                    return `${el.tagName.toLowerCase()}[placeholder="${CSS.escape(el.getAttribute('placeholder'))}"]`;
                }

                // If specific classes are present, use the most specific ones
                if (el.className && typeof el.className === 'string') {
                    const classes = el.className.trim().split(/\\s+/).filter(c => c && !c.includes(':') && !c.startsWith('js-'));
                    if (classes.length > 0) {
                        // Limit to first two classes to avoid ultra-long selectors
                        const classSelector = '.' + classes.slice(0, 2).map(c => CSS.escape(c)).join('.');
                        try {
                            const selector = `${el.tagName.toLowerCase()}${classSelector}`;
                            // Verify selector uniqueness in viewport
                            if (document.querySelectorAll(selector).length === 1) {
                                return selector;
                            }
                        } catch (e) {}
                    }
                }
                
                // Fallback to absolute tag index / child selectors
                let path = [];
                while (el && el.nodeType === Node.ELEMENT_NODE) {
                    let selector = el.nodeName.toLowerCase();
                    let sib = el, nth = 1;
                    while (sib = sib.previousElementSibling) {
                        if (sib.nodeName.toLowerCase() === selector) nth++;
                    }
                    if (nth > 1) {
                        selector += `:nth-of-type(${nth})`;
                    }
                    path.unshift(selector);
                    el = el.parentNode;
                }
                return path.join(' > ');
            }

            elements.forEach(el => {
                // Ignore elements that are clearly not visible
                const rect = el.getBoundingClientRect();
                if (rect.width === 0 || rect.height === 0) return;
                
                const style = window.getComputedStyle(el);
                if (style.display === 'none' || style.visibility === 'hidden' || parseFloat(style.opacity) === 0) return;

                // Extract relevant attributes
                const attributes = {};
                for (let attr of el.attributes) {
                    if (['id', 'class', 'name', 'placeholder', 'type', 'href', 'value', 'role'].includes(attr.name)) {
                        attributes[attr.name] = attr.value;
                    }
                }

                let text = el.innerText || el.value || el.placeholder || el.getAttribute('aria-label') || '';
                text = text.trim().substring(0, 80); // cap size

                results.push({
                    tag_name: el.tagName.toLowerCase(),
                    text: text,
                    selector: getCssSelector(el),
                    attributes: attributes
                });
            });
            
            return results.slice(0, 75); // Cap to avoid overloading prompt context
        }
        """
        try:
            elements_data = await self.page.evaluate(js_extractor)
            return [InteractiveElement(**el) for el in elements_data]
        except Exception as e:
            logger.error(f"Error extracting interactive elements: {e}")
            return []

    # ACTION API IMPLEMENTATION
    async def navigate(self, url: str):
        logger.info(f"Navigating to {url}")
        if not url.startswith("http://") and not url.startswith("https://"):
            url = "https://" + url
        await self.page.goto(url, wait_until="load", timeout=settings.BROWSER_TIMEOUT_MS)

    async def click(self, selector: str):
        logger.info(f"Clicking selector: {selector}")
        # Custom element lookup strategy: wait, highlight, then click
        await self.page.wait_for_selector(selector, state="visible", timeout=10000)
        
        # Highlight before click to show visually in screenshots! (Great feedback mechanism)
        try:
            await self.page.evaluate(
                f"""(sel) => {{
                    const el = document.querySelector(sel);
                    if (el) {{
                        const prevOutline = el.style.outline;
                        el.style.outline = '3px solid #00f0ff';
                        setTimeout(() => {{ el.style.outline = prevOutline; }}, 600);
                    }}
                }}""", selector
            )
            await asyncio.sleep(0.2)
        except Exception:
            pass

        await self.page.click(selector, delay=50, timeout=10000)

    async def type_text(self, selector: str, text: str):
        logger.info(f"Typing '{text}' into: {selector}")
        await self.page.wait_for_selector(selector, state="visible", timeout=10000)
        
        # Highlight input
        try:
            await self.page.evaluate(
                f"""(sel) => {{
                    const el = document.querySelector(sel);
                    if (el) {{
                        el.style.outline = '3px solid #10b981';
                        setTimeout(() => {{ el.style.outline = ''; }}, 600);
                    }}
                }}""", selector
            )
        except Exception:
            pass

        # Clear input field first
        await self.page.click(selector)
        await self.page.keyboard.press("Control+A")
        await self.page.keyboard.press("Backspace")
        
        await self.page.type(selector, text, delay=30, timeout=10000)

    async def press_key(self, key: str):
        logger.info(f"Pressing key: {key}")
        await self.page.keyboard.press(key)

    async def scroll(self, direction: str):
        logger.info(f"Scrolling direction: {direction}")
        if direction.lower() == "down":
            await self.page.evaluate("window.scrollBy({ top: 400, behavior: 'smooth' })")
        elif direction.lower() == "up":
            await self.page.evaluate("window.scrollBy({ top: -400, behavior: 'smooth' })")
        await asyncio.sleep(0.5)

    async def wait(self, seconds: float):
        logger.info(f"Waiting for {seconds} seconds")
        await asyncio.sleep(seconds)
