"""Read a single public homepage, without executing scripts or loading assets."""

import ipaddress
import os
import re
import socket
import ssl
import time
from urllib.parse import urljoin, urlsplit

import urllib3
from bs4 import BeautifulSoup

SOCIAL = (
    "facebook.com",
    "instagram.com",
    "tiktok.com",
    "linkedin.com",
    "youtube.com",
    "x.com",
    "twitter.com",
    "fb.com",
    "wa.me",
)
PLATFORMS = SOCIAL + (
    "google.com",
    "goo.gl",
    "maps.app.goo.gl",
    "tripadvisor.com",
    "yelp.com",
    "linktr.ee",
    "booking.com",
    "foodmandu.com",
    "doordash.com",
)
LIMIT = 2_000_000


def host(url):
    try:
        return (urlsplit(url).hostname or "").lower().removeprefix("www.").rstrip(".")
    except (ValueError, TypeError, AttributeError):
        return ""


def domain_in(url, domains):
    name = host(url)
    return any(name == d or name.endswith("." + d) for d in domains)


def clean_url(url):
    if (
        not isinstance(url, str)
        or len(url) > 2048
        or re.search(r"[\s\\\x00-\x1f]", url)
    ):
        return ""
    try:
        p = urlsplit(url)
        if (
            p.scheme not in ("http", "https")
            or p.username is not None
            or not p.hostname
        ):
            return ""
        if p.port is not None and p.port != (443 if p.scheme == "https" else 80):
            return ""
        name = p.hostname.encode("idna").decode().lower().rstrip(".")
        if (
            not re.fullmatch(r"[a-z0-9.-]+", name)
            or "." not in name
            or name.endswith((".local", ".internal", ".localhost", ".home.arpa"))
        ):
            return ""
        # Only DNS names, including on deployments with a trusted forward proxy.
        if not re.search(r"\.[a-z]{2,}$", name):
            return ""
        return p._replace(netloc=name, fragment="").geturl()
    except (UnicodeError, ValueError):
        return ""


def connection(url):
    p = urlsplit(url)
    secure = p.scheme == "https"
    port = 443 if secure else 80
    # Managed environments with no local DNS can delegate address checks to
    # an explicitly trusted, public-only proxy. Never implicitly opt in.
    proxy = os.getenv("FIELDNOTE_PUBLIC_PROXY")
    if proxy:
        return urllib3.ProxyManager(
            proxy, ssl_context=ssl.create_default_context()
        ), url
    records = socket.getaddrinfo(p.hostname, port, type=socket.SOCK_STREAM)
    ips = [ipaddress.ip_address(record[4][0]) for record in records]
    if not ips or any(
        not ip.is_global or ip.is_multicast or ip.is_reserved or ip.is_loopback
        for ip in ips
    ):
        raise ValueError("Non-public address")
    ip = str(min(ips, key=lambda i: i.version))
    # Pin the checked address while preserving the requested SNI and certificate name.
    if secure:
        pool = urllib3.HTTPSConnectionPool(
            ip,
            port,
            server_hostname=p.hostname,
            assert_hostname=p.hostname,
            ssl_context=ssl.create_default_context(),
        )
    else:
        pool = urllib3.HTTPConnectionPool(ip, port)
    return pool, (p.path or "/") + ("?" + p.query if p.query else "")


def fetch(url):
    deadline = time.monotonic() + 15
    for _ in range(5):
        url = clean_url(url)
        if not url or domain_in(url, PLATFORMS) or time.monotonic() > deadline:
            raise ValueError("Invalid destination or timeout")
        pool, path = connection(url)
        try:
            with pool.urlopen(
                "GET",
                path,
                headers={
                    "Host": urlsplit(url).hostname,
                    "User-Agent": "Fieldnote/1.0 (single-page business assessment)",
                    "Accept": "text/html,application/xhtml+xml",
                    "Accept-Encoding": "identity",
                },
                timeout=urllib3.Timeout(total=7, connect=4),
                retries=False,
                redirect=False,
                preload_content=False,
            ) as response:
                if response.status in (
                    301,
                    302,
                    303,
                    307,
                    308,
                ) and response.headers.get("Location"):
                    url = urljoin(url, response.headers["Location"])
                    continue
                if (
                    response.status != 200
                    or "html" not in response.headers.get("Content-Type", "").lower()
                ):
                    raise ValueError("Homepage unavailable")
                if response.headers.get("Content-Encoding", "identity") != "identity":
                    raise ValueError("Unexpected compression")
                body = bytearray()
                for chunk in response.stream(32768, decode_content=False):
                    body.extend(chunk)
                    if len(body) > LIMIT or time.monotonic() > deadline:
                        raise ValueError("Page too large or slow")
                return url, bytes(body)
        finally:
            if hasattr(pool, "clear"):
                pool.clear()
            else:
                pool.close()
    raise ValueError("Too many redirects")


def inspect_html(url, body):
    soup = BeautifulSoup(body, "html.parser")
    title = soup.title.get_text(strip=True)[:180] if soup.title else ""
    if re.search(
        r"just a moment|access denied|captcha|attention required|verify you are human",
        title,
        re.IGNORECASE,
    ):
        raise ValueError("Challenge page")
    meta = {
        str(tag.get("name", "")).lower(): tag.get("content", "").strip()
        for tag in soup.find_all("meta")
    }
    social, contact = [], []
    action = False
    for a in soup.find_all("a", href=True):
        raw = a["href"].strip()
        if raw.lower().startswith(("mailto:", "tel:")):
            contact.append(raw.split(":", 1)[1].split("?")[0][:120])
            action = True
        try:
            link = clean_url(urljoin(url, raw))
        except ValueError:
            continue
        if domain_in(link, SOCIAL) and not re.search(
            r"/(share|sharer|intent|login)", link
        ):
            social.append(link)
        if (
            raw
            and raw != "#"
            and re.search(
                r"\b(contact|book|order|call|reserve|quote|enquire|shop|whatsapp)\b",
                a.get_text(" ", strip=True),
                re.IGNORECASE,
            )
        ):
            action = True
    images = soup.find_all("img")
    missing = sum(not img.has_attr("alt") for img in images)
    sparse = len(soup.get_text(" ", strip=True)) < 75
    checks = {
        "Secure HTTPS": url.startswith("https://"),
        "Page title": bool(title),
        "Mobile viewport": "width=device-width"
        in meta.get("viewport", "").replace(" ", "").lower(),
        "Search description": bool(meta.get("description")),
        "Main heading": bool(
            soup.find("h1", string=True)
            or any(h.get_text(strip=True) for h in soup.find_all("h1"))
        ),
        "Contact or order action": action or bool(soup.find("form")),
        "Image alt attributes": missing == 0 if images else None,
    }
    if sparse:
        checks = {k: v if v or k == "Secure HTTPS" else None for k, v in checks.items()}
    return {
        "url": url,
        "title": title,
        "checks": checks,
        "sparse": sparse,
        "images": len(images),
        "missing": missing,
        "social": list(dict.fromkeys(social))[:10],
        "contacts": list(dict.fromkeys(contact))[:6],
    }


def inspect_site(url):
    try:
        return inspect_html(*fetch(url))
    except (
        ValueError,
        OSError,
        urllib3.exceptions.HTTPError,
        UnicodeError,
        RecursionError,
    ):
        return {
            "error": "Could not verify the homepage. Open it manually to check access, redirects or script-rendered content."
        }
