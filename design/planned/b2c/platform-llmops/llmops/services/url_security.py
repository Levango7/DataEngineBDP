"""SSRF URL 安全校验（与 common-security 的 UrlSecurityValidator 同源同政策，台账 #142）。

政策：服务端请求 URL 仅允许 http/https；发请求前校验 host，
拒绝 localhost、环回、私有和保留地址。

三层校验：scheme 白名单（仅 http/https）、拒绝 userinfo（不归一化）、
host 校验（IP 字面量直查 + 域名全 A/AAAA 解析，任一落入禁止段即拒）。
禁止段由 ``ipaddress`` 内置属性覆盖（私有/环回/链路本地/保留/组播/未指定），
IPv4-mapped IPv6（::ffff:x.x.x.x）按内嵌 IPv4 复核，防止以 IPv6 形态绕过。

异常消息仅通用文案，不含内网地址细节。
"""

from __future__ import annotations

import ipaddress
import socket
from urllib.parse import urlparse


class SsrfBlockedError(ValueError):
    """SSRF 拦截专用异常（fail-closed 显式拒绝，调用方不得回退兜底）。"""


def _is_blocked_ip(ip: ipaddress.IPv4Address | ipaddress.IPv6Address) -> bool:
    """判断 IP 是否落入禁止网段（IPv4-mapped 按内嵌 IPv4 复核）。"""
    if ip.version == 6 and ip.ipv4_mapped is not None:
        return _is_blocked_ip(ip.ipv4_mapped)
    # CGNAT 100.64.0.0/10（RFC6598 共享地址空间）：is_private/is_shared 版本依赖，
    # 显式段检查对齐 common-security UrlSecurityValidator 口径。
    if ip.version == 4 and ip.packed[0] == 100 and (ip.packed[1] & 0xC0) == 64:
        return True
    return ip.is_private or ip.is_loopback or ip.is_link_local or ip.is_reserved or ip.is_multicast or ip.is_unspecified


def _resolve_public_ip(host: str) -> str:
    """校验目标主机地址，并返回钉 IP 用的公网 IP（与 validate_host 同语义，供钉 IP 用）。

    IP 字面量直接检查网段并返回其本身；域名解析所有 A/AAAA 记录，
    任一落入禁止段即拒，全部通过后返回第一个公网 IP。

    Raises:
        SsrfBlockedError: host 为 null/空、无法解析、或落入禁止段。
    """
    if not host or not host.strip():
        raise SsrfBlockedError("host 不可为空")
    try:
        ip = ipaddress.ip_address(host)
    except ValueError:
        ip = None
    if ip is not None:
        if _is_blocked_ip(ip):
            raise SsrfBlockedError("目标地址位于禁止访问的网段")
        return host
    try:
        infos = socket.getaddrinfo(host, None)
    except socket.gaierror as exc:
        raise SsrfBlockedError("无法解析主机名") from exc
    for info in infos:
        ip = ipaddress.ip_address(info[4][0])
        if _is_blocked_ip(ip):
            raise SsrfBlockedError("主机名解析到禁止访问的地址")
    return infos[0][4][0]


def validate_host(host: str) -> None:
    """校验目标主机地址（IP 字面量直查；域名全 A/AAAA 解析任一落入即拒）。

    防 DNS rebinding：首次解析公网、后续解析内网的形态由全量解析覆盖。

    Raises:
        ValueError: host 为 null/空、无法解析、或落入禁止段。
    """
    if not host or not host.strip():
        raise SsrfBlockedError("host 不可为空")
    try:
        ip = ipaddress.ip_address(host)
    except ValueError:
        ip = None
    if ip is not None:
        if _is_blocked_ip(ip):
            raise SsrfBlockedError("目标地址位于禁止访问的网段")
        return
    try:
        infos = socket.getaddrinfo(host, None)
    except socket.gaierror as exc:
        raise SsrfBlockedError("无法解析主机名") from exc
    for info in infos:
        ip = ipaddress.ip_address(info[4][0])
        if _is_blocked_ip(ip):
            raise SsrfBlockedError("主机名解析到禁止访问的地址")


def validate_url_security(url: str) -> str:
    """校验服务端即将请求的 URL，并返回钉 IP 用的公网 IP（DNS rebinding 钉 IP）。

    校验语义不变（仅 http/https + 拒 userinfo + 发请求前 host 校验）。
    返回值用于钉 IP：HTTP client 连接时直接用该 IP（不再自己解析域名），
    消除「校验时公网、连接时内网」的 TOCTOU 窗口；SNI/证书校验仍按原域名。

    Returns:
        钉 IP 用的公网 IP 字面量（host 为 IP 字面量时返回其本身；
        域名时返回全 A/AAAA 解析通过后的第一个公网 IP）。

    Raises:
        SsrfBlockedError: 语法不合法、scheme 非 http/https、携带 userinfo、
                          缺 host、或 host 落入禁止段。
    """
    if not url or not url.strip():
        raise SsrfBlockedError("url 不可为空")
    parsed = urlparse(url)
    if parsed.scheme.lower() not in ("http", "https"):
        raise SsrfBlockedError("仅允许 http/https scheme")
    if parsed.username is not None or parsed.password is not None:
        raise SsrfBlockedError("URL 不允许携带 userinfo")
    host = parsed.hostname
    if not host:
        raise SsrfBlockedError("URL 缺少 host")
    return _resolve_public_ip(host)
