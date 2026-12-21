from .pdf_scraper import discover_pdf_links, scrape_pdf_urls
from .website_scraper import extract_visible_text_from_html, scrape_source_pages
from .api_scraper import fetch_json_api
from .sitemap_scraper import parse_sitemap_xml, fetch_sitemap_urls

__all__ = [
    "discover_pdf_links",
    "scrape_pdf_urls",
    "extract_visible_text_from_html",
    "scrape_source_pages",
    "fetch_json_api",
    "parse_sitemap_xml",
    "fetch_sitemap_urls",
]
