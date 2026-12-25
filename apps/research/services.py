import ipaddress
import http.client
import json
import socket
import ssl
from html.parser import HTMLParser
from urllib import error, parse, request
from urllib.robotparser import RobotFileParser
from urllib.parse import urlsplit

from django.conf import settings
from django.core.exceptions import ValidationError


class _TextExtractor(HTMLParser):
    def __init__(self):
        super().__init__()
        self.parts = []
        self.ignored_depth = 0

    def handle_starttag(self, tag, attrs):
        if tag in {"script", "style", "noscript"}:
            self.ignored_depth += 1

    def handle_endtag(self, tag):
        if tag in {"script", "style", "noscript"} and self.ignored_depth:
            self.ignored_depth -= 1

    def handle_data(self, data):
        value = data.strip()
        if value and not self.ignored_depth:
            self.parts.append(value)


def extract_text(content):
    parser = _TextExtractor()
    parser.feed(content)
    return " ".join(parser.parts)[:12000]


def validate_public_https_url(url):
    parsed = urlsplit(url)
    if parsed.scheme != "https" or not parsed.hostname or parsed.username or parsed.password or parsed.fragment or parsed.port not in (None, 443):
        raise ValidationError("Only public HTTPS URLs without credentials or fragments are allowed.")
    if parsed.hostname.lower() == "localhost":
        raise ValidationError("Local addresses are not allowed.")
    try:
        records = socket.getaddrinfo(parsed.hostname, parsed.port or 443, type=socket.SOCK_STREAM)
    except socket.gaierror as exc:
        raise ValidationError("The source host could not be resolved.") from exc
    addresses = {record[4][0] for record in records}
    if not addresses or any(not ipaddress.ip_address(address).is_global for address in addresses):
        raise ValidationError("Only public source addresses are allowed.")
    return url


class _PinnedHTTPSConnection(http.client.HTTPSConnection):
    def __init__(self, hostname, address, timeout):
        super().__init__(hostname, timeout=timeout)
        self.address = address

    def connect(self):
        sock = socket.create_connection((self.address, self.port), self.timeout)
        self.sock = self._context.wrap_socket(sock, server_hostname=self.host)


def _fetch(url, max_bytes):
    validate_public_https_url(url)
    parsed = urlsplit(url)
    addresses = {record[4][0] for record in socket.getaddrinfo(parsed.hostname, parsed.port or 443, type=socket.SOCK_STREAM)}
    if not addresses or any(not ipaddress.ip_address(address).is_global for address in addresses):
        raise ValidationError("Source address changed to a non-public destination.")
    address = sorted(addresses)[0]
    connection = _PinnedHTTPSConnection(parsed.hostname, address, settings.RESEARCH_TIMEOUT_SECONDS)
    path = parsed.path or "/"
    if parsed.query:
        path += "?" + parsed.query
    try:
        connection.request("GET", path, headers={"User-Agent": "FinovaResearch/1.0", "Accept": "text/html,text/plain"})
        response = connection.getresponse()
        if response.status >= 300:
            raise ValidationError("Redirects and unsuccessful source responses are not accepted.")
        content_type = response.getheader("Content-Type", "").split(";", 1)[0].lower()
        if content_type not in {"text/html", "text/plain"}:
            raise ValidationError("Source content type is not supported.")
        body = response.read(max_bytes + 1)
        if len(body) > max_bytes:
            raise ValidationError("Source content exceeds the size limit.")
        return body.decode("utf-8", errors="replace")
    except (OSError, ssl.SSLError, http.client.HTTPException) as exc:
        raise ValidationError("Source could not be fetched safely.") from exc
    finally:
        connection.close()


def fetch_public_page(url):
    parsed = urlsplit(validate_public_https_url(url))
    robots_url = f"https://{parsed.hostname}/robots.txt"
    robots = RobotFileParser()
    robots.set_url(robots_url)
    try:
        robots.parse(_fetch(robots_url, 100_000).splitlines())
    except ValidationError:
        raise ValidationError("Robots policy could not be verified.")
    if not robots.can_fetch("FinovaResearch/1.0", url):
        raise ValidationError("Source robots policy does not allow retrieval.")
    return _fetch(url, settings.RESEARCH_MAX_BYTES)


def parse_brave_results(payload):
    try:
        items = payload["web"]["results"]
    except (KeyError, TypeError) as exc:
        raise ValidationError("Search provider returned an invalid response.") from exc
    if not isinstance(items, list):
        raise ValidationError("Search provider returned an invalid response.")
    results = []
    for item in items[:10]:
        if not isinstance(item, dict) or not all(isinstance(item.get(key), str) for key in ("title", "url", "description")):
            raise ValidationError("Search provider returned an invalid result.")
        results.append({"title": item["title"][:300], "url": item["url"][:1000], "snippet": item["description"][:4000]})
    return results


def _parse_results(payload, snippet_key):
    items = payload.get("results") if isinstance(payload, dict) else None
    if not isinstance(items, list):
        raise ValidationError("Search provider returned an invalid response.")
    results = []
    for item in items[:10]:
        if not isinstance(item, dict) or not all(isinstance(item.get(key), str) for key in ("title", "url", snippet_key)):
            raise ValidationError("Search provider returned an invalid result.")
        results.append({"title": item["title"][:300], "url": item["url"][:1000], "snippet": item[snippet_key][:4000]})
    return results


def parse_tavily_results(payload):
    return _parse_results(payload, "content")


def parse_searxng_results(payload):
    return _parse_results(payload, "content")


def search_brave(query):
    if not settings.BRAVE_SEARCH_API_KEY:
        raise RuntimeError("Brave Search is not configured.")
    url = "https://api.search.brave.com/res/v1/web/search?" + parse.urlencode({"q": query[:300], "count": 10})
    call = request.Request(url, headers={"Accept": "application/json", "X-Subscription-Token": settings.BRAVE_SEARCH_API_KEY})
    try:
        with request.urlopen(call, timeout=settings.RESEARCH_TIMEOUT_SECONDS) as response:  # nosec B310 - fixed Brave host
            payload = json.loads(response.read(settings.RESEARCH_MAX_BYTES + 1))
    except (error.URLError, TimeoutError, json.JSONDecodeError) as exc:
        raise RuntimeError("Search provider is unavailable.") from exc
    return parse_brave_results(payload)


def search_tavily(query):
    if not settings.TAVILY_API_KEY:
        raise RuntimeError("Tavily Search is not configured.")
    body = json.dumps({"query": query[:300], "search_depth": "basic", "max_results": 10, "include_answer": False, "include_raw_content": False}).encode()
    call = request.Request(
        "https://api.tavily.com/search",
        data=body,
        headers={"Authorization": f"Bearer {settings.TAVILY_API_KEY}", "Content-Type": "application/json"},
        method="POST",
    )
    try:
        with request.urlopen(call, timeout=settings.RESEARCH_TIMEOUT_SECONDS) as response:  # nosec B310 - fixed Tavily host
            payload = json.loads(response.read(settings.RESEARCH_MAX_BYTES + 1))
    except (error.URLError, TimeoutError, json.JSONDecodeError) as exc:
        raise RuntimeError("Search provider is unavailable.") from exc
    return parse_tavily_results(payload)


def search_searxng(query):
    if not settings.SEARXNG_BASE_URL:
        raise RuntimeError("SearXNG is not configured.")
    base_url = settings.SEARXNG_BASE_URL.rstrip("/")
    url = base_url + "/search?" + parse.urlencode({"q": query[:300], "format": "json", "safesearch": 1})
    call = request.Request(url, headers={"Accept": "application/json"})
    try:
        with request.urlopen(call, timeout=settings.RESEARCH_TIMEOUT_SECONDS) as response:  # nosec B310 - operator-configured endpoint
            payload = json.loads(response.read(settings.RESEARCH_MAX_BYTES + 1))
    except (error.URLError, TimeoutError, json.JSONDecodeError) as exc:
        raise RuntimeError("Search provider is unavailable.") from exc
    return parse_searxng_results(payload)


def search_web(query):
    provider = settings.RESEARCH_SEARCH_PROVIDER.upper()
    if provider == "TAVILY":
        return search_tavily(query)
    if provider == "SEARXNG":
        return search_searxng(query)
    if provider == "BRAVE":
        return search_brave(query)
    raise RuntimeError(f"Unsupported research search provider: {provider}.")

