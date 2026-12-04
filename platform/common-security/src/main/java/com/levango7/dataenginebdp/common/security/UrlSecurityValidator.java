package com.levango7.dataenginebdp.common.security;

import java.net.InetAddress;
import java.net.URI;
import java.net.URISyntaxException;
import java.net.UnknownHostException;
import java.util.Objects;

/**
 * SSRF URL 安全校验器（台账 #142 同源原语，llmops http(s) 线共用）。
 *
 * <p>政策：服务端请求 URL 仅允许 http/https；发请求前校验 host，
 * 拒绝 localhost、环回、私有和保留地址。</p>
 *
 * <p>三层校验：scheme 白名单（仅 http/https）、拒绝 userinfo（不归一化）、
 * host 校验（IP 字面量直查 + 域名全 A/AAAA 解析，任一落入禁止段即拒）。
 * 禁止段含 IPv4 私有/环回/链路本地/CGNAT/文档与基准保留段/组播/保留段、
 * IPv6 环回/唯一本地/链路本地/未指定地址，以及 IPv4-mapped IPv6
 * （::ffff:x.x.x.x 按内嵌 IPv4 复核，防止以 IPv6 形态绕过 IPv4 检查）。</p>
 *
 * <p>与 encaps-data 的 SsrfGuard 的关系：本类在 common-security 独立实现
 * （跨服务依赖禁），并补齐 SsrfGuard 缺的保留段、IPv4-mapped IPv6 与
 * scheme/userinfo 校验；异常消息仅通用文案，不含内网地址细节。</p>
 *
 * <p>线程安全（无共享可变状态，静态方法）。</p>
 */
public final class UrlSecurityValidator {

    private UrlSecurityValidator() {
    }

    /**
     * 校验服务端即将请求的 URL，并返回钉 IP 用的公网 IP（DNS rebinding 钉 IP）。
     *
     * <p>校验语义不变（仅 http/https + 拒 userinfo + 发请求前 host 校验）。
     * 返回值用于钉 IP：HTTP client 连接时直接用该 IP（不再自己解析域名），
     * 消除「校验时公网、连接时内网」的 TOCTOU 窗口；SNI/证书校验仍按原域名。</p>
     *
     * @param url 完整 URL（含 scheme、host，可带 path/query）
     * @return 钉 IP 用的公网 IP 字面量（host 为 IP 字面量时返回其本身；
     *         域名时返回全 A/AAAA 解析通过后的第一个公网 IP）
     * @throws IllegalArgumentException 语法不合法、scheme 非 http/https、
     *                                  携带 userinfo、缺 host、或 host 落入禁止段
     */
    public static String validateUrl(String url) {
        Objects.requireNonNull(url, "url 不可为 null");
        if (url.isBlank()) {
            throw new IllegalArgumentException("url 不可为空");
        }
        final URI uri;
        try {
            uri = new URI(url);
        } catch (URISyntaxException e) {
            throw new IllegalArgumentException("URL 语法不合法");
        }
        String scheme = uri.getScheme();
        if (scheme == null || !(scheme.equalsIgnoreCase("http") || scheme.equalsIgnoreCase("https"))) {
            throw new IllegalArgumentException("仅允许 http/https scheme");
        }
        if (uri.getUserInfo() != null) {
            throw new IllegalArgumentException("URL 不允许携带 userinfo");
        }
        String host = uri.getHost();
        if (host == null || host.isBlank()) {
            throw new IllegalArgumentException("URL 缺少 host");
        }
        return resolvePublicIp(host);
    }

    /**
     * 校验目标主机地址，并返回钉 IP 用的公网 IP（与 validateHost 同语义，供钉 IP 用）。
     *
     * <p>IP 字面量直接检查网段并返回其本身；域名解析所有 A/AAAA 记录，
     * 任一落入禁止段即拒，全部通过后返回第一个公网 IP。</p>
     *
     * @param host 主机名或 IP 地址
     * @return 钉 IP 用的公网 IP 字面量
     * @throws IllegalArgumentException host 为 null/空、无法解析、或落入禁止段
     */
    public static String resolvePublicIp(String host) {
        Objects.requireNonNull(host, "host 不可为 null");
        if (host.isBlank()) {
            throw new IllegalArgumentException("host 不可为空");
        }
        byte[] rawBytes = parseIpLiteral(host);
        if (rawBytes != null) {
            if (isBlockedIp(rawBytes)) {
                throw new IllegalArgumentException("目标地址位于禁止访问的网段");
            }
            return host;
        }
        final InetAddress[] addresses;
        try {
            addresses = InetAddress.getAllByName(host);
        } catch (UnknownHostException e) {
            throw new IllegalArgumentException("无法解析主机名");
        }
        for (InetAddress addr : addresses) {
            if (isBlockedIp(addr.getAddress())) {
                throw new IllegalArgumentException("主机名解析到禁止访问的地址");
            }
        }
        return addresses[0].getHostAddress();
    }

    // ===== 内部实现 =====

    /** 尝试将字符串解析为 IP 字面量（不触发 DNS 查询）；非 IP 字面量返回 null。 */
    private static byte[] parseIpLiteral(String host) {
        if (host.chars().allMatch(c -> Character.isDigit(c) || c == '.')) {
            return parseIpv4Literal(host);
        }
        if (host.contains(":")) {
            return parseIpv6Literal(host);
        }
        return null;
    }

    /** 解析 IPv4 字面量；非法返回 null。 */
    private static byte[] parseIpv4Literal(String host) {
        String[] parts = host.split("\\.");
        if (parts.length != 4) {
            return null;
        }
        byte[] bytes = new byte[4];
        for (int i = 0; i < 4; i++) {
            try {
                int octet = Integer.parseInt(parts[i]);
                if (octet < 0 || octet > 255) {
                    return null;
                }
                bytes[i] = (byte) octet;
            } catch (NumberFormatException e) {
                return null;
            }
        }
        return bytes;
    }

    /** 解析 IPv6 字面量；非法返回 null。 */
    private static byte[] parseIpv6Literal(String host) {
        try {
            InetAddress addr = InetAddress.getByName(host);
            if (addr.getHostAddress().equals(host) || host.contains(":")) {
                byte[] bytes = addr.getAddress();
                if (bytes.length == 16) {
                    return bytes;
                }
            }
        } catch (UnknownHostException e) {
            return null;
        }
        return null;
    }

    /** 判断 IP 原始字节是否落入禁止网段。 */
    private static boolean isBlockedIp(byte[] bytes) {
        if (bytes.length == 4) {
            return isBlockedIpv4(bytes);
        }
        if (bytes.length == 16) {
            return isBlockedIpv6(bytes);
        }
        return true;
    }

    /**
     * IPv4 网段检查：0.0.0.0/8、10/8、100.64.0.0/10（CGNAT）、127/8、
     * 169.254/16、172.16/12、192.0.0.0/24、192.0.2.0/24、192.168/16、
     * 198.18.0.0/15、198.51.100.0/24、203.0.113.0/24、224.0.0.0/4、240.0.0.0/4。
     */
    private static boolean isBlockedIpv4(byte[] b) {
        int o0 = b[0] & 0xFF;
        int o1 = b[1] & 0xFF;
        int o2 = b[2] & 0xFF;

        if (o0 == 0) {
            return true;
        }
        if (o0 == 10) {
            return true;
        }
        if (o0 == 127) {
            return true;
        }
        if (o0 == 100 && (o1 & 0xC0) == 64) {
            return true;
        }
        if (o0 == 169 && o1 == 254) {
            return true;
        }
        if (o0 == 172 && (o1 & 0xF0) == 16) {
            return true;
        }
        if (o0 == 192 && o1 == 0 && o2 == 0) {
            return true;
        }
        if (o0 == 192 && o1 == 0 && o2 == 2) {
            return true;
        }
        if (o0 == 192 && o1 == 168) {
            return true;
        }
        if (o0 == 198 && (o1 & 0xFE) == 18) {
            return true;
        }
        if (o0 == 198 && o1 == 51 && o2 == 100) {
            return true;
        }
        if (o0 == 203 && o1 == 0 && o2 == 113) {
            return true;
        }
        if ((o0 & 0xF0) == 224) {
            return true;
        }
        if ((o0 & 0xF0) == 240) {
            return true;
        }
        return false;
    }

    /**
     * IPv6 网段检查：::1（环回）、::/128（未指定）、fc00::/7（唯一本地）、
     * fe80::/10（链路本地）、IPv4-mapped（::ffff:x.x.x.x 按内嵌 IPv4 复核）。
     */
    private static boolean isBlockedIpv6(byte[] b) {
        // ::/128（未指定地址，全 0）
        boolean allZero = true;
        for (int i = 0; i < 16; i++) {
            if (b[i] != 0) {
                allZero = false;
                break;
            }
        }
        if (allZero) {
            return true;
        }

        // ::1（环回：前 15 字节 0、末字节 1）
        boolean isLoopback = true;
        for (int i = 0; i < 15; i++) {
            if (b[i] != 0) {
                isLoopback = false;
                break;
            }
        }
        if (isLoopback && b[15] == 1) {
            return true;
        }

        // IPv4-mapped IPv6（::ffff:x.x.x.x）：Java 归一化为 Inet4Address 时由 isBlockedIpv4
        // 复核（主路径）；本段为显式防御，覆盖以 16 字节形态进入的边界。
        boolean mapped = true;
        for (int i = 0; i < 10; i++) {
            if (b[i] != 0) {
                mapped = false;
                break;
            }
        }
        if (mapped && b[10] == (byte) 0xFF && b[11] == (byte) 0xFF) {
            byte[] embedded = new byte[]{b[12], b[13], b[14], b[15]};
            return isBlockedIpv4(embedded);
        }

        int first = b[0] & 0xFF;
        int second = b[1] & 0xFF;

        // fc00::/7（唯一本地地址，IPv6 私有）
        if ((first & 0xFE) == 0xFC) {
            return true;
        }
        // fe80::/10（链路本地）
        if (first == 0xFE && (second & 0xC0) == 0x80) {
            return true;
        }
        return false;
    }
}
