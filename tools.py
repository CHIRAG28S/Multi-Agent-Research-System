import re
from urllib.parse import urlsplit

import requests
from bs4 import BeautifulSoup
from langchain.tools import tool
from nimble_python import Nimble
from rich import print
from rate_limiter import run_with_retry
from app_settings import get_setting


nimble = Nimble(
    api_key=get_setting("NIMBLE_API_KEY"),
    base_url="https://sdk.nimbleway.com",
)
MAX_SOURCES_PER_RESEARCH = 3


@tool
def web_search(query: str) -> str:
    """Search the web for recent and reliable information on a topic. Returns titles, URLs, and snippets."""
    try:
        result = run_with_retry(
            lambda: nimble.search(
                query=query,
                focus="general",
                search_depth="standard",
                max_results=5,
            ),
            operation_name="Web search",
        )
    except Exception as error:
        print(f"Web search failed: {error}")
        raise RuntimeError("Search is temporarily unavailable.") from None

    out = []
    for item in result.results:
        snippet = getattr(item, "description", "") or getattr(item, "content", "")
        out.append(
            f"Title: {item.title}\nURL: {item.url}\nSnippet: {str(snippet)[:300]}\n"
        )

    return "\n----\n".join(out)


@tool
def scrape_url(url: str) -> str:
    """Scrape and return clean text content from a given URL for deeper reading."""
    return _scrape_url(url)


def _scrape_url(url: str) -> str:
    try:
        def fetch():
            response = requests.get(
                url,
                timeout=8,
                headers={"User-Agent": "Mozilla/5.0"},
            )
            response.raise_for_status()
            return response

        resp = run_with_retry(
            fetch,
            operation_name="URL scrape",
        )
        soup = BeautifulSoup(resp.text, "html.parser")
        for tag in soup(["script", "style", "nav", "footer"]):
            tag.decompose()
        return soup.get_text(separator=" ", strip=True)[:3000]
    except Exception as e:
        print(f"Source retrieval failed: {e}")
        return "Could not retrieve this source right now."


@tool
def scrape_sources(search_results: str) -> str:
    """Scrape up to three distinct HTTP(S) source URLs from search results."""
    sources = []
    seen_urls = set()

    for result in search_results.split("----"):
        title_match = re.search(r"Title:\s*(.+)", result)
        title = title_match.group(1).strip() if title_match else ""
        urls = re.findall(r"https?://[^\s<>\"]+", result)

        for raw_url in urls:
            url = raw_url.rstrip(".,;:!?)]}")
            try:
                parsed_url = urlsplit(url)
            except ValueError:
                continue
            if (
                url in seen_urls
                or parsed_url.scheme not in ("http", "https")
                or not parsed_url.netloc
            ):
                continue

            seen_urls.add(url)
            sources.append((title, url))
            if len(sources) == MAX_SOURCES_PER_RESEARCH:
                break

        if len(sources) == MAX_SOURCES_PER_RESEARCH:
            break

    if not sources:
        return "No source URLs were found in the search results."

    scraped_sources = []
    for index, (title, url) in enumerate(sources, start=1):
        try:
            content = _scrape_url(url)
        except Exception as error:
            print(f"Source retrieval failed for {url}: {error}")
            content = "Could not retrieve this source right now."

        title_line = f"\nTitle: {title}" if title else ""
        scraped_sources.append(
            f"Source [{index}]{title_line}\nURL: {url}\nContent:\n{content}"
        )

    return "\n\n".join(scraped_sources)

