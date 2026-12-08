import json
import time
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional
from urllib.parse import urljoin, urlparse
from urllib.robotparser import RobotFileParser

import httpx
from bs4 import BeautifulSoup

from app.config import get_settings


class WebResearchClient:
    """
    Ethical Web Search & Web Scraping service:
    - Checks robots.txt via urllib.robotparser before scraping
    - Enforces per-domain rate limiting
    - Follows pagination links (rel=next / page links) up to max_pages
    - Extracts visible text + embedded JSON-LD / Next.js __NEXT_DATA__ script blocks
    - Records URL, published date, HTTP status, and UTC retrieval timestamp
    """

    def __init__(self) -> None:
        self.settings = get_settings()
        self._domain_last_request: Dict[str, float] = {}
        self._robots_cache: Dict[str, Optional[RobotFileParser]] = {}

    def _rate_limit(self, domain: str) -> None:
        min_interval = 1.0 / max(0.1, float(self.settings.web_rate_limit_rps))
        now = time.monotonic()
        last = self._domain_last_request.get(domain)
        if last is not None and (now - last) < min_interval:
            time.sleep(min_interval - (now - last))
        self._domain_last_request[domain] = time.monotonic()

    def is_allowed_by_robots(self, url: str) -> bool:
        parsed = urlparse(url)
        if parsed.hostname in ("127.0.0.1", "localhost"):
            # Still check robots.txt if served locally; allow if 404
            pass
        base = f"{parsed.scheme}://{parsed.netloc}"
        if base not in self._robots_cache:
            rp = RobotFileParser()
            robots_url = f"{base}/robots.txt"
            try:
                with httpx.Client(timeout=4.0, follow_redirects=True) as client:
                    resp = client.get(robots_url, headers={"User-Agent": self.settings.web_user_agent})
                if resp.status_code == 200:
                    rp.parse(resp.text.splitlines())
                    self._robots_cache[base] = rp
                else:
                    self._robots_cache[base] = None
            except Exception:
                self._robots_cache[base] = None

        cached = self._robots_cache.get(base)
        if cached is None:
            return True
        return cached.can_fetch(self.settings.web_user_agent, url)

    def search_web(self, query: str, max_results: int = 5) -> List[Dict[str, Any]]:
        """
        Real web search using DuckDuckGo HTML endpoint (falls back gracefully if offline/unreachable).
        """
        results: List[Dict[str, Any]] = []
        headers = {"User-Agent": self.settings.web_user_agent}
        try:
            self._rate_limit("html.duckduckgo.com")
            with httpx.Client(timeout=float(self.settings.web_timeout_seconds), follow_redirects=True) as client:
                resp = client.get("https://html.duckduckgo.com/html/", params={"q": query}, headers=headers)
            if resp.status_code == 200:
                soup = BeautifulSoup(resp.text, "lxml")
                for a in soup.select(".result__a")[:max_results]:
                    href = a.get("href", "")
                    title = a.get_text(" ", strip=True)
                    if href.startswith("http"):
                        results.append(
                            {
                                "query": query,
                                "url": href,
                                "title": title,
                                "retrieved_at": datetime.now(timezone.utc).isoformat(),
                            }
                        )
        except Exception as exc:
            results.append(
                {
                    "query": query,
                    "url": "",
                    "title": f"Search unreachable ({type(exc).__name__}): offline or network restricted",
                    "error": str(exc),
                    "retrieved_at": datetime.now(timezone.utc).isoformat(),
                }
            )
        return results

    def scrape_url(self, url: str, max_pages: int = 2) -> Dict[str, Any]:
        visited: List[str] = []
        pages_data: List[Dict[str, Any]] = []
        next_url: Optional[str] = url
        blocked = False

        while next_url and len(visited) < max_pages:
            if next_url in visited:
                break
            visited.append(next_url)

            if not self.is_allowed_by_robots(next_url):
                blocked = True
                pages_data.append(
                    {
                        "url": next_url,
                        "robots_allowed": False,
                        "http_status": 403,
                        "title": "Blocked by robots.txt",
                        "text": "",
                        "published_date": None,
                        "retrieved_at": datetime.now(timezone.utc).isoformat(),
                    }
                )
                break

            parsed = urlparse(next_url)
            self._rate_limit(parsed.netloc)
            try:
                with httpx.Client(timeout=float(self.settings.web_timeout_seconds), follow_redirects=True) as client:
                    resp = client.get(next_url, headers={"User-Agent": self.settings.web_user_agent})
                soup = BeautifulSoup(resp.text, "lxml")
                title = soup.title.get_text(" ", strip=True) if soup.title else next_url

                # Extract publication date metadata if present
                pub_date = None
                for meta_sel in ["meta[property='article:published_time']", "meta[name='date']", "time[datetime]"]:
                    tag = soup.select_one(meta_sel)
                    if tag:
                        pub_date = tag.get("content") or tag.get("datetime") or tag.get_text(strip=True)
                        break

                # Extract JSON-LD / JS embedded structured blocks before stripping script tags
                structured_snippets: List[str] = []
                for sc in soup.select("script[type='application/ld+json'], script#__NEXT_DATA__"):
                    raw_js = sc.get_text(strip=True)
                    if raw_js:
                        try:
                            parsed_js = json.loads(raw_js)
                            structured_snippets.append(json.dumps(parsed_js)[:1500])
                        except Exception:
                            structured_snippets.append(raw_js[:800])

                for tag in soup(["script", "style", "noscript", "svg"]):
                    tag.decompose()
                visible_text = "\n".join(ln.strip() for ln in soup.get_text("\n").splitlines() if ln.strip())
                if structured_snippets:
                    visible_text += "\n[JS_STRUCTURED_DATA]\n" + "\n".join(structured_snippets)

                pages_data.append(
                    {
                        "url": next_url,
                        "robots_allowed": True,
                        "http_status": resp.status_code,
                        "title": title,
                        "text": visible_text[:15000],
                        "published_date": pub_date,
                        "retrieved_at": datetime.now(timezone.utc).isoformat(),
                    }
                )

                # Discover pagination link
                next_link = soup.select_one("a[rel='next'], a.next, li.next a")
                if next_link and next_link.get("href"):
                    next_url = urljoin(next_url, next_link["href"])
                else:
                    next_url = None
            except Exception as exc:
                pages_data.append(
                    {
                        "url": next_url,
                        "robots_allowed": True,
                        "http_status": 0,
                        "title": f"Scrape failed: {type(exc).__name__}",
                        "text": f"Error retrieving {next_url}: {exc}",
                        "published_date": None,
                        "retrieved_at": datetime.now(timezone.utc).isoformat(),
                    }
                )
                break

        return {
            "root_url": url,
            "blocked_by_robots": blocked,
            "pages": pages_data,
        }
