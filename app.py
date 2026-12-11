from __future__ import annotations

import ipaddress
import os
import re
import socket
from html import unescape
from html.parser import HTMLParser
from typing import Any
from urllib.parse import urljoin, urlparse

import requests
from fastapi import Depends, FastAPI, HTTPException, Query
from fastapi.responses import PlainTextResponse
from pydantic import BaseModel, Field
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

app = FastAPI(title="Public Redirect Resolver API", version="0.1.0")

MAX_REDIRECTS = 8
TIMEOUT_SECONDS = 15
USER_AGENT = "Mozilla/5.0 (compatible; LinkResolver/0.1)"
API_TOKEN = os.getenv("API_TOKEN", "").strip()
bearer_scheme = HTTPBearer(auto_error=False, scheme_name="BearerAuth")


class BypassRequest(BaseModel):
    url: str = Field(..., min_length=8, max_length=2048)


class _MetaRefreshParser(HTMLParser):
    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.target: str | None = None

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        if tag.lower() != "meta":
            return
        values = {key.lower(): value or "" for key, value in attrs}
        if values.get("http-equiv", "").strip().lower() != "refresh":
            return
        match = re.search(r"(?:^|;)\s*url\s*=\s*(.*?)\s*$", values.get("content", ""), flags=re.I)
        if match:
            self.target = match.group(1).strip().strip("\"'")


class _InlineScriptParser(HTMLParser):
    def __init__(self) -> None:
        super().__init__(convert_charrefs=False)
        self.scripts: list[str] = []
        self._active = False
        self._parts: list[str] = []

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        if tag.lower() != "script":
            return
        values = {key.lower(): value or "" for key, value in attrs}
        script_type = values.get("type", "").split(";", 1)[0].strip().lower()
        if script_type in {"", "module", "text/javascript", "application/javascript", "text/ecmascript", "application/ecmascript", "x-javascript"}:
            self._active = True
            self._parts = []

    def handle_data(self, data: str) -> None:
        if self._active:
            self._parts.append(data)

    def handle_endtag(self, tag: str) -> None:
        if tag.lower() == "script" and self._active:
            self.scripts.append("".join(self._parts))
            self._active = False
            self._parts = []


def _strip_js_comments(source: str) -> str:
    """Remove JavaScript line/block comments without mistaking quoted URLs for comments."""
    output: list[str] = []
    quote: str | None = None
    escaped = False
    index = 0
    while index < len(source):
        char = source[index]
        next_char = source[index + 1] if index + 1 < len(source) else ""
        if quote:
            output.append(char)
            if escaped:
                escaped = False
            elif char == "\\":
                escaped = True
            elif char == quote:
                quote = None
            index += 1
            continue
        if char in {"'", '"', "`"}:
            quote = char
            output.append(char)
            index += 1
            continue
        if char == "/" and next_char == "/":
            index += 2
            while index < len(source) and source[index] not in "\r\n":
                index += 1
            continue
        if char == "/" and next_char == "*":
            index += 2
            while index < len(source) and source[index:index + 2] != "*/":
                if source[index] in "\r\n":
                    output.append(source[index])
                index += 1
            index = min(index + 2, len(source))
            continue
        output.append(char)
        index += 1
    return "".join(output)


def _check_public_host(url: str) -> None:
    parsed = urlparse(url)
    if parsed.scheme not in {"http", "https"} or not parsed.hostname:
        raise ValueError("Only absolute HTTP/HTTPS URLs are allowed")
    if parsed.username or parsed.password:
        raise ValueError("URLs with embedded credentials are not allowed")
    if parsed.port not in (None, 80, 443):
        raise ValueError("Non-standard ports are not allowed")

    host = parsed.hostname.rstrip(".").lower()
    try:
        ip = ipaddress.ip_address(host)
        addresses = [ip]
    except ValueError:
        try:
            addresses = [ipaddress.ip_address(item[4][0]) for item in socket.getaddrinfo(host, None)]
        except socket.gaierror as exc:
            raise ValueError(f"Could not resolve host: {host}") from exc

    if not addresses or any(not address.is_global for address in addresses):
        raise ValueError("Private, local, or reserved network destinations are blocked")


def _extract_client_redirect(html: str, base_url: str) -> tuple[str, str] | None:
    # Recognize a standard meta refresh without running page scripts.
    parser = _MetaRefreshParser()
    parser.feed(html)
    if parser.target:
        return urljoin(base_url, unescape(parser.target)), "meta_refresh"

    # Recognize only simple literal JavaScript redirects in inline scripts.
    # Ignore comments so examples/documentation are not mistaken for active redirects.
    scripts = _InlineScriptParser()
    scripts.feed(html)
    script_sources = [_strip_js_comments(script) for script in scripts.scripts]
    patterns = (
        (r"(?:window\s*\.\s*)?location\s*\.\s*replace\s*\(\s*(['\"])(.*?)\1\s*\)", "js_location_replace"),
        (r"(?:window\s*\.\s*)?location\s*\.\s*assign\s*\(\s*(['\"])(.*?)\1\s*\)", "js_location_assign"),
        (r"(?:window\s*\.\s*)?location(?:\s*\.\s*href)?\s*=\s*(['\"])(.*?)\1", "js_location_assignment"),
    )
    for pattern, method in patterns:
        for script in script_sources:
            match = re.search(pattern, script, flags=re.IGNORECASE | re.DOTALL)
            if match:
                target = unescape(match.group(2).strip())
                if target:
                    return urljoin(base_url, target), method
    return None


def _resolve(url: str) -> dict[str, Any]:
    current = url.strip()
    chain: list[dict[str, str | int]] = []
    seen: set[str] = set()
    session = requests.Session()
    session.headers.update({"User-Agent": USER_AGENT, "Accept": "text/html,application/xhtml+xml,*/*;q=0.8"})

    for _ in range(MAX_REDIRECTS + 1):
        if current in seen:
            raise ValueError("Redirect loop detected")
        seen.add(current)
        _check_public_host(current)
        response = session.get(current, timeout=TIMEOUT_SECONDS, allow_redirects=False, stream=False)
        try:
            location = response.headers.get("Location")
            if response.is_redirect or response.is_permanent_redirect:
                if not location:
                    return {"status": "unresolved", "input_url": url, "final_url": current, "chain": chain}
                next_url = urljoin(current, location)
                chain.append({"status_code": response.status_code, "url": current, "next_url": next_url, "method": "http_redirect"})
                current = next_url
                continue

            content_type = response.headers.get("Content-Type", "").lower()
            if "html" in content_type:
                client_redirect = _extract_client_redirect(response.text[:1_500_000], current)
                if client_redirect:
                    next_url, method = client_redirect
                    chain.append({"status_code": response.status_code, "url": current, "next_url": next_url, "method": method})
                    current = next_url
                    continue

            return {
                "status": "resolved" if chain else "no_redirect_found",
                "input_url": url,
                "final_url": current,
                "http_status": response.status_code,
                "chain": chain,
                "note": "Follows public HTTP, meta-refresh, and simple literal JavaScript redirects only. It does not solve CAPTCHA/timers or run page scripts.",
            }
        finally:
            response.close()

    raise ValueError(f"Redirect limit exceeded ({MAX_REDIRECTS})")


def _authorize(authorization: str | None) -> None:
    if not API_TOKEN:
        return
    if authorization != f"Bearer {API_TOKEN}":
        raise HTTPException(status_code=401, detail="Missing or invalid bearer token")


def _run(url: str, authorization: str | None) -> str:
    _authorize(authorization)
    try:
        return _resolve(url)["final_url"]
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except requests.RequestException as exc:
        raise HTTPException(status_code=502, detail=f"Upstream request failed: {exc.__class__.__name__}") from exc


@app.get("/")
def health() -> dict[str, str]:
    return {"service": "public-redirect-resolver-api", "status": "ok", "version": "0.1.0"}


@app.post("/bypass", response_class=PlainTextResponse)
def bypass_post(payload: BypassRequest, credentials: HTTPAuthorizationCredentials | None = Depends(bearer_scheme)) -> str:
    authorization = f"{credentials.scheme} {credentials.credentials}" if credentials else None
    return _run(payload.url, authorization)


@app.get("/bypass", response_class=PlainTextResponse)
def bypass_get(url: str = Query(..., min_length=8, max_length=2048), credentials: HTTPAuthorizationCredentials | None = Depends(bearer_scheme)) -> str:
    authorization = f"{credentials.scheme} {credentials.credentials}" if credentials else None
    return _run(url, authorization)
