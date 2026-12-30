"""The Word editor in the app: Collabora Online, a program of its own on our server.

The browser shows it in a frame. It reads and saves the document through our API (the WOPI
protocol), with a key that is only for that document.
"""

import logging
import re
import time
import urllib.request
from urllib.parse import quote, urlsplit
from xml.etree import ElementTree

from app.core.config import get_settings
from app.core.problems import Unavailable

log = logging.getLogger(__name__)
_KEEP = 600.0  # seconds the editor's address is remembered: it changes with its version
_known: tuple[float, str] = (0.0, "")


def is_configured() -> bool:
    return bool(get_settings().office_url)


def _page() -> str:
    """The address of the editor's page for Word files, as the editor itself gives it."""
    global _known
    if _known[1] and time.monotonic() - _known[0] < _KEEP:
        return _known[1]
    if not is_configured():
        raise Unavailable("The Word editor is not installed on this server")
    url = f"{get_settings().office_url.rstrip('/')}/hosting/discovery"
    try:
        with urllib.request.urlopen(url, timeout=5) as answer:
            found = ElementTree.fromstring(answer.read())
    except (OSError, ElementTree.ParseError) as exc:
        log.error("the Word editor gives no answer: %s", exc)
        raise Unavailable("The Word editor can't be reached. Try again in a minute.") from exc
    actions = [a for a in found.iter("action") if a.get("ext") == "docx" and a.get("urlsrc")]
    best = next((a for a in actions if a.get("name") == "edit"), actions[0] if actions else None)
    if best is None:
        raise Unavailable("The Word editor does not open Word files")
    _known = (time.monotonic(), urlsplit(re.sub(r"<[^>]*>", "", str(best.get("urlsrc")))).path)
    return _known[1]


def editor_url(file_path: str, language: str) -> str:
    """The page to show for one of our files, without its key: that is posted to the page."""
    settings = get_settings()
    page = _page()
    public = (settings.office_public_url or settings.office_url).rstrip("/")
    source = f"{settings.office_callback_url.rstrip('/')}{file_path}"
    return f"{public}{page}?WOPISrc={quote(source, safe='')}&lang={language}&closebutton=0"
