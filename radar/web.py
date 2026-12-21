"""Network and presentation boundaries for untrusted feeds, pages and model text."""
import html
import ipaddress
import re
import socket
import urllib.request
from urllib.parse import urlsplit, quote, urlunsplit, urljoin


def clean(s):
    return " ".join(re.sub(r"<[^>]*>", " ", html.unescape(s)).split())


def safe(s):
    plain = html.escape(clean(s), quote=False).replace("@", "＠")
    return re.sub(r'([\\\[\]*_`|#])', r'\\\1', plain)


def valid(url):
    if not isinstance(url, str) or len(url) > 2500 or re.search(r'[\s<>\\\x00-\x1f]', url):
        return False
    try:
        parts = urlsplit(url)
        host = parts.hostname or ""
        return (parts.scheme == "https" and parts.username is None and parts.port in (None, 443)
                and "." in host and re.fullmatch(r"[A-Za-z0-9.-]+", host) is not None
                and not host.endswith((".local", ".internal", ".localhost"))
                and not re.fullmatch("[0-9.]+", host))
    except ValueError:
        return False


def normalized(url):
    if not valid(url):
        return ""
    parts = urlsplit(url)
    query = "&".join(s for s in parts.query.split("&")
                     if not s.lower().startswith(("utm_", "fbclid=", "gclid=", "mc_cid=", "mc_eid=")))
    return quote(urlunsplit(("https", parts.hostname, parts.path, query, "")), safe=":/?&=%+")


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args):
        return None


def get(url, limit=5000000):
    """Only fetch public HTTPS. Check every redirect target before requesting it."""
    opener = urllib.request.build_opener(NoRedirect)
    for _ in range(5):
        if not valid(url):
            raise ValueError("invalid address")
        host = urlsplit(url).hostname
        addresses = socket.getaddrinfo(host, 443, type=socket.SOCK_STREAM)
        if not addresses or any(not ipaddress.ip_address(r[4][0]).is_global for r in addresses):
            raise ValueError("non-public host")
        request = urllib.request.Request(quote(url, safe=":/?&=%+@!$'()*,;~"),
                                         headers={"User-Agent": "DesignHomeRadar/2.0"})
        try:
            with opener.open(request, timeout=18) as response:
                data = response.read(limit + 1)
                if len(data) > limit:
                    raise ValueError("oversize response")
                return data
        except urllib.error.HTTPError as error:
            if error.code not in (301, 302, 303, 307, 308) or not error.headers.get("Location"):
                raise
            url = urljoin(url, error.headers["Location"])
    raise ValueError("too many redirects")
