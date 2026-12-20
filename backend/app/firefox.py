"""Async client for the Firefox MCP server.

Speaks JSON-RPC (MCP) over stdio to `@mozilla/firefox-mcp`. Exposes
high-level `search()` and `read()` helpers on top of the raw browser tools
so the research agents get clean, token-efficient results instead of raw
DOM mechanics.

A single Firefox instance is shared, so all browser operations are
serialised through one lock.
"""
from __future__ import annotations

import asyncio
import json
import logging
import re
import time
from dataclasses import dataclass
from typing import Any
from urllib.parse import parse_qs, quote, unquote, urlparse

from .config import settings

logger = logging.getLogger("firefox")

SEARCH_ENDPOINT = "https://html.duckduckgo.com/html/?q={query}"

# A line that is just a URL / bare domain (the layout DuckDuckGo HTML emits).
_URL_LINE = re.compile(
    r"^\s*((?:https?://)?[A-Za-z0-9][A-Za-z0-9.\-]*\.[A-Za-z]{2,}(?:/[^\s]*)?)\s*$"
)
_MAX_TITLE = 300


@dataclass
class SearchResult:
    title: str
    url: str
    snippet: str

    def as_dict(self) -> dict[str, str]:
        return {"title": self.title, "url": self.url, "snippet": self.snippet}


@dataclass
class Page:
    url: str
    title: str
    text: str


class MCPError(RuntimeError):
    pass


class FirefoxMCP:
    """Owns one firefox-mcp process and serialises browser access."""

    def __init__(self) -> None:
        self._proc: asyncio.subprocess.Process | None = None
        self._reader_task: asyncio.Task | None = None
        self._stderr_task: asyncio.Task | None = None
        self._pending: dict[int, asyncio.Future] = {}
        self._next_id = 0
        self._write_lock = asyncio.Lock()
        self._browser_lock = asyncio.Lock()
        self._ready = False
        self._start_lock = asyncio.Lock()
        self._tab_open = False

    # ------------------------------------------------------------------ #
    # lifecycle
    # ------------------------------------------------------------------ #
    async def start(self) -> None:
        async with self._start_lock:
            if self._ready:
                return
            argv = settings.firefox_args()
            exec_args = (["cmd.exe", "/c", *argv] if _is_windows() else argv)
            logger.info("starting firefox-mcp: %s", " ".join(exec_args[:5]) + " ...")
            self._proc = await asyncio.create_subprocess_exec(
                *exec_args,
                stdin=asyncio.subprocess.PIPE,
                stdout=asyncio.subprocess.PIPE,
                stderr=asyncio.subprocess.PIPE,
            )
            self._reader_task = asyncio.create_task(self._read_loop())
            self._stderr_task = asyncio.create_task(self._drain_stderr())
            await self._initialize()
            self._ready = True
            logger.info("firefox-mcp ready")

    async def _initialize(self) -> None:
        res = await self._request(
            "initialize",
            {
                "protocolVersion": "2024-11-05",
                "capabilities": {},
                "clientInfo": {"name": "deep-research", "version": "0.1"},
            },
            timeout=120,
        )
        info = res.get("serverInfo", {})
        logger.info("connected to %s %s", info.get("name"), info.get("version"))
        await self._notify("notifications/initialized", {})

    async def close(self) -> None:
        if self._proc and self._proc.returncode is None:
            try:
                self._proc.terminate()
            except Exception:
                pass
            try:
                await asyncio.wait_for(self._proc.wait(), timeout=10)
            except Exception:
                try:
                    self._proc.kill()
                except Exception:
                    pass
        for task in (self._reader_task, self._stderr_task):
            if task and not task.done():
                task.cancel()
        self._ready = False

    # ------------------------------------------------------------------ #
    # raw MCP plumbing
    # ------------------------------------------------------------------ #
    async def _read_loop(self) -> None:
        assert self._proc and self._proc.stdout
        while True:
            try:
                line = await self._proc.stdout.readline()
            except Exception:
                break
            if not line:
                break
            text = line.decode("utf-8", "replace").strip()
            if not text:
                continue
            try:
                msg = json.loads(text)
            except json.JSONDecodeError:
                logger.debug("non-json from server: %s", text[:200])
                continue
            msg_id = msg.get("id")
            if msg_id is not None and msg_id in self._pending:
                fut = self._pending.pop(msg_id)
                if not fut.done():
                    fut.set_result(msg)
            else:
                logger.debug("server notification: %s", text[:200])
        # process ended: fail any waiters
        for fut in list(self._pending.values()):
            if not fut.done():
                fut.set_exception(MCPError("firefox-mcp process ended"))
        self._pending.clear()

    async def _drain_stderr(self) -> None:
        assert self._proc and self._proc.stderr
        while True:
            try:
                line = await self._proc.stderr.readline()
            except Exception:
                break
            if not line:
                break
            logger.debug("[firefox-mcp] %s", line.decode("utf-8", "replace").rstrip())

    async def _send(self, payload: dict[str, Any]) -> None:
        assert self._proc and self._proc.stdin
        async with self._write_lock:
            self._proc.stdin.write((json.dumps(payload) + "\n").encode("utf-8"))
            await self._proc.stdin.drain()

    async def _notify(self, method: str, params: dict[str, Any]) -> None:
        await self._send({"jsonrpc": "2.0", "method": method, "params": params})

    async def _request(self, method: str, params: dict[str, Any], timeout: float) -> dict[str, Any]:
        self._next_id += 1
        req_id = self._next_id
        fut: asyncio.Future = asyncio.get_event_loop().create_future()
        self._pending[req_id] = fut
        await self._send({"jsonrpc": "2.0", "id": req_id, "method": method, "params": params})
        try:
            msg = await asyncio.wait_for(fut, timeout=timeout)
        except asyncio.TimeoutError:
            self._pending.pop(req_id, None)
            raise MCPError(f"timeout waiting for {method}") from None
        if "error" in msg:
            raise MCPError(f"{method}: {msg['error']}")
        return msg.get("result", {})

    async def call_tool(self, name: str, arguments: dict[str, Any], timeout: float | None = None) -> str:
        """Call an MCP tool and return the concatenated text content."""
        timeout = timeout or settings.tool_timeout_seconds
        result = await self._request(
            "tools/call", {"name": name, "arguments": arguments}, timeout=timeout
        )
        texts = [
            c.get("text", "")
            for c in result.get("content", [])
            if c.get("type") == "text"
        ]
        if result.get("isError"):
            raise MCPError("\n".join(texts) or f"{name} failed")
        return "\n".join(texts)

    async def list_tools(self) -> list[str]:
        result = await self._request("tools/list", {}, timeout=60)
        return [t["name"] for t in result.get("tools", [])]

    # ------------------------------------------------------------------ #
    # high-level research helpers
    # ------------------------------------------------------------------ #
    async def _goto(self, url: str) -> None:
        """Navigate the single research tab, opening it the first time.

        Reusing one tab avoids accumulating dozens of tabs over a run. Must be
        called while holding ``_browser_lock``.
        """
        if self._tab_open:
            try:
                await self.call_tool("navigate_page", {"url": url, "wait": "complete"}, timeout=90)
                return
            except MCPError:
                # tab vanished (crashed/closed): fall through and reopen
                self._tab_open = False
        await self.call_tool("new_page", {"url": url, "wait": "complete"}, timeout=90)
        self._tab_open = True

    async def search(self, query: str, max_results: int | None = None) -> list[SearchResult]:
        """Run a web search and return parsed results."""
        max_results = max_results or settings.search_max_results
        url = SEARCH_ENDPOINT.format(query=quote(query))
        async with self._browser_lock:
            await self._goto(url)
            await asyncio.sleep(1.2)
            text = await self.call_tool("get_page_text", {"maxLength": 16000}, timeout=90)
        return parse_duckduckgo(text)[:max_results]

    async def read(self, url: str, max_chars: int | None = None) -> Page:
        """Open a URL and return its title and extracted text."""
        max_chars = max_chars or settings.read_max_chars
        if not url.startswith(("http://", "https://")):
            url = "https://" + url
        title = ""
        async with self._browser_lock:
            await self._goto(url)
            await asyncio.sleep(0.8)
            try:
                listing = await self.call_tool("list_pages", {}, timeout=30)
                title = _title_from_listing(listing, url)
            except Exception:  # noqa: BLE001
                title = ""
            text = await self.call_tool("get_page_text", {"maxLength": max_chars}, timeout=90)
        text = text.strip()
        if not title:
            title = _first_meaningful_line(text) or url
        return Page(url=url, title=title, text=text)


# ---------------------------------------------------------------------- #
# parsing helpers
# ---------------------------------------------------------------------- #
_TAB_LINE = re.compile(r"^\s*(>?)\s*\[(\d+)\]\s*(.*?)\s*\((\S+?)\)\s*$")

# Leading chrome that never makes a good page title.
_BOILERPLATE_LINES = {
    "skip to main content",
    "skip to content",
    "skip navigation",
    "jump to content",
    "menu",
    "main menu",
    "navigation",
    "toggle navigation",
    "sign in",
    "log in",
    "search",
    "share",
    "home",
    "close",
    "manage pages",
    "your privacy, your choice",
}


def _title_from_listing(listing: str, url: str) -> str:
    """Parse a ``list_pages`` listing and return the tab title for ``url``.

    Falls back to the selected tab's title when no URL matches.
    """
    target = url.split("#", 1)[0].rstrip("/")
    selected = ""
    for line in listing.splitlines():
        m = _TAB_LINE.match(line)
        if not m:
            continue
        marker, _idx, title, tab_url = m.groups()
        title = title.strip()
        if not title:
            continue
        if tab_url.split("#", 1)[0].rstrip("/") == target:
            return title[:200]
        if marker == ">" and not selected:
            selected = title
    return selected[:200]


def _first_meaningful_line(text: str) -> str:
    """First substantial, non-boilerplate line — a last-resort title."""
    for line in text.splitlines()[:40]:
        line = " ".join(line.split())
        low = line.lower()
        if low in _BOILERPLATE_LINES:
            continue
        if len(line) < 12 or "http" in low or low.endswith(">"):
            continue
        if len(line.split()) < 2:
            continue
        return line[:200]
    return ""


def _normalise_url(raw: str) -> str:
    raw = raw.strip()
    # DuckDuckGo sometimes wraps links as //duckduckgo.com/l/?uddg=<encoded>
    if "duckduckgo.com/l/" in raw:
        qs = parse_qs(urlparse(raw if "://" in raw else "https:" + raw).query)
        if "uddg" in qs:
            raw = unquote(qs["uddg"][0])
    if not raw.startswith(("http://", "https://")):
        raw = "https://" + raw.lstrip("/")
    return raw


def parse_duckduckgo(text: str) -> list[SearchResult]:
    """Parse result triples out of DuckDuckGo HTML page text."""
    lines = [ln.replace("\u200b", "").rstrip() for ln in text.splitlines()]
    results: list[SearchResult] = []
    seen: set[str] = set()
    for i, line in enumerate(lines):
        m = _URL_LINE.match(line)
        if not m:
            continue
        url = _normalise_url(m.group(1))
        host = urlparse(url).netloc.lower()
        if "duckduckgo.com" in host:
            continue
        if url in seen:
            continue
        # title: nearest non-empty line above
        title = ""
        for j in range(i - 1, -1, -1):
            t = lines[j].strip()
            if t and not _URL_LINE.match(lines[j]):
                title = t[:_MAX_TITLE]
                break
        # snippet: following lines until the next URL line
        snippet_parts: list[str] = []
        for k in range(i + 1, len(lines)):
            if _URL_LINE.match(lines[k]):
                break
            t = lines[k].strip()
            if t:
                snippet_parts.append(t)
            if len(snippet_parts) >= 3:
                break
        seen.add(url)
        results.append(
            SearchResult(title=title, url=url, snippet=" ".join(snippet_parts)[:600])
        )
    return results


def _is_windows() -> bool:
    import os

    return os.name == "nt"


# Process-wide singleton (created lazily).
_browser: FirefoxMCP | None = None
_browser_lock = asyncio.Lock()


async def get_browser() -> FirefoxMCP:
    global _browser
    async with _browser_lock:
        if _browser is None:
            _browser = FirefoxMCP()
        await _browser.start()
        return _browser


async def shutdown_browser() -> None:
    global _browser
    if _browser is not None:
        await _browser.close()
        _browser = None
