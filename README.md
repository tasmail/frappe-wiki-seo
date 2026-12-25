# frappe-wiki-seo

Server-side SEO for Frappe Wiki pages: lang, hreflang, title suffix and X-Robots-Tag through request hooks.

The Frappe app `wiki_seo` (Frappe v15 with Wiki 2 and Frappe v16 with Wiki 3, the Wiki app of `frappe/wiki`). It does nothing until a site has the site config key
`wiki_seo`; with the key it fixes the HTML of the Wiki pages as they are served and adds `X-Robots-Tag` to the error
pages and the service pages of the site. It does not import, change or fork the Wiki app.

Status: **under construction, not installed on any site yet.** The plan and the deploy side (the release group, the
playbook that installs the app and writes the key) are in the infrastructure repository `tasmail/erpnext-infra`.

## Why

The template of the Wiki (`wiki/doctype/wiki_page/templates/base.html`) writes `<html lang="en">` on every page whatever
the language of the space, takes the `language` meta from the site, prints no `hreflang` links, writes the page title
without the name of the site and no `og:site_name`, and points the logo either to the space route (a 301 to its first
page) or, when the space has no logo, to `" /"` (the site root, with a space). A script in the browser can fix the
rendered page, but a crawler that does not run scripts sees the template. This app makes the same fixes in the response
itself.

## How it works

One hook, `after_request` (`wiki_seo.hook.after_request`). Frappe calls it for every request after the response is made,
also for a page that came from the page cache or the HTML cache of the Wiki, so a cached page is fixed too and switching the
hook on or off needs no cache clear. The hook never raises. The header rules run first and on their own; the body rules
run after them in their own `try/except`, so a failure there (the route map, a rule) leaves the body as it was and never
costs the header. A failing route map (no Wiki, a database or cache error) is not asked again for 60 s. Errors are logged
to `frappe.logger("wiki_seo")` at most once a minute per kind and process. The new body is computed in full first and set
with one `response.set_data()`.

**Guards**, in this order; each leaves the response untouched:

1. no `wiki_seo` key, or `enabled` not explicitly on (the kill switch: only `true`, `1`, `"on"`, `"true"`, `"yes"`
   enable it; an absent, `null`, empty or any other value is off);
2. no response (Frappe passes `None` after an `HTTPException` such as `NotFound`);
3. a host that is not in `hosts` (lower case, the port dropped);
4. a method other than `GET` or `HEAD`;
5. a `direct_passthrough` or streamed response (files, downloads);
6. a body with `Content-Encoding`;
7. a path under `/api`, `/app`, `/desk`, `/assets`, `/files`, `/private`, `/socket.io` (whole path segments);
8. any redirect (3xx).

**Header rules** (the body is not read): `X-Robots-Tag: noindex, nofollow` is added to a response whose first path segment
is in `noindex_paths` (any status, the case ignored: `/login`, `/orders/SO-0001`), and to an HTML response with a status
of 400 or more (`noindex_errors`), and to the copies of the pages that Wiki 3 serves for agents below a configured space:
`<page>.md` (a 200 answer of the type `text/markdown`) and `<space>/llms.txt`. They repeat the pages, so they stay readable and out
of the index. It is not added when the response already has that value.

**Body rules**, only for a `200` `text/html` (UTF-8) response whose path is a published page in the sidebar of a configured
space (so the editor, the revisions, a new page, a patch preview and every non-Wiki page never match; the query arguments
`editWiki`, `newWiki` and `wikiPagePatch` are skipped too), only in the `<head>` and in the first navbar anchor:

- `<html lang>` and `<meta name="language">` = the language of the space;
- after the canonical link, one `<link rel="alternate" hreflang="..." href="<base_url>/<space>/<slug>" data-fd-hreflang>`
  per space that publishes the same slug, then `x-default` (`x_default`, or the first language of the slug when it has
  no page in that language); only for a slug that two or more spaces publish, and not when such links are already there
  (a browser script that removes and adds `data-fd-hreflang` links does not make duplicates);
- `<title>` + `title_suffix`, unless the title already ends with it;
- `<meta property="og:site_name">` = `site_name`, unless the page has one;
- the logo anchor (`class="navbar-brand"`, its attributes may span lines) points to the first page of the sidebar of the
  space, for both branches of the template.

A missing element skips its rule only. A rewritten page carries `X-Wiki-Seo: 1`. The rewrite is idempotent.

**Wiki 3 (Frappe v16).** A site that has the DocType `Wiki Document` runs Wiki 3, and the app does there only what the
Wiki lacks. Wiki 3 writes the title itself (`meta_title` of the page, which the publisher of the pages sets) and has no
logo link, so the title and the logo rules do not run. It renders a page in the language of the visitor, not of the
space, so a second hook, `before_request` (`wiki_seo.hook.before_request`), sets the language of the request to the
language of the space for a `GET` or `HEAD` of a page of the route map on a configured host: `<html lang>`, the language
meta and the interface texts of the page then come out right from the Wiki itself (and so does a page that the Wiki
caches). It never raises; on a failure the page is rendered in the language of the visitor. The body rules that stay:
`<html lang>` and the language meta (a no-op after the first hook), the `hreflang` links, and `og:site_name`, where the
name of the space that Wiki 3 prints is replaced by `site_name`. The header rules are the same. The route map is made
from the published spaces and their published documents that are neither a group nor an external link (two queries),
and the `doc_events` of Wiki Document delete its key. `title_suffix` is not used on Wiki 3. Only a page whose route
is the route of its space and one more segment (`docs/page`, as the publisher and the migration from Wiki 2 write it) is in
the map; a page made in the editor of Wiki 3 has its group in the route (`docs/group/page`) and is left alone.

**Route map.** `{route: (space, slug)}` and the first page of each sidebar, made by two `frappe.get_all` queries (the
sidebars of the Wiki Spaces, the published Wiki Pages) and kept in `frappe.cache` under `wiki_seo:route_map` for 600 s. The
`doc_events` of Wiki Page (`on_update`, `on_trash`, `after_rename`) and Wiki Space (`on_update`, `on_trash`) delete the
key. The route map is asked only for a path under a configured space (the case ignored). Limits, all bounded by the
600 s TTL: a change that fires no document event (SQL, a patch, a method that writes with `frappe.db.set_value`, such as
`update_page_settings` of the Wiki, which changes the route and `hide_on_sidebar` of a page) is not seen until the key expires; the key is dropped before
the transaction commits, so a request between the event and the commit can store the old map again for up to 600 s.
Slugs in the URLs that the hook writes are percent-quoted; two spaces of one language give one link of that language (the
first space of the config that publishes the slug).

## Configuration

The site config key `wiki_seo` (one JSON object), read on every request: a change needs no restart (Frappe v16 keeps
the site config in memory for a short time: a change, the kill switch too, acts within about a minute). A missing or malformed
field takes the default; unknown fields are ignored.

| Field | Meaning | Default |
| --- | --- | --- |
| `enabled` | `true` (or `1`, `"on"`, `"true"`, `"yes"`) turns the hook on; anything else is the kill switch | off |
| `hosts` | the host names the hook acts on; any other host of the site is left alone | none (the hook does nothing) |
| `base_url` | the canonical origin of the `hreflang` links | `""` |
| `spaces` | space route -> language, e.g. `{"docs": "uk", "ru/docs": "ru", "en/docs": "en"}`; the order is the order of the links | none (no body rule) |
| `x_default` | the language of `x-default` | `"uk"` |
| `title_suffix` | appended to `<title>`, e.g. `" \| Example"` | none |
| `site_name` | the value of `og:site_name` | none |
| `noindex_paths` | first path segments that get `X-Robots-Tag`, e.g. `["login", "cart"]` | none |
| `noindex_errors` | `X-Robots-Tag` on HTML responses with a status of 400 or more | `true` |

Example:

```json
{
  "wiki_seo": {
    "enabled": true,
    "hosts": ["www.example.com", "example.com"],
    "base_url": "https://www.example.com",
    "spaces": {"docs": "uk", "ru/docs": "ru", "en/docs": "en"},
    "x_default": "uk",
    "title_suffix": " | Example",
    "site_name": "Example",
    "noindex_paths": ["login", "update-password", "me"],
    "noindex_errors": true
  }
}
```

## Cost

Every request costs a config read and a few comparisons; the header rules (also on `/login` and on error pages) read no
body, run no query and make no Redis call. A `200` HTML page under a configured space costs one `frappe.cache` read (the
route map; two queries when it is rebuilt, at most once per 600 s); a Wiki page then a few regular expressions over the head and up to the logo anchor and one `set_data` (`tests/test_performance.py` bounds a 600 KB page
at 50 ms, best of 20 runs, generous on purpose for a loaded CI runner).

## Removing it

Switch it off with `enabled: false` first. Uninstall the app from every site that has it before the code leaves the
bench image.

## Development

```
pip install werkzeug==3.1.9 ruff==0.17.3 pytest==9.2.0 pytest-cov==7.1.0 tomli
ruff check . && ruff format --check .
pytest --cov
```

The unit tests run without a bench against a `frappe` stub (`tests/conftest.py`) and real werkzeug responses. The
fixtures in `tests/fixtures/` are the head and the navbar of Wiki pages as two sites served them and the head of the
same page as a local Frappe v16 site with Wiki 3 served it (`wiki3_*.html`; all cut by `scripts/cut_fixture.py`), the pages and language pairs of the documentation publisher of the infrastructure repository
(`pairs.json`: the parity of the `hreflang` pairs with its browser script) and the configuration its deploy script writes
(`infra_config.json`: the contract between the two sides).

## License

MIT, see `LICENSE`.
