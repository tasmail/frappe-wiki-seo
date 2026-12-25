"""Wiki 3 (Frappe 16): the route map of the tree, the language of the request and the rules that are left for the body.

The fixtures are the `<head>` of a page as a local Frappe 16 site with Wiki 3.7.0 served it to a visitor whose browser
asks for English, after the publisher of the infrastructure repository set `meta_title`.
"""

import re
import types

import pytest
from conftest import fixture, html_response, make_request

from wiki_seo import hook, routes

SLUG = "howto-change-localization"
BASE = "https://www.fossdoc.com"
PAGES = [
	("wiki3_uk.html", "docs", "uk", "Зміна локалізації СЕД | FossDoc"),
	("wiki3_ru.html", "ru/docs", "ru", "Изменение локализации СЭД | FossDoc"),
	("wiki3_en.html", "en/docs", "en", "How to Change Localization Settings in FossDoc | FossDoc"),
]


def test_only_published_pages_of_a_published_space_are_in_the_map(frappe_stub):
	from conftest import Wiki3

	frappe_stub.wiki = wiki = Wiki3()
	wiki.add_space(
		"docs", ["a", "b", "draft", "x/y"], unpublished=("draft",), groups=("group",), links=("link",)
	)
	wiki.add_space("closed", ["a"], published=0)
	wiki.documents.append(("elsewhere/c", "docs#space", 1, 0, 0))  # a route that is not under its space
	wiki.documents.append(("docs/orphan", None, 1, 0, 0))  # a document outside every space
	route_map = routes.build()
	assert route_map.wiki3 and route_map.first == {}
	assert route_map.routes == {"docs/a": ("docs", "a"), "docs/b": ("docs", "b")}
	assert route_map.page("/Docs/A/") == ("docs", "a") and route_map.page("/docs/group") is None
	assert wiki.queries == ["Wiki Space", "Wiki Document"]


def test_the_cached_map_remembers_the_wiki(fossdoc3):
	assert routes.get().wiki3 and routes.get().wiki3
	assert fossdoc3.wiki.queries == ["Wiki Space", "Wiki Document"]


def test_a_site_with_wiki_2_keeps_its_map(fossdoc):
	assert not routes.get().wiki3 and routes.get().first["docs"] == "docs-overview"


@pytest.mark.parametrize(("path", "language"), [(f"/{space}/{SLUG}", lang) for _, space, lang, _ in PAGES])
def test_a_page_of_a_space_is_rendered_in_the_language_of_the_space(fossdoc3, path, language):
	fossdoc3.local.request = make_request(path)
	fossdoc3.local.lang = "en-US"

	hook.before_request()

	assert fossdoc3.local.lang == language


@pytest.mark.parametrize(
	("path", "host", "method"),
	[
		("/docs/no-such-page", "www.fossdoc.com", "GET"),  # not a page of the map
		("/docs", "www.fossdoc.com", "GET"),  # the space itself: a redirect
		("/about", "www.fossdoc.com", "GET"),  # a page of the site
		(f"/docs/{SLUG}", "other.example.org", "GET"),  # a host outside the configuration
		(f"/docs/{SLUG}", "www.fossdoc.com", "POST"),
	],
)
def test_any_other_request_keeps_the_language_of_the_visitor(fossdoc3, path, host, method):
	fossdoc3.local.request = make_request(path, method=method, host=host)
	fossdoc3.local.lang = "de"

	hook.before_request()

	assert fossdoc3.local.lang == "de"


def test_on_wiki_2_and_with_the_switch_off_the_language_is_not_touched(fossdoc, frappe_stub):
	fossdoc.local.request = make_request(f"/ru/docs/{SLUG}")
	fossdoc.local.lang = "de"
	hook.before_request()
	assert fossdoc.local.lang == "de"  # Wiki 2: the template does not use the language of the request

	from conftest import Wiki3

	frappe_stub.wiki = Wiki3()
	frappe_stub.wiki.add_space("ru/docs", [SLUG])
	frappe_stub.cache.values.clear()
	frappe_stub.local.conf["wiki_seo"]["enabled"] = False
	hook.before_request()
	assert fossdoc.local.lang == "de"


def test_a_failure_before_the_request_is_logged_and_never_raised(fossdoc3):
	fossdoc3.local.request = types.SimpleNamespace(method="GET", path=f"/docs/{SLUG}")  # no host: an error
	fossdoc3.local.lang = "de"

	hook.before_request()

	assert fossdoc3.local.lang == "de"
	assert any("the language of the space was not set" in line for line in fossdoc3.log.lines)


@pytest.mark.parametrize(("name", "space", "language", "title"), PAGES)
def test_a_served_page_of_wiki_3_gets_the_language_the_pairs_and_the_site_name(
	fossdoc3, name, space, language, title
):
	original = fixture(name)
	response = html_response(original)

	hook.after_request(response=response, request=make_request(f"/{space}/{SLUG}"))

	data = response.get_data()
	text = data[: data.index(b"</head>")].decode()
	assert response.headers["X-Wiki-Seo"] == "1"
	assert (
		re.search(r"<html[^>]*>", text).group(0) == f'<html lang="{language}" dir="ltr" class="scroll-pt-20">'
	)
	assert re.findall(r'<meta name="language"[^>]*>', text) == [
		f'<meta name="language" content="{language}">'
	]
	assert re.findall(r'<link rel="alternate" hreflang="([^"]+)" href="([^"]+)" data-fd-hreflang>', text) == [
		("uk", f"{BASE}/docs/{SLUG}"),
		("ru", f"{BASE}/ru/docs/{SLUG}"),
		("en", f"{BASE}/en/docs/{SLUG}"),
		("x-default", f"{BASE}/docs/{SLUG}"),
	]
	assert re.findall(r'<meta property="og:site_name"[^>]*>', text) == [
		'<meta property="og:site_name"  content="FossDoc">'
	]
	# the title is `meta_title` of the page: the hook leaves it, and everything after the head, as it was
	assert re.search(r"<title>\s*(.*?)\s*</title>", text, re.DOTALL).group(1) == title
	assert data[data.index(b"</head>") :] == original[original.index(b"</head>") :]


def test_a_head_request_gets_the_language_too(fossdoc3):
	fossdoc3.local.request = make_request(f"/ru/docs/{SLUG}", method="HEAD")
	fossdoc3.local.lang = "en"

	hook.before_request()

	assert fossdoc3.local.lang == "ru"


def test_an_error_in_a_rule_leaves_the_page_as_it_was(fossdoc3, monkeypatch):
	def broken(*args, **kwargs):
		raise ValueError("a rule failed")

	monkeypatch.setattr(hook, "add_site_name", broken)
	original = fixture("wiki3_uk.html")
	response = html_response(original)

	hook.after_request(response=response, request=make_request(f"/docs/{SLUG}"))

	assert response.get_data() == original and "X-Wiki-Seo" not in response.headers


def test_a_second_pass_changes_nothing(fossdoc3):
	response = html_response(fixture("wiki3_ru.html"))
	request = make_request(f"/ru/docs/{SLUG}")
	hook.after_request(response=response, request=request)
	once = response.get_data()

	hook.after_request(response=response, request=request)

	assert response.get_data() == once
