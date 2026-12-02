package com.levango7.dataenginebdp.encaps.service.engine;

import org.junit.jupiter.api.DisplayName;
import org.junit.jupiter.api.Test;

import java.sql.ResultSet;
import java.sql.SQLException;
import java.util.Map;

import static org.assertj.core.api.Assertions.assertThat;
import static org.mockito.ArgumentMatchers.anyString;
import static org.mockito.Mockito.mock;
import static org.mockito.Mockito.when;

/**
 * {@link DorisClient} 的节点映射单元测试（纯逻辑，不连真实 Doris）。
 *
 * <p>背景（2026-12-01）：原先 listNodes 走 Doris FE HTTP 的 /api/show_proc，
 * 但 Doris 2.1.7 该接口返回文本表格或无列名的 JSON 行数组，解析必然失败。
 * 现改为 JDBC 执行 {@code SHOW FRONTENDS} / {@code SHOW BACKENDS}，
 * 并做显式映射以对齐前端 {@code DorisNode} 契约
 * （frontend/src/api/engine.ts:637）。
 *
 * <p>FE 与 BE 的列集不同（FE 19 列 / BE 25 列，BE 没有 Name、Role 列），
 * 因此映射必须逐列容错，且 role 只能由注入值提供。</p>
 */
class DorisClientTest {

    private final DorisClient client = new DorisClient();

    /** 构造一个「列存在则返回指定值、列不存在则抛 SQLException」的 ResultSet 桩。 */
    private ResultSet resultSet(Map<String, String> columns) throws SQLException {
        ResultSet rs = mock(ResultSet.class);
        when(rs.getString(anyString())).thenAnswer(inv -> {
            String col = inv.getArgument(0, String.class);
            String value = columns.get(col);
            if (value == null) {
                // 模拟 Doris 不同版本列集不同：取不存在的列会抛 SQLException
                throw new SQLException("Unknown column '" + col + "'");
            }
            return value;
        });
        return rs;
    }

    @Test
    @DisplayName("FE 节点映射：host/port 取 QueryPort，role=FE，status=alive")
    void mapsFrontendNode() throws SQLException {
        ResultSet rs = resultSet(Map.of(
                "Host", "172.31.88.2",
                "QueryPort", "9030",
                "HttpPort", "8030",
                "Alive", "true"));

        Map<String, Object> node = client.toDorisNode(rs, "FE");

        assertThat(node).containsEntry("host", "172.31.88.2");
        assertThat(node).containsEntry("port", 9030);
        assertThat(node).containsEntry("role", "FE");
        assertThat(node).containsEntry("status", "alive");
        assertThat(node).containsEntry("alive", true);
        // Doris 不提供 CPU/内存占用率，前端按 number 渲染进度条，必须是 0 而非 null
        assertThat(node).containsEntry("cpuUsage", 0);
        assertThat(node).containsEntry("memUsage", 0);
        // FE 没有 UsedPct 列 -> diskUsage 为 null（前端显示 "--"）
        assertThat(node).containsEntry("diskUsage", null);
        assertThat(node).containsEntry("alive", Boolean.TRUE);
    }

    @Test
    @DisplayName("BE 节点映射：port 取 BePort，UsedPct 解析为磁盘使用率")
    void mapsBackendNodeWithDiskUsage() throws SQLException {
        ResultSet rs = resultSet(Map.of(
                "Host", "172.31.88.3",
                "BePort", "9060",
                "HttpPort", "8040",
                "Alive", "true",
                "UsedPct", "12.74 %"));

        Map<String, Object> node = client.toDorisNode(rs, "BE");

        assertThat(node).containsEntry("host", "172.31.88.3");
        assertThat(node).containsEntry("port", 9060);
        assertThat(node).containsEntry("role", "BE");
        assertThat(node).containsEntry("status", "alive");
        assertThat(node).containsEntry("diskUsage", 12.74);
        assertThat(node).containsEntry("alive", Boolean.TRUE);
    }

    @Test
    @DisplayName("BE 节点挂掉：status=dead，alive=false")
    void mapsDeadBackend() throws SQLException {
        ResultSet rs = resultSet(Map.of(
                "Host", "172.31.88.3",
                "BePort", "9060",
                "Alive", "false"));

        Map<String, Object> node = client.toDorisNode(rs, "BE");

        assertThat(node).containsEntry("status", "dead");
        assertThat(node).containsEntry("alive", Boolean.FALSE);
    }

    @Test
    @DisplayName("BE 节点下线中：SystemDecommissioned=true -> status=decommission")
    void mapsDecommissionedBackend() throws SQLException {
        ResultSet rs = resultSet(Map.of(
                "Host", "172.31.88.3",
                "BePort", "9060",
                "Alive", "true",
                "SystemDecommissioned", "true"));

        Map<String, Object> node = client.toDorisNode(rs, "BE");

        assertThat(node).containsEntry("status", "decommission");
    }

    @Test
    @DisplayName("缺列不抛异常：port 回退 HttpPort，全缺时为 0")
    void toleratesMissingColumns() throws SQLException {
        ResultSet rs = resultSet(Map.of("Host", "172.31.88.9", "HttpPort", "8030"));

        Map<String, Object> node = client.toDorisNode(rs, "FE");

        assertThat(node).containsEntry("host", "172.31.88.9");
        assertThat(node).containsEntry("port", 8030);
        // Alive 列缺失时按非存活处理，不抛异常
        assertThat(node).containsEntry("alive", Boolean.FALSE);
        assertThat(node).containsEntry("status", "dead");
    }

    @Test
    @DisplayName("端口列非数字时回退到下一候选列")
    void fallsBackWhenPortNotNumeric() throws SQLException {
        ResultSet rs = resultSet(Map.of(
                "Host", "172.31.88.2",
                "QueryPort", "not-a-number",
                "HttpPort", "8030"));

        Map<String, Object> node = client.toDorisNode(rs, "FE");

        assertThat(node).containsEntry("port", 8030);
    }
}
