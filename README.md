rhwood.github.io
================

[![OpenSSF Scorecard](https://api.securityscorecards.dev/projects/github.com/rhwood/rhwood.github.io/badge)](https://securityscorecards.dev/viewer/?uri=github.com/rhwood/rhwood.github.io)

My personal site, built with [Zensical](https://zensical.org) and published with [GitHub Pages](https://github.com/pages).

Writing
-------

- Posts go in `docs/posts/` as `YYYY-MM-DD-slug.md` with this front matter:

  ```yaml
  ---
  title: Post title
  date: 2026-12-13 00:00:00
  slug: slug            # must match the file name; it is part of the URL
  authors:
  - rhwood
  categories:
  - Mutterings
  tags:                 # optional
  - Example
  ---
  ```

  Posts are published at `/<category>/<yyyy>/<mm>/<dd>/<slug>.html`. Put `<!-- more -->`
  after the first paragraph to limit the excerpt shown on index pages. Use `draft: true`
  to keep a post unpublished. Link to another post with a relative link to its file, such as
  `[text](2026-11-15-parent-care.md)`.
- Pages go in `docs/`; a page's path sets its URL (`docs/about/index.md` is `/about/`).
- Images and other files go in `docs/assets/`.
- Old URLs are redirected with `[project.plugins.redirects.redirect_maps]` in `zensical.toml`.

Building
--------

```sh
python3 -m venv .venv && . .venv/bin/activate
pip install --require-hashes -r requirements.txt
zensical serve          # preview at http://localhost:8000
zensical build --strict # output in _site/
```

`requirements.txt` pins every dependency with hashes and is generated from `requirements.in`.
To change dependencies, edit `requirements.in` and regenerate it with
[pip-tools](https://pip-tools.readthedocs.io):

```sh
pip-compile --generate-hashes --allow-unsafe --strip-extras requirements.in
```

Checking links
--------------

Links are checked with [lychee](https://lychee.cli.rs). Links within the site are checked
against `_site/` (not the live site), so new pages pass before they are deployed.

```sh
scripts/lychee-site-config.sh  # after zensical build
lychee --offline --config lychee.toml --config lychee/site.toml '_site/**/*.html'
```

CI runs this offline check on every pull request. Links to other sites are checked weekly by
`.github/workflows/links.yml`, which opens or updates a "Broken links" issue when any fail
(drop `--offline` to run that check locally).
