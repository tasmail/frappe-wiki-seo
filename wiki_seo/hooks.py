app_name = "wiki_seo"
app_title = "Wiki SEO"
app_publisher = "FOSS-On-Line"
app_description = "Server-side SEO for Frappe Wiki pages: lang, hreflang, title suffix and X-Robots-Tag through request hooks"
app_email = "foss@foss.ua"
app_license = "mit"
required_apps = ["frappe"]

# Wiki 3 only: a page of a configured space is rendered in the language of the space.
before_request = ["wiki_seo.hook.before_request"]
after_request = ["wiki_seo.hook.after_request"]

# A change of a page or a space drops the route map; the next request builds it again.
doc_events = {
	"Wiki Page": {
		"on_update": "wiki_seo.routes.clear",
		"on_trash": "wiki_seo.routes.clear",
		"after_rename": "wiki_seo.routes.clear",
	},
	"Wiki Document": {  # Wiki 3
		"on_update": "wiki_seo.routes.clear",
		"on_trash": "wiki_seo.routes.clear",
		"after_rename": "wiki_seo.routes.clear",
	},
	"Wiki Space": {
		"on_update": "wiki_seo.routes.clear",
		"on_trash": "wiki_seo.routes.clear",
	},
}
