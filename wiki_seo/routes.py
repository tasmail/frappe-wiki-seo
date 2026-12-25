"""The route map of the Wiki: which served route is which page of which space, read from the database once per 600 s.

Wiki 2 (Frappe 15): only a published Wiki Page that stands in the sidebar of a Wiki Space (a Wiki Group Item that is
not hidden) is in the map, so the editor, the revisions, a new page, a patch preview and every Builder page never match.
Wiki 3 (Frappe 16, the site has the DocType `Wiki Document`): the published pages of the tree of a published space (a
Wiki Document that is not a group and not an external link); a group, a document outside a space and the editor never
match. The map holds the routes of every space; the hook looks only at the spaces of its configuration.
"""

import frappe

CACHE_KEY = "wiki_seo:route_map"  # not the key of the first release: its value had no `wiki3`
TTL = 600  # seconds: the bound of staleness after a change that fires no document event (SQL, a patch)


class RouteMap:
	"""`routes`: {"docs/slug": ("docs", "slug")}; `first`: {"docs": "slug"}, the first page of the sidebar of a space
	(Wiki 2 only: the target of the logo); `wiki3`: the site runs Wiki 3."""

	def __init__(self, routes: dict, first: dict, wiki3: bool = False):
		self.routes, self.first, self.wiki3 = routes, first, wiki3

	def page(self, path: str):
		"""(space, slug) of a request path, or None (`/Docs/Page` finds `docs/page`)."""
		route = path.strip("/")
		return self.routes.get(route) or self.routes.get(route.lower())

	def languages(self, slug: str, spaces: dict) -> list:
		"""The languages of the spaces (in the order of `spaces`, each once) that publish `slug` in their sidebar."""
		languages = []
		for space, language in spaces.items():
			if language not in languages and self.page(f"{space}/{slug}"):
				languages.append(language)
		return languages


def build() -> RouteMap:
	"""The map of the Wiki the site runs: Wiki 3 when it has the DocType `Wiki Document`, else Wiki 2."""
	if frappe.db.exists("DocType", "Wiki Document"):
		return build_wiki3()
	return build_wiki2()


def build_wiki3() -> RouteMap:
	"""Two queries: the published spaces and the published pages that belong to a space."""
	spaces = dict(
		frappe.get_all(
			"Wiki Space",
			filters={"is_published": 1},
			fields=["name", "route"],
			limit_page_length=0,
			as_list=True,
		)
	)
	documents = frappe.get_all(
		"Wiki Document",
		filters={"is_published": 1, "is_group": 0, "is_external_link": 0, "wiki_space": ("is", "set")},
		fields=["route", "wiki_space"],
		limit_page_length=0,
		as_list=True,
	)
	routes = {}
	for route, space_name in documents:
		space = (spaces.get(space_name) or "").strip("/")
		if not space or not route or not route.startswith(space + "/"):
			continue
		slug = route[len(space) + 1 :]
		if slug and "/" not in slug:
			routes[route] = (space, slug)
	return RouteMap(routes, {}, wiki3=True)


def build_wiki2() -> RouteMap:
	"""Two queries: the sidebars of the spaces (in their order) and the published pages."""
	sidebars = frappe.get_all(
		"Wiki Space",
		fields=[
			"route",
			"`tabWiki Group Item`.wiki_page",
			"`tabWiki Group Item`.hide_on_sidebar",
		],
		order_by="`tabWiki Group Item`.idx asc",
		limit_page_length=0,
		as_list=True,
	)
	published = dict(
		frappe.get_all(
			"Wiki Page",
			filters={"published": 1},
			fields=["name", "route"],
			limit_page_length=0,
			as_list=True,
		)
	)
	routes, first = {}, {}
	for space, page, hidden in sidebars:
		route = published.get(page)
		if not space or hidden or not route or not route.startswith(space + "/"):
			continue
		slug = route[len(space) + 1 :]
		if not slug or "/" in slug:
			continue
		routes[route] = (space, slug)
		first.setdefault(space, slug)
	return RouteMap(routes, first)


def get() -> RouteMap:
	"""The map from `frappe.cache`, built and stored for TTL seconds when it is not there."""
	cached = frappe.cache.get_value(CACHE_KEY)
	if cached is not None:
		return RouteMap(*cached)
	route_map = build()
	frappe.cache.set_value(
		CACHE_KEY, (route_map.routes, route_map.first, route_map.wiki3), expires_in_sec=TTL
	)
	return route_map


def clear(doc=None, method=None, *args, **kwargs):
	"""`doc_events` of Wiki Page, Wiki Document and Wiki Space: drop the map, the next request builds it again."""
	frappe.cache.delete_value(CACHE_KEY)
