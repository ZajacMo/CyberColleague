"""Screen capture tools."""

from pathlib import Path


def capture_screen(url: str | None = None) -> str:
    """Capture screen or webpage.

    If url is provided, captures the webpage.
    Otherwise captures the local screen.
    """
    try:
        from playwright.sync_api import sync_playwright

        with sync_playwright() as p:
            if url:
                browser = p.chromium.launch()
                page = browser.new_page()
                page.goto(url)
                page.wait_for_load_state("networkidle")
            else:
                # For local screen, we'd need a different approach
                # This is a placeholder
                return "Local screen capture requires additional setup"

            screenshot_path = Path("/tmp/cybercolleague_screenshot.png")
            page.screenshot(path=str(screenshot_path), full_page=True)
            browser.close()

            return f"Screenshot saved: {screenshot_path}"
    except ImportError:
        return "Error: playwright not installed. Run: pip install playwright"
    except Exception as e:
        return f"Error capturing screen: {e}"
