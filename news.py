import ipaddress
import re
import socket
from datetime import datetime, timezone
from email.utils import parsedate_to_datetime
from html.parser import HTMLParser
from urllib.parse import urljoin, urlsplit, urlunsplit
from xml.etree import ElementTree

import certifi
import urllib3


MAX_BYTES = 1024 * 1024
MAX_ITEMS = 20
FEED_TYPES = {"application/rss+xml", "application/atom+xml"}


class NewsError(ValueError):
    pass


def news_url(url):
    if not isinstance(url, str) or len(url) > 2048 or any(ord(c) < 32 or ord(c) == 127 for c in url):
        raise NewsError("Некорректный адрес источника.")
    try:
        parts = urlsplit(url)
        if parts.scheme.lower() != "https" or not parts.hostname or parts.username or parts.password or parts.port not in (None, 443):
            raise NewsError("Нужен публичный HTTPS-адрес без логина и пароля.")
        host = parts.hostname.encode("idna").decode("ascii").lower().rstrip(".")
        if "." not in host or not re.fullmatch(r"[a-z0-9][a-z0-9.-]*[a-z0-9]", host):
            raise NewsError("Нужен публичный адрес сайта.")
        try:
            ipaddress.ip_address(host)
        except ValueError:
            pass
        else:
            raise NewsError("Укажите доменное имя сайта, а не IP-адрес.")
        return urlunsplit(("https", host, parts.path or "/", parts.query, ""))
    except (ValueError, UnicodeError) as exc:
        if isinstance(exc, NewsError):
            raise
        raise NewsError("Некорректный адрес источника.") from exc


def public_addresses(host):
    try:
        addresses = {entry[4][0] for entry in socket.getaddrinfo(host, 443, type=socket.SOCK_STREAM)}
    except OSError as exc:
        raise NewsError("Не удалось определить адрес сайта.") from exc
    if not addresses:
        raise NewsError("Не удалось определить адрес сайта.")
    for address in addresses:
        ip = ipaddress.ip_address(address)
        mapped = getattr(ip, "ipv4_mapped", None)
        if (not ip.is_global or ip.is_multicast or ip.is_reserved
                or (mapped is not None and (not mapped.is_global or mapped.is_multicast or mapped.is_reserved))):
            raise NewsError("Локальные и непубличные адреса источников запрещены.")
    return sorted(addresses, key=lambda address: (":" in address, address))


def download(url):
    current = news_url(url)
    for _ in range(4):
        parts = urlsplit(current)
        addresses = public_addresses(parts.hostname)
        path = urlunsplit(("", "", parts.path or "/", parts.query, ""))
        last_error = None
        for address in addresses[:4]:
            pool = urllib3.HTTPSConnectionPool(
                address, 443, server_hostname=parts.hostname, assert_hostname=parts.hostname,
                ca_certs=certifi.where(), cert_reqs="CERT_REQUIRED",
                timeout=urllib3.Timeout(connect=5, read=8), retries=False,
            )
            response = None
            try:
                response = pool.request("GET", path, redirect=False, preload_content=False, retries=False,
                                        headers={"Host": parts.hostname, "User-Agent": "NetPanel/1.0",
                                                 "Accept": "application/rss+xml, application/atom+xml, application/xml, text/xml, text/html",
                                                 "Accept-Encoding": "identity"})
                if response.status in (301, 302, 303, 307, 308):
                    location = response.headers.get("Location")
                    if not location:
                        raise NewsError("Сайт вернул некорректное перенаправление.")
                    current = news_url(urljoin(current, location))
                    break
                if response.status != 200:
                    raise NewsError(f"Источник ответил HTTP {response.status}.")
                if response.headers.get("Content-Encoding", "identity").lower().strip() not in ("", "identity"):
                    raise NewsError("Источник вернул неподдерживаемое сжатие.")
                body = bytearray()
                for chunk in response.stream(65536, decode_content=False):
                    body.extend(chunk)
                    if len(body) > MAX_BYTES:
                        raise NewsError("Ответ источника превышает 1 МБ.")
                return current, response.headers.get("Content-Type", ""), bytes(body)
            except (urllib3.exceptions.HTTPError, OSError) as exc:
                last_error = exc
            finally:
                if response:
                    response.close()
                pool.close()
        else:
            raise NewsError("Не удалось подключиться к источнику новостей.") from last_error
    raise NewsError("Слишком много перенаправлений.")


class FeedDiscovery(HTMLParser):
    def __init__(self):
        super().__init__()
        self.feeds = []

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        if (tag == "link" and "alternate" in attrs.get("rel", "").lower().split()
                and attrs.get("type", "").lower().split(";")[0].strip() in FEED_TYPES and attrs.get("href")):
            self.feeds.append(attrs["href"])


def article_url(base, link):
    if not link:
        return ""
    try:
        link = urljoin(base, link.strip())
        parts = urlsplit(link)
        if len(link) > 2048 or parts.scheme.lower() not in ("http", "https") or not parts.hostname or parts.username or parts.password:
            return ""
        return link
    except ValueError:
        return ""


def published_time(value):
    if not value:
        return None
    try:
        try:
            date = datetime.fromisoformat(value.strip().replace("Z", "+00:00"))
        except ValueError:
            date = parsedate_to_datetime(value.strip())
        return date.isoformat() if date.tzinfo else None
    except (ValueError, TypeError, OverflowError):
        return None


def text(element, path):
    node = element.find(path)
    return "".join(node.itertext()).strip() if node is not None else ""


def parse_feed(body, base):
    if b"\x00" in body or re.search(br"<!\s*(?:DOCTYPE|ENTITY)\b", body, re.IGNORECASE):
        raise NewsError("Лента содержит неподдерживаемые XML-объявления.")
    try:
        root = ElementTree.fromstring(body)
    except (ElementTree.ParseError, ValueError) as exc:
        raise NewsError("Источник не вернул корректную RSS или Atom-ленту.") from exc
    atom = "{http://www.w3.org/2005/Atom}"
    if root.tag == "rss":
        channel = root.find("channel")
        if channel is None:
            raise NewsError("В RSS-ленте нет канала.")
        source = text(channel, "title")
        entries = channel.findall("item")
    elif root.tag == atom + "feed":
        source = text(root, atom + "title")
        entries = root.findall(atom + "entry")
    else:
        raise NewsError("Поддерживаются только RSS 2.0 и Atom.")
    items = []
    seen = set()
    for entry in entries:
        if root.tag == "rss":
            title = text(entry, "title")
            link = text(entry, "link")
            identity = text(entry, "guid")
            date = text(entry, "pubDate")
        else:
            title = text(entry, atom + "title")
            link = next((node.get("href", "") for node in entry.findall(atom + "link")
                         if node.get("rel", "alternate") == "alternate"), "")
            identity = text(entry, atom + "id")
            date = text(entry, atom + "published") or text(entry, atom + "updated")
        if not title:
            continue
        link = article_url(base, link)
        identity = (identity or link or title)[:1000]
        if identity in seen:
            continue
        seen.add(identity)
        items.append({"id": identity, "title": title[:500], "url": link, "published": published_time(date)})
        if len(items) == MAX_ITEMS:
            break
    return source[:300], items


def fetch_news(url):
    try:
        final_url, content_type, body = download(url)
        if "text/html" in content_type.lower() or body.lstrip().lower().startswith((b"<!doctype html", b"<html")):
            discovery = FeedDiscovery()
            discovery.feed(body.decode("utf-8", errors="replace"))
            if not discovery.feeds:
                raise NewsError("Сайт не указал RSS/Atom-ленту. Укажите прямой адрес ленты.")
            final_url, _, body = download(urljoin(final_url, discovery.feeds[0]))
        source, items = parse_feed(body, final_url)
        return {"available": True, "source": source or urlsplit(final_url).hostname,
                "items": items, "checked_at": datetime.now(timezone.utc).isoformat()}
    except NewsError as exc:
        return {"available": False, "error": str(exc)}
