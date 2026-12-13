#!/usr/bin/env python3
"""Generate the Zensical docs tree from the blog's Jekyll-style sources.

Posts in ``_posts/`` and pages in ``_pages/`` stay in the format they have
always been written in (Jekyll front matter, kramdown-isms, ``post_url``
tags). This script translates them into a Zensical/Material blog layout under
``build/docs`` so that every URL the Jekyll site published keeps working:

* posts:      /<category>/<yyyy>/<mm>/<dd>/<slug>.html   (blog plugin)
* categories: /categories/<category>/                     (blog plugin)
* tags:       /tags/<tag>/                                (generated here)
* redirects:  every ``redirect_from`` entry               (generated here)
* pages:      their ``permalink``                         (generated here)

Run it before ``zensical build`` or ``zensical serve``.
"""

from __future__ import annotations

import datetime as dt
import html
import posixpath
import re
import shutil
import sys
import tomllib
from collections import defaultdict
from dataclasses import dataclass
from pathlib import Path, PurePosixPath

import yaml

ROOT = Path(__file__).resolve().parent.parent
POSTS = ROOT / "_posts"
PAGES = ROOT / "_pages"
DATA = ROOT / "_data"
ASSETS = ROOT / "assets"
DOCS = ROOT / "build" / "docs"

# Files copied verbatim to the site root.
STATIC_FILES = ["LICENSE"]

POST_NAME = re.compile(r"^(\d{4})-(\d{2})-(\d{2})-(.+)\.(?:md|markdown)$")
FRONT_MATTER = re.compile(r"\A---\s*\n(.*?)\n---\s*\n?", re.DOTALL)
POST_URL = re.compile(r"\{%\s*post_url\s+(\S+?)\s*%\}")
FENCE = re.compile(r"^\s*(```|~~~)")
AUTHOR = "rhwood"


def jekyll_slugify(value: str) -> str:
    """Mirror Jekyll's ``Utils.slugify`` in its default mode."""
    return re.sub(r"(?:[^\w]|_)+", "-", value.lower()).strip("-")


def as_list(value: object) -> list[str]:
    """Mirror Jekyll's handling of ``tags``/``categories`` front matter."""
    if value is None:
        return []
    if isinstance(value, str):
        return value.split()
    if isinstance(value, list):
        return [str(item) for item in value if item is not None]
    return [str(value)]


def split_front_matter(text: str) -> tuple[dict, str]:
    match = FRONT_MATTER.match(text)
    if not match:
        return {}, text
    return yaml.safe_load(match.group(1)) or {}, text[match.end() :]


def write_markdown(path: Path, meta: dict, body: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    front = yaml.safe_dump(meta, allow_unicode=True, sort_keys=False)
    path.write_text(f"---\n{front}---\n\n{body.lstrip()}", encoding="utf-8")


def redirect_html(target: str) -> str:
    target = html.escape(target, quote=True)
    return (
        "<!doctype html>\n"
        '<html lang="en">\n'
        "<head>\n"
        '  <meta charset="utf-8">\n'
        "  <title>Redirecting&hellip;</title>\n"
        f'  <link rel="canonical" href="{target}">\n'
        f'  <meta http-equiv="refresh" content="0; url={target}">\n'
        '  <meta name="robots" content="noindex">\n'
        f'  <script>location.replace("{target}" + location.hash)</script>\n'
        "</head>\n"
        "<body>\n"
        f'  <a href="{target}">Click here if you are not redirected.</a>\n'
        "</body>\n"
        "</html>\n"
    )


def redirect_file(source: str) -> PurePosixPath:
    """Return the file Jekyll's redirect-from would have written for a URL."""
    path = source.strip("/")
    if source.endswith("/") or not path:
        return PurePosixPath(path, "index.html")
    if not PurePosixPath(path).suffix:
        path += ".html"
    return PurePosixPath(path)


# ---------------------------------------------------------------------------
# Markdown translation
# ---------------------------------------------------------------------------


def translate_body(body: str, post_files: dict[str, str], relative_to: str) -> str:
    """Convert the kramdown/Liquid-isms used in posts to Python-Markdown."""

    def post_url(match: re.Match) -> str:
        name = match.group(1)
        if name not in post_files:
            sys.exit(f"error: post_url target '{name}' does not exist")
        target = PurePosixPath(post_files[name])
        return relpath(target, PurePosixPath(relative_to).parent)

    out = []
    in_fence = False
    for line in body.splitlines(keepends=True):
        if FENCE.match(line):
            in_fence = not in_fence
        elif not in_fence:
            line = POST_URL.sub(post_url, line)
            # kramdown/CommonMark hard line break: a trailing backslash.
            stripped = line.rstrip("\n")
            if stripped.endswith("\\") and not stripped.endswith("\\\\"):
                line = stripped[:-1] + "<br>\n"
        out.append(line)
    return "".join(out)


def relpath(target: PurePosixPath, start: PurePosixPath) -> str:
    return posixpath.relpath(str(target), str(start) or ".")


def add_excerpt_marker(body: str) -> str:
    """Show only the first paragraph on index pages, like Jekyll's excerpts."""
    lines = body.splitlines(keepends=True)
    in_fence = False
    seen_text = False
    for index, line in enumerate(lines):
        if FENCE.match(line):
            in_fence = not in_fence
            seen_text = True
            continue
        if in_fence:
            continue
        if line.strip():
            # Headings alone make a poor excerpt; keep going to the next block.
            if not line.lstrip().startswith("#"):
                seen_text = True
        elif seen_text:
            excerpt, rest = "".join(lines[:index]), "".join(lines[index:])
            if not rest.strip() or "[^" in excerpt:
                return body
            return f"{excerpt}\n<!-- more -->\n{rest}"
    return body


# ---------------------------------------------------------------------------
# Posts
# ---------------------------------------------------------------------------


@dataclass
class Post:
    source: Path
    name: str
    slug: str
    date: dt.datetime
    title: str
    categories: list[str]
    tags: list[str]
    redirects: list[str]
    meta: dict
    body: str
    docs_path: str = ""
    url: str = ""


def parse_date(value: object, fallback: dt.date) -> dt.datetime:
    if isinstance(value, dt.datetime):
        return value.replace(tzinfo=None)
    if isinstance(value, dt.date):
        return dt.datetime.combine(value, dt.time())
    if isinstance(value, str):
        for fmt in ("%Y-%m-%d %H:%M:%S", "%Y-%m-%d %H:%M", "%Y-%m-%d"):
            try:
                return dt.datetime.strptime(value.strip()[: len(fmt) + 2], fmt)
            except ValueError:
                continue
    return dt.datetime.combine(fallback, dt.time())


def load_posts() -> list[Post]:
    posts = []
    today = dt.datetime.now()
    for source in sorted(POSTS.glob("*.md")):
        match = POST_NAME.match(source.name)
        if not match:
            sys.exit(f"error: {source.name} is not named YYYY-MM-DD-slug.md")
        year, month, day, slug = match.groups()
        meta, body = split_front_matter(source.read_text(encoding="utf-8"))
        if meta.get("published") is False:
            continue
        date = parse_date(meta.get("date"), dt.date(int(year), int(month), int(day)))
        if date > today:  # Jekyll does not publish future-dated posts.
            continue
        categories = as_list(meta.get("categories")) or as_list(meta.get("category"))
        post = Post(
            source=source,
            name=source.stem,
            slug=jekyll_slugify(meta.get("slug") or slug),
            date=date,
            title=str(meta.get("title") or slug.replace("-", " ").title()),
            categories=categories,
            tags=as_list(meta.get("tags")) or as_list(meta.get("tag")),
            redirects=as_list(meta.get("redirect_from")),
            meta=meta,
            body=body,
        )
        post.docs_path = f"posts/{source.name}"
        category_path = "/".join(jekyll_slugify(c) for c in categories)
        prefix = f"/{category_path}" if category_path else ""
        post.url = f"{prefix}/{date:%Y/%m/%d}/{post.slug}.html"
        posts.append(post)
    return posts


def write_posts(posts: list[Post]) -> None:
    post_files = {post.name: post.docs_path for post in posts}
    for post in posts:
        meta = {
            "title": post.title,
            "date": post.date,
            "slug": post.slug,
            "authors": [AUTHOR],
            "categories": post.categories,
        }
        if post.tags:
            meta["tags"] = post.tags
        for key in ("description", "draft", "pin", "readtime"):
            if key in post.meta:
                meta[key] = post.meta[key]
        body = translate_body(post.body, post_files, post.docs_path)
        write_markdown(DOCS / post.docs_path, meta, add_excerpt_marker(body))


# ---------------------------------------------------------------------------
# Tags (Jekyll archives published one page per tag at /tags/<slug>/)
# ---------------------------------------------------------------------------


def write_tags(posts: list[Post]) -> None:
    by_slug: dict[str, list[Post]] = defaultdict(list)
    names: dict[str, str] = {}
    for post in posts:
        for tag in dict.fromkeys(post.tags):
            slug = jekyll_slugify(tag)
            if not slug:
                continue
            by_slug[slug].append(post)
            names.setdefault(slug, tag)

    write_markdown(
        DOCS / "tags" / "index.md",
        {"title": "Tags", "hide": ["toc"]},
        "<!-- material/tags -->\n",
    )
    for slug, tagged in sorted(by_slug.items()):
        page = f"tags/{slug}/index.md"
        lines = []
        for post in sorted(tagged, key=lambda p: p.date, reverse=True):
            link = relpath(PurePosixPath(post.docs_path), PurePosixPath(page).parent)
            lines.append(f"- {post.date:%B %-d, %Y}: [{post.title}]({link})")
        write_markdown(
            DOCS / page,
            {"title": names[slug], "search": {"exclude": True}},
            "\n".join(lines) + "\n",
        )


# ---------------------------------------------------------------------------
# Pages
# ---------------------------------------------------------------------------


def page_docs_path(permalink: str) -> str:
    path = permalink.strip("/")
    if not path:
        return "index.md"
    if permalink.endswith("/"):
        return f"{path}/index.md"
    return f"{path.removesuffix('.html')}.md"


def write_pages(post_files: dict[str, str]) -> list[str]:
    written = []
    for source in sorted(PAGES.rglob("*.md")):
        meta, body = split_front_matter(source.read_text(encoding="utf-8"))
        relative = source.relative_to(PAGES).with_suffix("").as_posix()
        docs_path = page_docs_path(meta.get("permalink") or f"/{relative}/")
        out = {k: meta[k] for k in ("title", "description") if k in meta}
        if meta.get("hidden"):
            out["hide"] = ["navigation"]
        body = translate_body(body, post_files, docs_path)
        write_markdown(DOCS / docs_path, out, body)
        written.append(docs_path)
    return written


# ---------------------------------------------------------------------------
# Redirects
# ---------------------------------------------------------------------------


def write_redirects(posts: list[Post], pages: list[str]) -> None:
    redirects: dict[PurePosixPath, str] = {}
    for post in posts:
        for source in post.redirects:
            redirects[redirect_file(source)] = post.url
    # /axsw/ has been linked to, but Jekyll only ever published /axsw.html.
    for page in pages:
        if page.endswith(".md") and not page.endswith("index.md"):
            stem = page.removesuffix(".md")
            index = PurePosixPath(stem, "index.html")
            if not (DOCS / stem / "index.md").exists():
                redirects.setdefault(index, f"/{stem}.html")
    for path, target in redirects.items():
        out = DOCS / path
        if out.exists() or out.with_suffix(".md").exists():
            sys.exit(f"error: redirect {path} would overwrite a page")
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(redirect_html(target), encoding="utf-8")


# ---------------------------------------------------------------------------
# Main
# ---------------------------------------------------------------------------


def main() -> None:
    if DOCS.exists():
        shutil.rmtree(DOCS)
    DOCS.mkdir(parents=True)

    shutil.copytree(ASSETS, DOCS / "assets")
    for name in STATIC_FILES:
        shutil.copy2(ROOT / name, DOCS / name)
    shutil.copy2(DATA / "authors.yml", DOCS / ".authors.yml")
    config = tomllib.loads((ROOT / "zensical.toml").read_text(encoding="utf-8"))
    site_url = config["project"]["site_url"].rstrip("/")
    (DOCS / "robots.txt").write_text(f"Sitemap: {site_url}/sitemap.xml\n", encoding="utf-8")

    posts = load_posts()
    write_posts(posts)
    write_tags(posts)
    pages = write_pages({post.name: post.docs_path for post in posts})
    write_redirects(posts, pages)
    print(f"Prepared {len(posts)} posts and {len(pages)} pages in {DOCS.relative_to(ROOT)}")


if __name__ == "__main__":
    main()
