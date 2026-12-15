"""Yahoo Finance headlines and the ticker alias gate."""

from __future__ import annotations

import re
from datetime import datetime

from .errors import FetchError
from .models import NewsItem, TickerConfig
from .providers import mcp_client

YAHOO = "yahoo-finance"

# Words that identify a legal wrapper rather than a company. Stripped so that
# "NVIDIA Corporation" also matches a headline that just says "Nvidia".
_LEGAL_SUFFIX = re.compile(
    r"\b(corporation|corp|incorporated|inc|limited|ltd|plc|holdings?|group|"
    r"company|co|n\.?v\.?|s\.?a\.?|ag|se|systems?|technologies|technology|"
    r"international|worldwide)\b\.?",
    re.IGNORECASE,
)
_PUNCT = re.compile(r"[^\w\s-]")


def aliases(ticker: str, company_name: str | None = None) -> tuple[str, ...]:
    """Lower-cased strings whose presence in a headline means "this is us".

    A bare symbol is only trusted at three characters or more. ``T``, ``ALL``
    and ``KEY`` are real tickers and two-letter symbols match inside ordinary
    words; below the threshold only the ``$SYM`` and ``(SYM)`` forms count, and
    those are handled by :func:`mentions` rather than here.
    """
    found: list[str] = []

    bare = ticker.split(".")[0].strip().lower()
    # A purely numeric root is never a usable alias. HK symbols are digits, and
    # "0700" matches a year, a price or a time as readily as it matches Tencent
    # -- which is also why no journalist ever writes it. Such a listing is found
    # by its name, or by the explicit $SYM and (SYM) forms in :func:`mentions`.
    if len(bare) >= 3 and any(c.isalpha() for c in bare):
        found.append(bare)

    name = (company_name or "").strip()
    if name:
        cleaned = _PUNCT.sub(" ", name).strip().lower()
        if len(cleaned) >= 3:
            found.append(cleaned)
        short = _PUNCT.sub(" ", _LEGAL_SUFFIX.sub("", name)).strip().lower()
        short = re.sub(r"\s+", " ", short)
        if len(short) >= 3 and short not in found:
            found.append(short)

    seen: dict[str, None] = {}
    for entry in found:
        seen.setdefault(entry, None)
    return tuple(seen)


def mentions(title: str, ticker: str, names: tuple[str, ...]) -> bool:
    """Does this headline name the company, by name or by symbol?"""
    text = (title or "").lower()
    if not text:
        return False
    bare = ticker.split(".")[0].strip().lower()
    # The explicit symbol forms are safe at any length -- "$T" and "(T)" are
    # unambiguous where a bare "t" is not.
    if bare and (f"${bare}" in text or f"({bare})" in text):
        return True
    return any(re.search(rf"\b{re.escape(name)}\b", text) for name in names if name)


def _iso(value) -> str | None:
    """Parse a publication timestamp, leaving invalid dates unknown."""
    if not value:
        return None
    text = str(value).strip()
    try:
        return datetime.fromisoformat(text.replace("Z", "+00:00")).isoformat()
    except ValueError:
        return None


def _yahoo_item(raw: dict, ticker: str, peer_of: str | None, names) -> NewsItem | None:
    content = raw.get("content") or raw
    # VIDEO items carry a title and a player, and nothing readable. They are a
    # meaningful share of the feed -- two of ten on a typical NVDA response.
    if content.get("contentType") not in (None, "STORY"):
        return None
    title = (content.get("title") or "").strip()
    url = ((content.get("canonicalUrl") or {}).get("url")) or (
        (content.get("clickThroughUrl") or {}).get("url")
    )
    if not title or not url:
        return None
    if not mentions(title, ticker, names):
        return None
    return NewsItem(
        ticker=ticker,
        title=title,
        url=url,
        source=((content.get("provider") or {}).get("displayName") or "").strip()
        or "Yahoo Finance",
        published_at=_iso(content.get("pubDate")),
        peer_of=peer_of,
        feed="yahoo",
        summary=(content.get("summary") or "").strip() or None,
    )


def yahoo_news(requests: list[tuple[str, str, str | None, tuple[str, ...]]]) -> tuple[
    list[NewsItem], list[dict]
]:
    """Fetch one Yahoo feed per request tuple ``(symbol, file_under, peer_of, aliases)``.

    All requests share one server session -- spawning ``uvx`` costs far more
    than the calls do. A symbol that fails is recorded and the rest continue:
    one delisted competitor must not stop the watchlist being polled.
    """
    if not requests:
        return [], []
    items: list[NewsItem] = []
    failures: list[dict] = []
    calls = [("get_news", {"symbol": symbol}) for symbol, _, _, _ in requests]
    try:
        payloads = mcp_client.call_batch(YAHOO, calls)
    except FetchError as exc:
        return [], [{"server": YAHOO, "error": exc.message}]

    for (symbol, file_under, peer_of, names), payload in zip(requests, payloads):
        if not isinstance(payload, list):
            failures.append({"symbol": symbol, "error": "unexpected payload shape"})
            continue
        for raw in payload:
            built = _yahoo_item(raw, file_under, peer_of, names)
            if built is not None:
                items.append(built)
    return items, failures


def yahoo_requests(entry: TickerConfig) -> list[tuple[str, str, str | None, tuple[str, ...]]]:
    """Every Yahoo feed worth pulling for one watchlist entry.

    The entry's own symbol, then each declared competitor. Peer stories are
    filed under the *watched* ticker with ``peer_of`` naming the competitor,
    which is what puts "AMD launches a rival part" in NVDA's section.

    Competitor aliases are built from the peer symbol alone -- the config
    carries no company name for peers -- so a peer whose symbol is under three
    characters contributes nothing and is skipped rather than matching noise.
    """
    plan: list[tuple[str, str, str | None, tuple[str, ...]]] = [
        (entry.ticker, entry.ticker, None, aliases(entry.ticker, entry.company_name))
    ]
    for peer in entry.competitors:
        names = aliases(peer)
        if names:
            plan.append((peer, entry.ticker, peer, names))
    return plan
