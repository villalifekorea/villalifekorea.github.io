"""Copy new and edited posts from the public Blogger feed into this site.

Uses the pages already in this repository as templates, so the design lives in
index.html and posts/*.html. Run from the repository root: python3 sync.py
"""
import html, json, re, urllib.request
from pathlib import Path

BLOG = "https://villalifekorea.blogspot.com"
MENU = {"Renting Guide", "Villa Basics", "Bills and Repairs"}
STATE = Path("sync.json")
CARD = r'<article class="card">.*?</article>'
esc = html.escape


def get(url):
    return urllib.request.urlopen(url, timeout=60).read().decode("utf-8")


def put(pattern, value, text):
    """Replace exactly one match, or stop rather than publish a broken page."""
    new, n = re.subn(pattern, lambda m: value, text, count=1, flags=re.S)
    if n != 1:
        raise SystemExit(f"template is missing: {pattern}")
    return new


def light(text, size=r"\2"):
    """Ask Blogger's image server for a JPEG, about a tenth of the PNG's weight."""
    return re.sub(r"(https://blogger\.googleusercontent\.com/[^\"]*?/s)(\d+)/", rf"\g<1>{size}-rj-l80/", text)


entries, start = [], 1
while True:
    feed = json.loads(get(f"{BLOG}/feeds/posts/default?alt=json&max-results=50&start-index={start}"))["feed"]
    batch = feed.get("entry", [])
    entries += batch
    start += len(batch)
    if not batch or start > int(feed["openSearch$totalResults"]["$t"]):
        break
if not entries:
    raise SystemExit("the feed is empty, nothing was changed")

posts = []
for entry in entries:
    url = next(l["href"] for l in entry["link"] if l["rel"] == "alternate")
    slug = url.rsplit("/", 1)[1]
    if not re.fullmatch(r"[\w-]+\.html", slug):
        raise SystemExit(f"unexpected post address: {url}")
    posts.append(dict(url=url, slug=slug, title=entry["title"]["$t"], date=entry["published"]["$t"][:10],
                      updated=entry["updated"]["$t"], body=entry["content"]["$t"],
                      tags=[c["term"] for c in entry.get("category", []) if c["term"] in MENU]))
if len({p["slug"] for p in posts}) != len(posts):
    raise SystemExit("two posts share one file name")

state = {p["slug"]: p["updated"] for p in posts}
if STATE.exists() and json.loads(STATE.read_text(encoding="utf-8")) == state:
    print("no change")
    raise SystemExit(0)

index = Path("index.html").read_text(encoding="utf-8")
card_template = re.search(CARD, index, re.S).group(0)
post_template = sorted(Path("posts").glob("*.html"))[0].read_text(encoding="utf-8")

pages, cards = {}, []
for p in posts:
    m = re.search(r"content='([^']*)' name='description'", get(p["url"]))
    desc = esc(html.unescape(m.group(1))) if m else ""
    title, url, date = esc(p["title"]), esc(p["url"]), p["date"]
    body = p["body"]
    for other in posts:                      # links between posts stay on this site
        body = body.replace(f'href="{other["url"]}"', f'href="{other["slug"]}"')
    cover = re.search(r'src="(https://[^"]+)"', body)
    cover = cover.group(1) if cover else ""
    seen = []                                # the first picture loads at once, the rest when needed
    body = re.sub(r'src="https://', lambda m: seen.append(1) or ("" if len(seen) == 1 else 'loading="lazy" ') + m.group(0),
                  light(body))
    article = (f'<article>\n<h1>{title}</h1>\n<time datetime="{date}">{date}</time>\n'
               f'<p class="note">First published on <a href="{url}">Villa Life Korea</a>.</p>\n{body}\n</article>')
    page = put(r"<article>.*</article>", article, post_template)
    page = put(r"<title>.*?</title>", f"<title>{title} | Villa Life Korea</title>", page)
    page = put(r'name="description" content="[^"]*"', f'name="description" content="{desc}"', page)
    page = put(r'"og:title" content="[^"]*"', f'"og:title" content="{title} | Villa Life Korea"', page)
    page = put(r'"og:description" content="[^"]*"', f'"og:description" content="{desc}"', page)
    page = put(r'"og:image" content="[^"]*"', f'"og:image" content="{light(cover)}"', page)
    pages[p["slug"]] = put(r'rel="canonical" href="[^"]*"', f'rel="canonical" href="{url}"', page)

    card = put(r'href="posts/[^"]*" tabindex', f'href="posts/{p["slug"]}" tabindex', card_template)
    card = (put(r'src="[^"]*"', f'src="{light(cover, 480)}"', card) if cover
            else put(r'<a href="[^"]*" tabindex.*?</a>', "<span></span>", card))
    tags = "".join(f'<span class="tag">{esc(t)}</span>' for t in p["tags"])
    card = put(r"<div>.*?<h2>.*?</h2>", f'<div>{tags}<h2><a href="posts/{p["slug"]}">{title}</a></h2>', card)
    card = put(r"<time .*?</time>", f'<time datetime="{date}">{date}</time>', card)
    cards.append(put(r"<p>.*?</p>", f"<p>{desc}</p>", card))

for old in Path("posts").glob("*.html"):     # posts removed from Blogger disappear here too
    if old.name not in pages:
        old.unlink()
for slug, page in pages.items():
    Path("posts", slug).write_text(page, encoding="utf-8", newline="\n")
newest = re.search(r'src="(https://[^"]+)"', cards[0])
if newest:
    index = put(r'"og:image" content="[^"]*"', f'"og:image" content="{newest.group(1)}"', index)
first, last = index.index('<article class="card">'), index.rindex("</article>") + len("</article>")
Path("index.html").write_text(index[:first] + "\n".join(cards) + index[last:], encoding="utf-8", newline="\n")
STATE.write_text(json.dumps(state, indent=1) + "\n", encoding="utf-8", newline="\n")
print(f"{len(posts)} posts written")
