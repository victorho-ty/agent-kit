"""Normalising Yahoo Finance headlines and filtering by ticker.

The payload fixtures here are trimmed copies of live responses. The fields kept
are the ones :mod:`stock_desk.feeds` reads; the several kilobytes of thumbnail
resolutions each real item also carries are the reason none of this is allowed
near model context.
"""

from __future__ import annotations

from stock_desk import feeds
from stock_desk.models import TickerConfig

NVDA = feeds.aliases("NVDA", "NVIDIA Corporation")


def yahoo_story(title, url="https://finance.yahoo.com/news/x.html", kind="STORY", provider="Reuters"):
    return {
        "id": "abc",
        "content": {
            "contentType": kind,
            "title": title,
            "summary": "Some summary text.",
            "pubDate": "2026-08-21T14:47:00Z",
            "provider": {"displayName": provider},
            "canonicalUrl": {"url": url},
        },
    }


class TestAliases:
    def test_symbol_and_name_and_short_name(self):
        assert feeds.aliases("NVDA", "NVIDIA Corporation") == ("nvda", "nvidia corporation", "nvidia")

    def test_legal_suffixes_are_stripped(self):
        assert "rigetti computing" in feeds.aliases("RGTI", "Rigetti Computing Inc")
        assert "d-wave quantum" in feeds.aliases("QBTS", "D-Wave Quantum Inc")

    def test_a_short_symbol_is_not_an_alias(self):
        assert "t" not in feeds.aliases("T")
        assert feeds.aliases("T") == ()

    def test_a_numeric_hk_symbol_is_found_by_name_not_by_number(self):
        assert feeds.aliases("0700.HK") == ()
        assert feeds.aliases("0700.HK", "Tencent Holdings") == ("tencent holdings", "tencent")
        assert feeds.mentions("Tencent lifts its dividend", "0700.HK",
                              feeds.aliases("0700.HK", "Tencent Holdings"))
        assert not feeds.mentions("Revenue rose to 0700 million", "0700.HK",
                                  feeds.aliases("0700.HK", "Tencent Holdings"))

    def test_no_name_still_gives_the_symbol(self):
        assert feeds.aliases("NVDA") == ("nvda",)


class TestMentions:
    def test_matches_the_company_name(self):
        assert feeds.mentions("Nvidia in talks with Rebellions", "NVDA", NVDA)

    def test_matches_the_bare_symbol(self):
        assert feeds.mentions("NVDA hits a new high", "NVDA", NVDA)

    def test_does_not_match_a_different_company(self):
        assert not feeds.mentions("IREN Clears Its Biggest AI Test With Microsoft", "NVDA", NVDA)

    def test_a_short_symbol_still_matches_its_explicit_forms(self):
        assert feeds.mentions("AT&T ($T) raises its dividend", "T", feeds.aliases("T"))
        assert feeds.mentions("AT&T (T) raises its dividend", "T", feeds.aliases("T"))

    def test_a_short_symbol_does_not_match_a_bare_letter(self):
        assert not feeds.mentions("The quick brown fox", "T", feeds.aliases("T"))

    def test_substrings_do_not_count(self):
        assert not feeds.mentions("Investors eye nvidian prospects", "NVDA", ("nvidia",))


class TestTimestamps:
    def test_parses_the_yahoo_shape(self):
        assert feeds._iso("2026-08-21T14:47:00Z").startswith("2026-08-21T14:47:00")

    def test_an_unparseable_stamp_is_none_not_now(self):
        assert feeds._iso("last Tuesday") is None
        assert feeds._iso(None) is None


class TestYahooNormalisation:
    def test_an_on_topic_story_is_kept(self):
        built = feeds._yahoo_item(yahoo_story("Nvidia in talks with Rebellions"), "NVDA", None, NVDA)
        assert built is not None
        assert built.feed == "yahoo"
        assert built.source == "Reuters"
        assert built.summary == "Some summary text."

    def test_video_items_are_dropped(self):
        assert feeds._yahoo_item(yahoo_story("Nvidia video", kind="VIDEO"), "NVDA", None, NVDA) is None

    def test_an_off_topic_story_is_dropped(self):
        assert feeds._yahoo_item(
            yahoo_story("Micron's AI boom rolls on with $10 billion Iowa data center"),
            "NVDA", None, NVDA,
        ) is None

    def test_an_item_with_no_url_is_dropped(self):
        raw = yahoo_story("Nvidia does something")
        raw["content"]["canonicalUrl"] = {}
        raw["content"]["clickThroughUrl"] = {}
        assert feeds._yahoo_item(raw, "NVDA", None, NVDA) is None

    def test_a_peer_story_is_filed_under_the_watched_ticker(self):
        built = feeds._yahoo_item(
            yahoo_story("AMD launches a rival part"), "NVDA", "AMD", feeds.aliases("AMD")
        )
        assert built is not None
        assert built.ticker == "NVDA"
        assert built.peer_of == "AMD"


class TestYahooRequestPlan:
    def test_the_entry_and_each_competitor_get_a_feed(self):
        entry = TickerConfig(
            ticker="NVDA", company_name="NVIDIA Corporation", competitors=["AMD", "AVGO"]
        )
        plan = feeds.yahoo_requests(entry)
        assert [symbol for symbol, _, _, _ in plan] == ["NVDA", "AMD", "AVGO"]
        assert [peer for _, _, peer, _ in plan] == [None, "AMD", "AVGO"]
        assert all(filed == "NVDA" for _, filed, _, _ in plan)

    def test_a_peer_too_short_to_alias_is_skipped(self):
        entry = TickerConfig(ticker="NVDA", company_name="NVIDIA Corporation", competitors=["T"])
        assert [symbol for symbol, _, _, _ in feeds.yahoo_requests(entry)] == ["NVDA"]
