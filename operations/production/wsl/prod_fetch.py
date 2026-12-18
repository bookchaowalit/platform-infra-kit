"""prod fetch: the pages of a web comic saved into a project, by following its
"next" links from a first page (standard library only, no GPU).

  python3 prod_fetch.py <project> <first-page-url> [KEY=VALUE...]
  (from the Mac: prod fetch <project> <first-page-url> [KEY=VALUE...])

On each page it saves the comic picture as 0001.jpg, 0002.jpg ... in
~/art/inbox/<project>/, then goes on to the page the "next" link points to,
until there is no next page, a page comes round again, or MAX is reached.
The comic picture is the one inside an element whose id or class says
"comic", else the largest picture on the page. It keeps to the site's
robots.txt, waits DELAY seconds between pages, and picks up where it stopped
(fetch.txt lists every page and the file it gave), so Ctrl-C is safe.

Use it only for comics you may read and keep (the author's own site, your
own purchases), for your own reading. Then: prod ai manga <project>.

Settings:
  MAX=300        pages at most this run (prod ai manga takes 300 a job)
  DELAY=2        seconds between pages (1-30): go easy on the author's server
  MATCH=<text>   only pictures whose address contains this (when the wrong
                 picture is picked, e.g. MATCH=/comics/ or MATCH=uploads)
  NEXT=<text>    the next link's words, when the site names it oddly
"""

import html.parser
import os
import pathlib
import re
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
import urllib.robotparser

AGENT = "Mozilla/5.0 (compatible; prod-fetch/1.0; personal reading)"
NEXT_WORDS = (
    "next",
    "next page",
    "next »",
    "next ›",
    "next >",
    "›",
    "»",
    ">",
    "ถัดไป",
    "次",
    "次へ",
)
IMAGE_EXT = (".jpg", ".jpeg", ".png", ".webp", ".gif")


def fail(msg):
    sys.exit(f"fetch: {msg}")


class Page(html.parser.HTMLParser):
    """Pictures (with whether they sit in a 'comic' element) and next links."""

    def __init__(self, base, next_words):
        super().__init__(convert_charrefs=True)
        self.base, self.next_words = base, next_words
        self.stack = []  # open elements: (tag, says_comic)
        self.images = []  # (url, in_comic, width*height or 0)
        self.next = []  # (priority, url): 0 rel=next, 1 class next, 2 words
        self._a = None  # (href, text parts, priority)

    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        names = f"{a.get('id', '')} {a.get('class', '')}".lower()
        if tag not in ("img", "br", "link", "meta", "input", "source"):
            self.stack.append((tag, "comic" in names))
        rel = (a.get("rel") or "").lower().split()
        if tag == "link" and "next" in rel and a.get("href"):
            self.next.append((0, urllib.parse.urljoin(self.base, a["href"])))
        if tag == "img":
            src = a.get("data-src") or a.get("data-lazy-src") or a.get("src") or ""
            if not src and a.get("srcset"):
                src = a["srcset"].split(",")[-1].split()[0]
            if src and not src.startswith("data:"):
                try:
                    area = int(a.get("width", 0)) * int(a.get("height", 0))
                except ValueError:
                    area = 0
                in_comic = "comic" in names or any(c for _t, c in self.stack)
                self.images.append(
                    (urllib.parse.urljoin(self.base, src), in_comic, area)
                )
        if tag == "a" and a.get("href"):
            prio = (
                0
                if "next" in rel
                else 1
                if re.search(r"\bnext\b|comic-nav-next", names)
                else 2
            )
            self._a = (
                urllib.parse.urljoin(self.base, a["href"]),
                [a.get("title", "")],
                prio,
            )

    def handle_endtag(self, tag):
        for i in range(len(self.stack) - 1, -1, -1):
            if self.stack[i][0] == tag:
                del self.stack[i:]
                break
        if tag == "a" and self._a:
            href, text, prio = self._a
            words = " ".join(" ".join(text).split()).lower()
            if prio < 2 or words in self.next_words:
                self.next.append((prio, href))
            self._a = None

    def handle_data(self, data):
        if self._a:
            self._a[1].append(data)


def parse(page_html, url, next_words=NEXT_WORDS):
    p = Page(url, next_words)
    p.feed(page_html)
    return p.images, [u for _p, u in sorted(p.next, key=lambda x: x[0])]


def pick_image(images, match=""):
    """The comic picture's address, or None."""
    imgs = [i for i in images if not match or match in i[0]]
    imgs = [
        i
        for i in imgs
        if not re.search(
            r"logo|icon|avatar|banner|button|emoji|gravatar", i[0], re.IGNORECASE
        )
    ]
    comic = [i for i in imgs if i[1]]
    pool = comic or imgs
    if not pool:
        return None
    return max(pool, key=lambda i: i[2])[0] if any(i[2] for i in pool) else pool[0][0]


def pick_next(nexts, url, seen):
    for n in nexts:
        n = urllib.parse.urldefrag(n)[0]
        if n != url and n not in seen and n.startswith(("http://", "https://")):
            return n
    return None


def get(url, binary=False):
    if urllib.parse.urlsplit(url).scheme not in ("http", "https"):
        raise urllib.error.URLError(f"not a web address (http/https only): {url}")
    req = urllib.request.Request(url, headers={"User-Agent": AGENT})
    # the scheme is checked just above: no file:// or other local reads
    with (
        urllib.request.urlopen(req, timeout=60) as r
    ):  # nosemgrep: python.lang.security.audit.dynamic-urllib-use-detected.dynamic-urllib-use-detected
        data = r.read(60 * 1024 * 1024)
        if binary:
            return data, r.headers.get_content_type()
        return data.decode(r.headers.get_content_charset() or "utf-8", "replace")


def env_int(key, default, low, high):
    raw = os.environ.get(key, "").strip()
    try:
        v = int(raw) if raw else default
    except ValueError:
        fail(f"{key} must be a whole number: {raw}")
    if not low <= v <= high:
        fail(f"{key} must be {low}-{high}: {v}")
    return v


def fetch(project, start, inbox):
    if not re.fullmatch(r"[A-Za-z0-9._-]+", project):
        fail("project: letters, digits, . _ - only")
    if not start.startswith(("http://", "https://")):
        fail(f"the first page must be a web address: {start}")
    most = env_int("MAX", 300, 1, 2000)
    delay = env_int("DELAY", 2, 1, 30)
    match = os.environ.get("MATCH", "").strip()
    nxt = os.environ.get("NEXT", "").strip().lower()
    words = (*NEXT_WORDS, nxt) if nxt else NEXT_WORDS
    out = pathlib.Path(inbox) / project
    out.mkdir(parents=True, exist_ok=True)
    log = out / "fetch.txt"
    done = []  # (page url, file)
    if log.is_file():
        for line in log.read_text(encoding="utf-8").splitlines():
            if " | " in line and not line.startswith("#"):
                u, f = line.rsplit(" | ", 1)
                done.append((u, f))
    seen = {u for u, _f in done}
    robots = urllib.robotparser.RobotFileParser()
    root = "{0.scheme}://{0.netloc}".format(urllib.parse.urlsplit(start))
    robots.set_url(root + "/robots.txt")
    try:
        robots.read()
    except (urllib.error.URLError, OSError):
        robots = None
    url = start
    if done:  # carry on: the page after the last one saved
        url = done[-1][0]
        print(
            f"{len(done)} page(s) already in {project}; carrying on from {url}",
            flush=True,
        )
    n, saved = len(done), 0
    while url and saved < most:
        if robots and not robots.can_fetch(AGENT, url):
            fail(f"the site's robots.txt does not allow {url}")
        try:
            page = get(url)
        except (urllib.error.URLError, OSError) as e:
            fail(f"{url}: {e}")
        images, nexts = parse(page, url, words)
        if url not in seen:
            img = pick_image(images, match)
            if img:
                try:
                    data, ctype = get(img, binary=True)
                except (urllib.error.URLError, OSError) as e:
                    fail(f"{img}: {e}")
                ext = pathlib.PurePosixPath(
                    urllib.parse.urlsplit(img).path
                ).suffix.lower()
                if ext not in IMAGE_EXT:
                    ext = {
                        "image/png": ".png",
                        "image/webp": ".webp",
                        "image/gif": ".gif",
                    }.get(ctype, ".jpg")
                n += 1
                name = f"{n:04d}{ext}"
                (out / name).write_bytes(data)
                done.append((url, name))
                with log.open("a", encoding="utf-8") as f:
                    if log.stat().st_size == 0:
                        f.write(
                            "# prod fetch: page | file (delete a line and its file to fetch it again)\n"
                        )
                    f.write(f"{url} | {name}\n")
                saved += 1
                print(f"{name} <- {url}", flush=True)
            else:
                print(f"no comic picture on {url} (try MATCH=)", flush=True)
            seen.add(url)
        nxt_url = pick_next(nexts, url, seen)
        if not nxt_url:
            print("no next page: the end", flush=True)
            break
        url = nxt_url
        time.sleep(delay)
    print(
        f"done: {saved} new page(s), {n} in ~/art/inbox/{project}; next: prod ai manga {project}",
        flush=True,
    )


def main():
    args = [a for a in sys.argv[1:] if not re.fullmatch(r"[A-Z][A-Z0-9_]*=.*", a)]
    for a in sys.argv[1:]:
        if a not in args:
            k, v = a.split("=", 1)
            os.environ[k] = v
    if len(args) != 2:
        sys.exit(__doc__)
    inbox = os.environ.get("PROD_INBOX") or str(pathlib.Path.home() / "art/inbox")
    fetch(args[0], args[1], inbox)


if __name__ == "__main__":
    main()
