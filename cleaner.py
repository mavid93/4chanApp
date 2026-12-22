"""Turns post HTML into plain data. Raw HTML from posts is never shown."""

import html
import re
from html.parser import HTMLParser


class _PostParser(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.lines = [[]]
        self.styles = []   # open tags that change how text looks
        self.quotes = []   # post numbers this post replies to

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        classes = attrs.get("class") or ""
        if tag == "br":
            self.lines.append([])
        elif tag == "a":
            match = re.search(r"#p(\d+)$", attrs.get("href") or "")
            number = int(match.group(1)) if match and "quotelink" in classes else None
            if number:
                self.quotes.append(number)
            self.styles.append(("a", "reply" if number else "text", number))
        elif tag == "span":
            kind = "quote" if "quote" in classes.split() else "dead" if "deadlink" in classes else "text"
            self.styles.append(("span", kind, None))
        elif tag == "s":
            self.styles.append(("s", "spoiler", None))
        elif tag == "pre":
            self.styles.append(("pre", "code", None))

    def handle_endtag(self, tag):
        for index in range(len(self.styles) - 1, -1, -1):
            if self.styles[index][0] == tag:
                del self.styles[index]
                return

    def handle_data(self, data):
        kind, number = "text", None
        for _, style, target in self.styles:
            if style != "text":
                kind, number = style, target
        line = self.lines[-1]
        # <wbr> splits long words into pieces; join them again
        if line and line[-1]["kind"] == kind and line[-1]["number"] == number:
            line[-1]["text"] += data
        else:
            line.append({"text": data, "kind": kind, "number": number})


def parse(comment):
    """Return (lines, quoted_post_numbers) for a post's HTML comment."""
    parser = _PostParser()
    parser.feed(comment or "")
    parser.close()
    return parser.lines, list(dict.fromkeys(parser.quotes))


def to_text(comment):
    lines, _ = parse(comment)
    return "\n".join("".join(part["text"] for part in line) for line in lines).strip()


def title_of(post):
    """The subject, or the start of the comment when there is none."""
    subject = html.unescape(post.get("sub", "")).strip()
    if subject:
        return subject
    first = " ".join(to_text(post.get("com", "")).split())
    if not first:
        return "No title"
    return first if len(first) <= 80 else first[:77].rstrip() + "..."
