"""Bounded, read-only checks of public business pages."""

import ipaddress
import json
import os
import re
import socket
import ssl
import time
from urllib.parse import urljoin, urlsplit

import urllib3
from bs4 import BeautifulSoup
from protego import Protego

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


class Unavailable(ValueError):
    """A safe, reportable reason for skipping a page."""


AGENT = "Fieldnote"
FAILURES = (ValueError, OSError, urllib3.exceptions.HTTPError, RecursionError)


def request(url, deadline, robots=False):
    pool, path = connection(url)
    try:
        with pool.urlopen(
            "GET", path,
            headers={
                "Host": urlsplit(url).hostname,
                "User-Agent": "Fieldnote/2.0 (public business website audit)",
                "Accept": "text/plain,*/*;q=0.1" if robots else "text/html,application/xhtml+xml",
                "Accept-Encoding": "identity",
            },
            timeout=urllib3.Timeout(total=7, connect=4),
            retries=False, redirect=False, preload_content=False,
        ) as response:
            status = response.status
            if status != 200:
                return status, response.headers.get("Location", ""), b""
            content = response.headers.get("Content-Type", "").lower()
            if not robots and "html" not in content:
                raise Unavailable("Non-HTML response")
            if response.headers.get("Content-Encoding", "identity").lower() != "identity":
                raise Unavailable("Unsupported compression")
            body = bytearray()
            for chunk in response.stream(32768, decode_content=False):
                body.extend(chunk)
                if len(body) > (512_000 if robots else LIMIT) or time.monotonic() > deadline:
                    raise Unavailable("Size or time limit reached")
            return status, "", bytes(body)
    finally:
        if hasattr(pool, "clear"):
            pool.clear()
        else:
            pool.close()


class Crawl:
    def __init__(self):
        self.deadline = time.monotonic() + 32
        self.rules = {}
        self.next_request = 0
        self.remaining = 12

    def get(self, url, robots=False, delay=1):
        start = max(self.next_request, time.monotonic())
        if start >= self.deadline or not self.remaining:
            raise Unavailable("Scan limit reached")
        time.sleep(max(0, start - time.monotonic()))
        self.remaining -= 1
        self.next_request = time.monotonic() + max(1, delay)
        return request(url, self.deadline, robots)

    def policy(self, origin):
        if origin not in self.rules:
            url = origin + "/robots.txt"
            for _ in range(5):
                status, location, body = self.get(url, robots=True)
                if status in (404, 410, 200):
                    self.rules[origin] = Protego.parse(body.decode("utf-8-sig", "replace"))
                    break
                if status in (301, 302, 303, 307, 308) and location:
                    url = clean_url(urljoin(url, location))
                    if url and host(url) == host(origin):
                        continue
                raise Unavailable(f"Cannot verify robots.txt (HTTP {status})")
            else:
                raise Unavailable("Too many robots.txt redirects")
        return self.rules[origin]

    def page(self, url, restrict_to=None):
        for _ in range(5):
            url = clean_url(url)
            if not url or domain_in(url, PLATFORMS) or (restrict_to and host(url) != restrict_to):
                raise Unavailable("Redirect outside scan scope")
            parts = urlsplit(url)
            rules = self.policy(f"{parts.scheme}://{parts.netloc}")
            if not rules.can_fetch(url, AGENT):
                raise Unavailable("Disallowed by robots.txt")
            delay = rules.crawl_delay(AGENT) or 1
            status, location, body = self.get(url, delay=delay)
            if status in (301, 302, 303, 307, 308) and location:
                url = urljoin(url, location)
                continue
            if status != 200:
                raise Unavailable(f"HTTP {status}")
            return inspect_html(url, body)
        raise Unavailable("Too many redirects")


# Visit at most one page per intent, in priority order. Never submit a form.
INTENTS = {
    "Contact": r"contact|locations?|find us|directions|reach us",
    "Booking": r"book(?:ing)?|reservations?|reserve|appointments?|enquir(?:y|e)|quote",
    "Offer": r"menu|services|products|shop|pricing|packages",
    "About": r"about|hours|visit us",
}


def business_data(soup):
    for script in soup.select('script[type="application/ld+json"]')[:20]:
        try:
            data = json.loads(script.string or "")
        except (ValueError, RecursionError):
            continue
        items = data if isinstance(data, list) else [data]
        for item in items:
            if not isinstance(item, dict):
                continue
            graph = item.get("@graph")
            for node in (graph if isinstance(graph, list) else [item]):
                if isinstance(node, dict) and node.get("@type") and any(
                    node.get(k) for k in ("telephone", "address", "openingHours",
                                          "openingHoursSpecification", "sameAs")
                ):
                    yield node


def inspect_html(url, body):
    soup = BeautifulSoup(body, "html.parser")
    title = soup.title.get_text(strip=True)[:180] if soup.title else ""
    if re.search(
        r"just a moment|access denied|captcha|attention required|verify you are human",
        title,
        re.IGNORECASE,
    ):
        raise Unavailable("Access challenge")
    meta = {
        str(tag.get("name", "")).lower(): tag.get("content", "").strip()
        for tag in soup.find_all("meta")
    }
    social, contact, links = [], [], {}
    action = directions = offer = False
    for a in soup.find_all("a", href=True):
        raw = a["href"].strip()
        if raw.lower().startswith(("mailto:", "tel:")):
            value = raw.split(":", 1)[1].split("?")[0][:120]
            if value:
                contact.append(value)
                action = True
            continue
        if not raw or raw.startswith("#"):
            continue
        try:
            link = clean_url(urljoin(url, raw))
        except ValueError:
            continue
        if not link:
            continue
        if domain_in(link, SOCIAL) and not re.search(
            r"/(share|sharer|intent|login)", link
        ):
            social.append(link)
        if domain_in(link, ("maps.app.goo.gl", "maps.google.com", "maps.apple.com")) or (
            domain_in(link, ("google.com", "goo.gl")) and urlsplit(link).path.startswith("/maps")
        ):
            directions = True
        if domain_in(link, ("wa.me", "whatsapp.com")):
            action = True
        parts = urlsplit(link)
        label = a.get_text(" ", strip=True)[:100] + " " + parts.path.rsplit("/", 2)[-1]
        for intent, pattern in INTENTS.items():
            if not re.search(r"\b(" + pattern + r")\b", label, re.I):
                continue
            action |= intent in ("Contact", "Booking") or bool(re.search(r"\bshop\b", label, re.I))
            offer |= intent == "Offer"
            if (
                host(link) == host(url) and link.rstrip("/") != url.rstrip("/")
                and not parts.query and not re.search(
                    r"\b(logout|delete|remove|cancel|cart|checkout|unsubscribe|admin)\b|\.(pdf|jpg|png|zip)$",
                    parts.path, re.I
                )
            ):
                links.setdefault(intent, link)
            break
        if re.search(r"\b(order|call|whatsapp)\b", label, re.I):
            action = True

    text = soup.get_text(" ", strip=True)
    address = bool(soup.find("address") or soup.find(itemprop="address"))
    hours = bool(soup.find(itemprop="openingHours") or re.search(
        r"\b(opening|working|business|store) hours\b|\bopen (daily|24 hours)\b", text, re.I
    ))
    structured = False
    for node in business_data(soup):
        structured = True
        address |= bool(node.get("address"))
        hours |= bool(node.get("openingHours") or node.get("openingHoursSpecification"))
        phone = node.get("telephone")
        if isinstance(phone, str) and phone.strip():
            contact.append(phone.strip()[:120])
        profiles = node.get("sameAs", [])
        for value in profiles if isinstance(profiles, list) else [profiles]:
            profile = clean_url(value)
            if domain_in(profile, SOCIAL):
                social.append(profile)

    images = soup.find_all("img")
    missing = sum(not img.has_attr("alt") for img in images)
    sparse = len(text) < 75
    checks = {
        "Secure HTTPS": url.startswith("https://"),
        "Page title": bool(title),
        "Mobile viewport": "width=device-width"
        in meta.get("viewport", "").replace(" ", "").lower(),
        "Search description": bool(meta.get("description")),
        "Main heading": any(h.get_text(strip=True) for h in soup.find_all("h1")),
        "Contact or order action": action or bool(soup.select_one("form textarea, form input[type=email], form input[type=tel]")),
        "Image alt attributes": missing == 0 if images else None,
        "Canonical link": bool(soup.select_one('link[rel~=canonical][href]')),
        "Social preview image": bool(soup.select_one('meta[property="og:image"][content]')),
    }
    signals = {
        "Phone or email": bool(contact),
        "Address or directions": address or directions,
        "Opening hours": hours,
        "Menu, services or shop link": offer,
        "Linked social channels": bool(social),
        "Business details in JSON-LD": structured,
    }
    if sparse:
        checks = {k: v if v or k == "Secure HTTPS" else None for k, v in checks.items()}
    return {
        "url": url,
        "title": title,
        "checks": checks,
        "signals": signals,
        "links": links,
        "sparse": sparse,
        "images": len(images),
        "missing": missing,
        "social": list(dict.fromkeys(social))[:10],
        "contacts": list(dict.fromkeys(contact))[:6],
    }


def inspect_site(url):
    crawl = Crawl()
    try:
        home = crawl.page(url)
    except FAILURES as exc:
        reason = str(exc) if isinstance(exc, Unavailable) else "Network or page error"
        return {"error": f"Could not read the website. {reason}."}

    pages = [{"label": "Start page", "url": home["url"], "sparse": home["sparse"]}]
    signals = home.pop("signals")
    sources = {key: home["url"] for key, value in signals.items() if value}
    links = home.pop("links")
    seen = {home["url"], url}
    for label in INTENTS:
        link = links.get(label)
        if not link or link in seen or len(pages) >= 4:
            continue
        seen.add(link)
        try:
            page = crawl.page(link, restrict_to=host(home["url"]))
        except FAILURES as exc:
            reason = str(exc) if isinstance(exc, Unavailable) else "Network or page error"
            pages.append({"label": label, "url": link, "error": reason})
            if reason in ("HTTP 429", "HTTP 503", "Access challenge", "Scan limit reached"):
                break
            continue
        seen.add(page["url"])
        pages.append({"label": label, "url": page["url"], "sparse": page["sparse"]})
        for key, found in page["signals"].items():
            if found:
                sources.setdefault(key, page["url"])
        for field in ("contacts", "social"):
            home[field] = list(dict.fromkeys(home[field] + page[field]))[:12]

    partial = any(p.get("error") or p.get("sparse") for p in pages)
    home["signals"] = {key: True if key in sources else None if partial else False for key in signals}
    home["sources"] = sources
    home["pages"] = pages
    return home
