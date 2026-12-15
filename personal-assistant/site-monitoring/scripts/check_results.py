from html.parser import HTMLParser
import re
from unicodedata import normalize
from urllib.parse import urljoin, urlsplit
from urllib.request import Request, urlopen

PAGE_URL = "https://www.hkropeskipping.org/all-age"
EVENT = "2026年11月22日(星期日) 個人項目"
DATED_EVENT = re.compile(r"^\d{4}年\d{1,2}月\d{1,2}日")
BLOCK_TAGS = {
    "article", "br", "div", "h1", "h2", "h3", "h4", "h5", "h6",
    "hr", "li", "ol", "p", "section", "ul",
}
IGNORED_TAGS = {"script", "style"}


def compact(text):
    text = normalize("NFKC", text).translate(
        str.maketrans("", "", "\u200b\u200c\u200d\ufeff")
    )
    return "".join(text.split())


class PageBlocks(HTMLParser):
    def __init__(self):
        super().__init__()
        self.blocks = []
        self.parts = []
        self.links = []
        self.anchor = None
        self.ignored_tag = None

    def handle_starttag(self, tag, attrs):
        if self.ignored_tag:
            return
        if tag in IGNORED_TAGS:
            self.ignored_tag = tag
        elif tag in BLOCK_TAGS and self.anchor is None:
            self.flush()
        elif tag == "a":
            self.anchor = (dict(attrs).get("href"), [])

    def handle_endtag(self, tag):
        if self.ignored_tag:
            if tag == self.ignored_tag:
                self.ignored_tag = None
        elif tag == "a" and self.anchor is not None:
            href, label = self.anchor
            if href:
                self.links.append((compact("".join(label)), href))
            self.anchor = None
        elif tag in BLOCK_TAGS and self.anchor is None:
            self.flush()

    def handle_data(self, data):
        if self.ignored_tag:
            return
        self.parts.append(data)
        if self.anchor is not None:
            self.anchor[1].append(data)

    def flush(self):
        text = compact("".join(self.parts))
        if text or self.links:
            self.blocks.append((text, self.links))
        self.parts = []
        self.links = []


def find_results(html, page_url=PAGE_URL):
    parser = PageBlocks()
    parser.feed(html)
    parser.close()
    parser.flush()

    target = compact(EVENT)
    in_event = False
    for text, links in parser.blocks:
        if text.startswith(target):
            in_event = True
        elif DATED_EVENT.match(text) or (text and not links):
            # The page uses plain-text headings followed by linked bullet items.
            in_event = False

        if in_event:
            for label, href in links:
                if label == "成績":
                    url = urljoin(page_url, href)
                    parsed = urlsplit(url)
                    if parsed.scheme in {"http", "https"} and parsed.netloc:
                        return url
    return None


def main():
    request = Request(PAGE_URL, headers={"User-Agent": "HKRSA Site Monitor/1.0"})
    with urlopen(request, timeout=20) as response:
        charset = response.headers.get_content_charset() or "utf-8"
        url = find_results(response.read().decode(charset), response.geturl())
    if url:
        print(f"HKRSA individual results for 22 November 2026: {url}")


if __name__ == "__main__":
    main()
