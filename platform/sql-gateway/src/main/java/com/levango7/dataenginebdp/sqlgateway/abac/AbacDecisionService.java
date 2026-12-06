package com.levango7.dataenginebdp.sqlgateway.abac;

import com.fasterxml.jackson.databind.ObjectMapper;
import com.fasterxml.jackson.dataformat.yaml.YAMLFactory;
import org.slf4j.Logger;
import org.slf4j.LoggerFactory;
import org.springframework.beans.factory.annotation.Value;
import org.springframework.stereotype.Service;

import java.io.IOException;
import java.io.InputStream;
import java.net.InetAddress;
import java.net.UnknownHostException;
import java.nio.file.Files;
import java.nio.file.Path;
import java.time.LocalTime;
import java.util.ArrayList;
import java.util.Comparator;
import java.util.List;
import java.util.Locale;

/**
 * 最小运行时 ABAC 决策服务。
 *
 * <p>策略源为政务行业模板 access-control.yaml；当前实现覆盖：
 * DENY 优先、优先级升序、time NOT BETWEEN 与 source_ip NOT IN CIDR 两类条件、
 * 默认 DENY。未覆盖的属性源（部门、Keycloak claim、数据表分级映射）不在本刀范围，
 * 调用方必须显式传入 role/objectLevel/action。</p>
 */
@Service
public class AbacDecisionService {

    private static final Logger log = LoggerFactory.getLogger(AbacDecisionService.class);

    private final AbacPolicy policy;

    @org.springframework.beans.factory.annotation.Autowired
    public AbacDecisionService(
            @Value("${sql-gateway.abac.policy-path:}") String policyPath) throws IOException {
        if (policyPath == null || policyPath.isBlank()) {
            this.policy = null;
            log.warn("ABAC 策略路径未配置（sql-gateway.abac.policy-path），决策端点 fail-closed");
        } else {
            this.policy = load(policyPath);
            log.info("ABAC 策略已加载：path={} policies={}", policyPath,
                    policy.accessControl() == null || policy.accessControl().policies() == null
                            ? 0 : policy.accessControl().policies().size());
        }
    }

    /**
     * 测试/直连构造（显式注入策略对象）。
     */
    public AbacDecisionService(AbacPolicy policy) {
        this.policy = policy;
    }

    public boolean isConfigured() {
        return policy != null && policy.accessControl() != null
                && policy.accessControl().policies() != null;
    }

    /**
     * 执行 ABAC 决策（无部门属性，兼容旧调用）。
     */
    public AbacDecisionResult decide(String role, String objectLevel, String action,
                                      LocalTime time, String sourceIp) {
        return decide(role, null, objectLevel, action, time, sourceIp);
    }

    /**
     * 执行 ABAC 决策（含部门属性）。
     *
     * @param role       主体角色
     * @param department 主体部门（可空）
     */
    public AbacDecisionResult decide(String role, String department,
                                      String objectLevel, String action,
                                      LocalTime time, String sourceIp) {
        if (!isConfigured()) {
            throw new IllegalStateException("ABAC policy not configured");
        }
        List<AbacPolicy.Policy> sorted = new ArrayList<>(
                policy.accessControl().policies());
        sorted.sort(Comparator.comparingInt(p -> p.priority() == null
                ? Integer.MAX_VALUE : p.priority()));

        List<AbacPolicy.Policy> matchedDeny = new ArrayList<>();
        List<AbacPolicy.Policy> matchedAllow = new ArrayList<>();
        for (AbacPolicy.Policy p : sorted) {
            if (!matches(p, role, department, objectLevel, action, time, sourceIp)) {
                continue;
            }
            if ("DENY".equalsIgnoreCase(p.policyType())) {
                matchedDeny.add(p);
            } else if ("ALLOW".equalsIgnoreCase(p.policyType())) {
                matchedAllow.add(p);
            }
        }

        if (!matchedDeny.isEmpty()) {
            return new AbacDecisionResult(AbacDecision.DENY,
                    matchedDeny.get(0).policyId(), defaultDecision());
        }
        if (!matchedAllow.isEmpty()) {
            return new AbacDecisionResult(AbacDecision.ALLOW,
                    matchedAllow.get(0).policyId(), defaultDecision());
        }
        return new AbacDecisionResult(AbacDecision.DENY, null, defaultDecision());
    }

    private boolean matches(AbacPolicy.Policy policy, String role, String department,
                             String objectLevel, String action, LocalTime time,
                             String sourceIp) {
        if (policy.subjectRole() != null && !policy.subjectRole().isBlank()
                && !policy.subjectRole().equalsIgnoreCase(role)) {
            return false;
        }
        if (policy.subjectDepartment() != null && !policy.subjectDepartment().isEmpty()
                && (department == null || department.isBlank()
                    || policy.subjectDepartment().stream()
                            .noneMatch(d -> d.equalsIgnoreCase(department)))) {
            return false;
        }
        if (policy.objectLevel() != null && !policy.objectLevel().isEmpty()
                && policy.objectLevel().stream()
                        .noneMatch(level -> level.equalsIgnoreCase(objectLevel))) {
            return false;
        }
        if (policy.action() != null && !policy.action().isEmpty()
                && policy.action().stream()
                        .noneMatch(item -> item.equalsIgnoreCase(action))) {
            return false;
        }
        return evaluateCondition(policy.condition(), time, sourceIp);
    }

    private boolean evaluateCondition(String condition, LocalTime time, String sourceIp) {
        if (condition == null || condition.isBlank()) {
            return true;
        }
        String text = condition.trim();
        if (text.toLowerCase(Locale.ROOT).startsWith("time not between")) {
            return evaluateTimeNotBetween(text, time);
        }
        if (text.toLowerCase(Locale.ROOT).startsWith("source_ip not in")) {
            return evaluateSourceIpNotIn(text, sourceIp);
        }
        log.warn("ABAC 条件未支持，按拒绝处理：condition={}", text);
        return false;
    }

    private boolean evaluateTimeNotBetween(String condition, LocalTime time) {
        String lower = condition.toLowerCase(Locale.ROOT);
        int start = lower.indexOf("between") + "between".length();
        String[] parts = condition.substring(start).split("\\s+AND\\s+");
        if (parts.length != 2) {
            throw new IllegalArgumentException("ABAC time condition malformed: " + condition);
        }
        LocalTime begin = LocalTime.parse(parts[0].trim());
        LocalTime end = LocalTime.parse(parts[1].trim());
        if (time == null) {
            throw new IllegalArgumentException("ABAC time condition requires request time");
        }
        return !time.isAfter(begin) || !time.isBefore(end);
    }

    private boolean evaluateSourceIpNotIn(String condition, String sourceIp) {
        if (sourceIp == null || sourceIp.isBlank()) {
            throw new IllegalArgumentException("ABAC IP condition requires source IP");
        }
        String body = condition.substring("source_ip not in".length());
        String[] cidrs = body.split("\\s+AND\\s+");
        for (String cidr : cidrs) {
            if (cidr.trim().startsWith("source_ip")) {
                continue;
            }
            if (isInCidr(sourceIp, cidr.trim())) {
                return false;
            }
        }
        return true;
    }

    private boolean isInCidr(String ip, String cidr) {
        try {
            String[] pieces = cidr.split("/");
            InetAddress address = InetAddress.getByName(ip);
            InetAddress network = InetAddress.getByName(pieces[0]);
            int prefix = pieces.length == 2 ? Integer.parseInt(pieces[1]) : 32;
            byte[] addr = address.getAddress();
            byte[] net = network.getAddress();
            if (addr.length != net.length) {
                return false;
            }
            int full = prefix / 8;
            int bits = prefix % 8;
            for (int i = 0; i < full; i++) {
                if (addr[i] != net[i]) {
                    return false;
                }
            }
            if (bits > 0) {
                int mask = 0xFF << (8 - bits) & 0xFF;
                return (addr[full] & mask) == (net[full] & mask);
            }
            return true;
        } catch (UnknownHostException e) {
            throw new IllegalArgumentException("ABAC IP condition malformed: " + cidr, e);
        }
    }

    private String defaultDecision() {
        if (policy.accessControl().decisionRules() != null
                && policy.accessControl().decisionRules().defaultDecision() != null) {
            return policy.accessControl().decisionRules().defaultDecision();
        }
        return policy.accessControl().metadata() == null
                || policy.accessControl().metadata().defaultDecision() == null
                ? "DENY"
                : policy.accessControl().metadata().defaultDecision();
    }

    private AbacPolicy load(String path) throws IOException {
        ObjectMapper mapper = new ObjectMapper(new YAMLFactory());
        Path file = Path.of(path);
        if (Files.exists(file)) {
            return mapper.readValue(file.toFile(), AbacPolicy.class);
        }
        try (InputStream in = getClass().getClassLoader().getResourceAsStream(path)) {
            if (in == null) {
                throw new IllegalArgumentException("ABAC policy not found: " + path);
            }
            return mapper.readValue(in, AbacPolicy.class);
        }
    }
}
