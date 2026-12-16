package com.levango7.dataenginebdp.encaps.controller;

import com.fasterxml.jackson.databind.JsonNode;
import com.fasterxml.jackson.databind.ObjectMapper;
import com.levango7.dataenginebdp.encaps.security.AuditLog;
import io.swagger.v3.oas.annotations.Operation;
import io.swagger.v3.oas.annotations.tags.Tag;
import lombok.RequiredArgsConstructor;
import lombok.extern.slf4j.Slf4j;
import org.springframework.beans.factory.annotation.Value;
import org.springframework.http.HttpEntity;
import org.springframework.http.HttpHeaders;
import org.springframework.http.MediaType;
import org.springframework.http.ResponseEntity;
import org.springframework.web.bind.annotation.PostMapping;
import org.springframework.web.bind.annotation.RequestBody;
import org.springframework.web.bind.annotation.RequestHeader;
import org.springframework.web.bind.annotation.RequestMapping;
import org.springframework.web.bind.annotation.RestController;
import org.springframework.web.client.RestClientException;
import org.springframework.web.client.RestTemplate;

import jakarta.annotation.PostConstruct;
import jakarta.validation.Valid;
import jakarta.validation.constraints.NotBlank;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;

/**
 * 认证端点（Keycloak OIDC direct grant 代理；可选本地降级模式）。
 *
 * <p>前端 Login.vue 调 {@code POST /api/v1/auth/login}，
 * 本端点代理 Keycloak 的 password flow（directAccessGrants），
 * 返回前端 {@code LoginResult} 契约（token/expiresIn/refreshToken/user）。</p>
 *
 * <p>本地降级模式（{@code APP_SECURITY_LOCAL_AUTH_ENABLED=true}，
 * 默认 false）：无 Keycloak 的环境（集成测试栈 / 本地 E2E / 离线演示）
 * 用内置 admin 账号直接签发平台 JWT（HMAC，与 JwtAuthFilter 同密钥）。
 * 生产部署必须保持关闭（Keycloak 不可达时返回 503 而非降级）。</p>
 *
 * <p>配置（环境变量）：
 * <ul>
 *   <li>KEYCLOAK_TOKEN_URI: Keycloak token 端点（默认本地 dev 实例）</li>
 *   <li>KEYCLOAK_CLIENT_ID: 客户端 ID（默认 sq-console）</li>
 *   <li>APP_SECURITY_LOCAL_AUTH_ENABLED: 本地降级开关（默认 false）</li>
 *   <li>LOCAL_AUTH_USERNAME: 降级账号用户名（默认 admin）</li>
 *   <li>LOCAL_AUTH_PASSWORD: 降级账号密码（默认空；启用降级且为空时启动随机生成并一次性日志提示）</li>
 * </ul>
 */
@Slf4j
@RestController
@RequiredArgsConstructor
@RequestMapping("/api/v1/auth")
@Tag(name = "认证管理", description = "用户认证与授权端点")
public class AuthController {

    private final ObjectMapper objectMapper = new ObjectMapper();
    private final RestTemplate restTemplate = buildRestTemplate();

    @Value("${app.security.oidc.token-uri:}")
    private String tokenUri;

    @Value("${app.security.oidc.client-id:sq-console}")
    private String clientId;

    /** 本地降级认证开关（默认关；仅无 Keycloak 的测试/演示环境开启）。 */
    @Value("${app.security.local-auth.enabled:false}")
    private boolean localAuthEnabled;

    @Value("${app.security.local-auth.username:admin}")
    private String localUsername;

    @Value("${app.security.local-auth.password:}")
    private String localPassword;

    /**
     * 本地降级账号签发的 realm 角色（逗号分隔，默认 SUPER_ADMIN）。
     *
     * <p>鉴权链路只认 JWT 的 {@code realm_access.roles}（由 JwtAuthFilter 转成
     * {@code ROLE_*} 权限）。该账号的 tenantId 固定为 platform-admin，语义上就是平台超管，
     * 因此必须带 SUPER_ADMIN —— 否则本地登录后访问 /api/v1/tenants、/api/v1/invites
     * 一律 403，租户管理与邀请审批在本地完全无法验证。</p>
     */
    @Value("${app.security.local-auth.roles:SUPER_ADMIN}")
    private List<String> localAuthRoles;

    /** 与 JwtAuthFilter 同源的签名密钥（app.security.jwt.secret → JWT_SECRET 环境变量）。 */
    @Value("${app.security.jwt.secret:}")
    private String jwtSecret;

    /** 与 JwtAuthFilter 一致的 issuer 声明。 */
    @Value("${app.security.jwt.issuer:shuqing-bigdata}")
    private String jwtIssuer;

    /** JWT 签名算法（HS384 / SM3withSM2），与 JwtAuthFilter 同源。 */
    @Value("${app.security.jwt.algorithm:HS384}")
    private String jwtAlgorithm;

    /** SM2 私钥 D 值 hex 串（信创模式本地降级登录用）。 */
    @Value("${app.security.jwt.sm2-private-key:}")
    private String sm2PrivateKeyHex;


    /**
     * 启动时处理本地降级密码：未显式配置则随机生成（避免弱口令 admin/admin 误开风险）。
     *
     * <p>仅在 {@code localAuthEnabled=true} 时生效：
     * <ul>
     *   <li>密码为空：用 {@link java.security.SecureRandom} 生成 16 位强随机密码
     *       （字母+数字+特殊字符），并通过 WARN 日志一次性提示妥善保存。</li>
     *   <li>密码非空（用户显式配置）：使用该密码，但 WARN 日志提示确保密码强度。</li>
     * </ul>
     */
    @PostConstruct
    void initLocalAuthPassword() {
        if (!localAuthEnabled) {
            return;
        }
        if (localPassword == null || localPassword.isEmpty()) {
            localPassword = generateRandomPassword(16);
            // 安全提示：不记录明文密码，引导通过环境变量配置
            log.warn("本地降级认证已启用，随机生成管理员密码。请通过环境变量 LOCAL_AUTH_PASSWORD 查看或重新配置。");
        } else {
            log.warn("本地降级认证使用环境变量配置的密码，请确保密码强度足够");
        }
    }

    @PostConstruct
    void initLocalAuthGmKey() {
        if (!localAuthEnabled || !isGmAlgorithm()) {
            return;
        }
        if (sm2PrivateKeyHex == null || sm2PrivateKeyHex.isBlank()) {
            throw new IllegalStateException(
                    "本地降级认证在 SM3withSM2 模式下必须配置 app.security.jwt.sm2-private-key");
        }
    }

    private boolean isGmAlgorithm() {
        return "SM3withSM2".equalsIgnoreCase(jwtAlgorithm);
    }

    /**
     * 用 {@link java.security.SecureRandom} 生成指定长度的强随机密码。
     *
     * <p>字符集：大写字母 + 小写字母 + 数字 + 常见特殊字符，保证至少各含一位。
     *
     * @param length 密码长度（≥4 以保证四类字符各至少一位）
     * @return 强随机密码
     */
    private static byte[] hexToBytes(String hex) {
        if (hex.length() % 2 != 0) {
            throw new IllegalArgumentException("SM2 私钥 hex 长度必须为偶数");
        }
        byte[] out = new byte[hex.length() / 2];
        for (int i = 0; i < out.length; i++) {
            out[i] = (byte) Integer.parseInt(hex.substring(i * 2, i * 2 + 2), 16);
        }
        return out;
    }

    private String generateRandomPassword(int length) {
        String upper = "ABCDEFGHIJKLMNOPQRSTUVWXYZ";
        String lower = "abcdefghijklmnopqrstuvwxyz";
        String digits = "0123456789";
        String special = "!@#$%^&*()-_=+";
        String all = upper + lower + digits + special;

        java.security.SecureRandom random = new java.security.SecureRandom();
        StringBuilder sb = new StringBuilder(length);
        // 保证四类字符各至少一位
        sb.append(upper.charAt(random.nextInt(upper.length())));
        sb.append(lower.charAt(random.nextInt(lower.length())));
        sb.append(digits.charAt(random.nextInt(digits.length())));
        sb.append(special.charAt(random.nextInt(special.length())));
        // 剩余位从全字符集随机选取
        for (int i = 4; i < length; i++) {
            sb.append(all.charAt(random.nextInt(all.length())));
        }
        // 简单打乱顺序，避免前四位固定为四类字符
        char[] chars = sb.toString().toCharArray();
        for (int i = chars.length - 1; i > 0; i--) {
            int j = random.nextInt(i + 1);
            char tmp = chars[i];
            chars[i] = chars[j];
            chars[j] = tmp;
        }
        return new String(chars);
    }


    /**
     * 登录请求体（对齐前端 LoginParams）。
     */
    public record LoginRequest(
            @NotBlank String username,
            @NotBlank String password,
            String captcha) {
    }

    /**
     * 登录：代理 Keycloak direct grant。
     *
     * @param req 用户名密码
     * @return LoginResult（token/expiresIn/refreshToken/user）
     */
    /**
     * 当前登录用户信息（2026-11-06 审计 #117 P0-2 补）：前端启动时
     * {@code stores/auth.ts hydrateUser} 调 {@code POST /auth/me} 恢复会话，
     * 此前全仓无实现 ⇒ 生产环境 token 有效但用户信息永不恢复，路由守卫按
     * 空用户 roles 判权（dev 有 mock 兜底掩盖、production 无）。
     *
     * <p>用户信息直接解析 Authorization Bearer token 的 payload——签名已由
     * {@code JwtAuthFilter} 在过滤链校验（未通过者根本到不了本端点），
     * 此处与 login 的 token 解析同源同口径（realm_access.roles / tenantId）。</p>
     */
    @Operation(summary = "当前登录用户", description = "从 Bearer token 解析用户信息，"
            + "返回 User 契约（id/username/nickname/email/tenantId/roles）")
    @PostMapping("/me")
    public ResponseEntity<?> me(@RequestHeader(value = "Authorization", required = false) String auth) {
        if (auth == null || !auth.startsWith("Bearer ")) {
            return ResponseEntity.status(401).body(Map.of("error", "缺少 Bearer token"));
        }
        try {
            JsonNode payload = decodeJwtPayload(auth.substring("Bearer ".length()));
            String username = payload.path("preferred_username").asText("");
            Map<String, Object> user = new LinkedHashMap<>();
            user.put("id", payload.path("sub").asText(""));
            user.put("username", username);
            user.put("nickname", payload.path("name").asText(username));
            user.put("email", payload.path("email").asText(""));
            user.put("tenantId", payload.path("tenantId").asText(""));
            user.put("roles", rolesFromPayload(payload));
            return ResponseEntity.ok(user);
        } catch (Exception e) {
            log.warn("解析 token 失败: {}", e.getMessage());
            return ResponseEntity.status(401).body(Map.of("error", "token 无效"));
        }
    }

    @AuditLog(action = "LOGIN", resource = "auth")
    @Operation(summary = "用户登录", description = "代理 Keycloak direct grant（password flow），"
            + "返回前端 LoginResult 契约（token/expiresIn/refreshToken/user）")
    @PostMapping("/login")
    public ResponseEntity<?> login(@Valid @RequestBody LoginRequest req) {
        try {
            // 1. 调 Keycloak token 端点（password flow）
            HttpHeaders headers = new HttpHeaders();
            headers.setContentType(MediaType.APPLICATION_FORM_URLENCODED);
            String body = "grant_type=password"
                    + "&client_id=" + clientId
                    + "&username=" + urlEncode(req.username())
                    + "&password=" + urlEncode(req.password());
            HttpEntity<String> entity = new HttpEntity<>(body, headers);

            ResponseEntity<String> resp = restTemplate.postForEntity(tokenUri, entity, String.class);
            if (!resp.getStatusCode().is2xxSuccessful()) {
                log.warn("Keycloak 登录失败: HTTP {}", resp.getStatusCode());
                return ResponseEntity.status(resp.getStatusCode())
                        .body(Map.of("error", "认证失败（用户名或密码错误）"));
            }

            // 2. 解析 token 响应
            JsonNode tokenResp = objectMapper.readTree(resp.getBody());
            String accessToken = tokenResp.path("access_token").asText();
            String refreshToken = tokenResp.path("refresh_token").asText("");
            long expiresIn = tokenResp.path("expires_in").asLong(3600);

            // 3. 从 access_token 解析用户信息
            JsonNode payload = decodeJwtPayload(accessToken);
            String username = payload.path("preferred_username").asText(req.username());
            String email = payload.path("email").asText("");

            Map<String, Object> user = new LinkedHashMap<>();
            user.put("id", payload.path("sub").asText());
            user.put("username", username);
            user.put("nickname", payload.path("name").asText(username));
            user.put("email", email);
            // 前端 LoginResult 的 User 契约把 tenantId 与 roles 都列为必填
            // （frontend/src/api/types.ts:70/72），路由守卫据 roles 拦受限页（router/index.ts:529-531）。
            // 这两个值本来就在 access_token 里（realm 的 tenant-id mapper 产出 claim `tenantId`，
            // 见 design/deploy/keycloak/sq-realm-roles.json:69-74），以前没抄进响应体 ⇒ 前端永远拿不到角色，
            // 所有 requiresRole 的路径对已登录用户都会弹回工作台。
            user.put("tenantId", payload.path("tenantId").asText(""));
            user.put("roles", rolesFromPayload(payload));

            Map<String, Object> result = new LinkedHashMap<>();
            result.put("token", accessToken);
            result.put("expiresIn", expiresIn);
            result.put("refreshToken", refreshToken);
            result.put("user", user);
            return ResponseEntity.ok(result);
        } catch (RestClientException e) {
            log.error("Keycloak 不可达: {}", e.getMessage());
            // 本地降级：测试/演示环境（无 Keycloak）显式开启后用内置账号签发平台 JWT
            if (localAuthEnabled) {
                Map<String, Object> local = localLogin(req);
                if (local != null) {
                    return ResponseEntity.ok(local);
                }
                return ResponseEntity.status(401)
                        .body(Map.of("error", "认证失败（用户名或密码错误）"));
            }
            return ResponseEntity.status(503)
                    .body(Map.of("error", "认证服务暂时不可用，请稍后重试"));
        } catch (Exception e) {
            log.error("登录处理异常", e);
            // tokenUri 未配置时 restTemplate 抛 IllegalArgumentException 进此分支；
            // 同样给降级路径一次机会
            if (localAuthEnabled) {
                Map<String, Object> local = localLogin(req);
                if (local != null) {
                    return ResponseEntity.ok(local);
                }
                return ResponseEntity.status(401)
                        .body(Map.of("error", "认证失败（用户名或密码错误）"));
            }
            return ResponseEntity.status(500).body(Map.of("error", "登录失败，请稍后重试"));
        }
    }

    /**
     * 本地降级登录：校验内置账号并签发平台 JWT（HMAC，JwtAuthFilter 可验）。
     *
     * <p>仅在 {@code app.security.local-auth.enabled=true}（默认 false）时可达。
     * 返回结构与 Keycloak 主路径完全一致（token/expiresIn/refreshToken/user）。</p>
     *
     * @return LoginResult 形态；账号不符返回 null（由调用方回 401）
     */
    private Map<String, Object> localLogin(LoginRequest req) {
        // 常量时间比较防时序攻击（用户名与密码均用 MessageDigest.isEqual）
        byte[] expectedUser = localUsername.getBytes(java.nio.charset.StandardCharsets.UTF_8);
        byte[] actualUser = req.username().getBytes(java.nio.charset.StandardCharsets.UTF_8);
        byte[] expectedPass = localPassword.getBytes(java.nio.charset.StandardCharsets.UTF_8);
        byte[] actualPass = req.password().getBytes(java.nio.charset.StandardCharsets.UTF_8);
        if (!java.security.MessageDigest.isEqual(expectedUser, actualUser)
                || !java.security.MessageDigest.isEqual(expectedPass, actualPass)) {
            log.warn("本地降级登录: 账号或密码不匹配, username={}", req.username());
            return null;
        }
        if (jwtSecret == null || jwtSecret.getBytes(java.nio.charset.StandardCharsets.UTF_8).length < 32) {
            log.error("本地降级登录失败: JWT_SECRET 未配置或不足 32 字节");
            return null;
        }
        long now = System.currentTimeMillis();
        long expiresIn = 3600;
        // 租户标识必须在 JWT claim 与响应体 user 里同源，只写一次，防两处漂移
        final String localTenantId = "platform-admin";
        Map<String, Object> claims = new LinkedHashMap<>();
        claims.put("tenantId", localTenantId);
        claims.put("role", "admin");
        // B3（台账 B-1）：网关 consumer 标识。APISIX jwt-auth 用 token 里的 key claim
        // 匹配 consumer，缺它则经网关的请求一律 401。值与 STATUS.yaml 的
        // gateway.auth.consumer_key 必须一致（common-security 的 ServiceTokenMinter 同值）。
        claims.put("key", "platform");
        // 鉴权只看 realm_access.roles：不带该声明会被 JwtAuthFilter 兜底成 ROLE_USER，
        // 导致本地管理员访问 /api/v1/tenants、/api/v1/invites 全部 403
        claims.put("realm_access", Map.of("roles", localAuthRoles));
        String token;
        if (isGmAlgorithm()) {
            byte[] privateKeyD = hexToBytes(sm2PrivateKeyHex.trim());
            if (privateKeyD.length != 32) {
                log.error("本地降级登录失败: SM2 私钥 D 值必须为 32 字节，实际 {} 字节",
                        privateKeyD.length);
                return null;
            }
            token = new com.levango7.dataenginebdp.encaps.crypto.jwt.GmJwtProcessor(jwtIssuer)
                    .sign(privateKeyD, localUsername, claims, expiresIn, "local-sm2");
        } else {
            if (jwtSecret == null || jwtSecret.getBytes(java.nio.charset.StandardCharsets.UTF_8).length < 32) {
                log.error("本地降级登录失败: JWT_SECRET 未配置或不足 32 字节");
                return null;
            }
            token = io.jsonwebtoken.Jwts.builder()
                    .issuer(jwtIssuer)
                    .subject(localUsername)
                    .claims(claims)
                    .issuedAt(new java.util.Date(now))
                    .expiration(new java.util.Date(now + expiresIn * 1000))
                    .signWith(io.jsonwebtoken.security.Keys.hmacShaKeyFor(
                            jwtSecret.getBytes(java.nio.charset.StandardCharsets.UTF_8)))
                    .compact();
        }

        Map<String, Object> user = new LinkedHashMap<>();
        user.put("id", "local-admin");
        user.put("username", localUsername);
        user.put("nickname", "本地管理员");
        user.put("email", "");
        // 与 Keycloak 主路径同理由：User 契约要求 tenantId/roles 必填（types.ts:70/72），
        // 且这两个值就是本方法刚签进 token 的那一份，不存在新增可信判断。
        user.put("tenantId", localTenantId);
        user.put("roles", localAuthRoles);

        Map<String, Object> result = new LinkedHashMap<>();
        result.put("token", token);
        result.put("expiresIn", expiresIn);
        result.put("refreshToken", "");
        result.put("user", user);
        log.info("本地降级登录成功: username={}", localUsername);
        return result;
    }

    /**
     * 简单 URL 编码（避免中文用户名/密码问题）。 */
    private String urlEncode(String s) {
        try {
            return java.net.URLEncoder.encode(s, java.nio.charset.StandardCharsets.UTF_8);
        } catch (Exception e) {
            return s;
        }
    }


    /**
     * 从 access_token 载荷里取 Keycloak 标准角色声明 {@code realm_access.roles}。
     *
     * <p>与 {@code JwtAuthFilter.extractAuthorities} 读的是同一个声明，口径一致。</p>
     */
    private static List<String> rolesFromPayload(JsonNode payload) {
        JsonNode roles = payload.path("realm_access").path("roles");
        if (!roles.isArray()) {
            return List.of();
        }
        List<String> out = new java.util.ArrayList<>();
        roles.forEach(r -> {
            String v = r.asText("");
            if (!v.isBlank()) {
                out.add(v);
            }
        });
        return List.copyOf(out);
    }

    /** 解码 JWT payload（base64url），不校验签名（签名由 JwtAuthFilter 负责）。 */
    private JsonNode decodeJwtPayload(String token) throws Exception {
        String[] parts = token.split("\\.");
        if (parts.length < 2) {
            return objectMapper.createObjectNode();
        }
        String payload = parts[1];
        byte[] bytes = java.util.Base64.getUrlDecoder().decode(payload);
        return objectMapper.readTree(bytes);
    }

    /**
     * RestTemplate 必须设置超时（默认无超时会无限挂起——与 ElasticsearchIndexer
     * 同类问题，曾导致登录请求卡死）。
     */
    private RestTemplate buildRestTemplate() {
        org.springframework.http.client.SimpleClientHttpRequestFactory factory =
                new org.springframework.http.client.SimpleClientHttpRequestFactory();
        factory.setConnectTimeout(5000);
        factory.setReadTimeout(15000);
        return new RestTemplate(factory);
    }
}
