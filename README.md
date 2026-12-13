rhwood.github.io
================

[![OpenSSF Scorecard](https://api.securityscorecards.dev/projects/github.com/rhwood/rhwood.github.io/badge)](https://securityscorecards.dev/viewer/?uri=github.com/rhwood/rhwood.github.io)

My personal site, built with [Zensical](https://zensical.org) and published with [GitHub Pages](https://github.com/pages).

Writing
-------

- Posts go in `_posts/` as `YYYY-MM-DD-slug.md` with `title`, `date`, `categories`, and
  optionally `tags` and `redirect_from` front matter. Link to another post with
  `{% post_url YYYY-MM-DD-slug %}`.
- Pages go in `_pages/` with a `permalink`.
- Images and other files go in `assets/`.

`scripts/prepare.py` translates these sources into a Zensical blog under `build/docs`,
keeping every URL the site has ever published (posts, categories, tags, and redirects).

Building
--------

```sh
python3 -m venv .venv && . .venv/bin/activate
pip install -r requirements.txt
python scripts/prepare.py
zensical serve          # preview at http://localhost:8000
zensical build --strict # output in _site/
```

Re-run `scripts/prepare.py` after editing anything in `_posts/`, `_pages/`, or `assets/`.
