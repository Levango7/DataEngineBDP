package com.levango7.dataenginebdp.sqlgateway.semantic;

import org.junit.jupiter.api.DisplayName;
import org.junit.jupiter.api.Test;

import java.lang.reflect.Field;
import java.util.List;

import static org.assertj.core.api.Assertions.assertThat;

class MetricRegistryTest {

    private static Metric m(String name, String expression) {
        return new Metric(name, expression, null);
    }

    @Test
    @DisplayName("按指标名大小写不敏感查找")
    void find_caseInsensitive() {
        MetricRegistry reg = new MetricRegistry(true,
                List.of(m("total_revenue", "SUM(revenue)"), m("订单数", "COUNT(*)")));
        assertThat(reg.find("total_revenue").expression()).isEqualTo("SUM(revenue)");
        assertThat(reg.find("TOTAL_REVENUE").expression()).isEqualTo("SUM(revenue)");
        assertThat(reg.find("订单数").expression()).isEqualTo("COUNT(*)");
        assertThat(reg.find("不存在的指标")).isNull();
    }

    @Test
    @DisplayName("未激活：未启用或无指标")
    void inactive() {
        MetricRegistry disabled = new MetricRegistry(false, List.of(m("总营收", "SUM(营收)")));
        assertThat(disabled.isActive()).isFalse();
        MetricRegistry empty = new MetricRegistry(true, List.of());
        assertThat(empty.isActive()).isFalse();
    }

    @Test
    @DisplayName("all 返回全部指标")
    void all_returnsAll() {
        MetricRegistry reg = new MetricRegistry(true,
                List.of(m("总营收", "SUM(营收)"), m("订单数", "COUNT(*)")));
        assertThat(reg.all()).hasSize(2);
    }

    @Test
    @DisplayName("从 YAML 指标源加载")
    void loadFromYaml() throws Exception {
        MetricRegistry reg = new MetricRegistry();
        setField(reg, "semanticEnabled", true);
        setField(reg, "metricsPath", "metrics.yaml");
        reg.loadMetrics();
        assertThat(reg.isActive()).isTrue();
        assertThat(reg.find("总营收").expression()).isEqualTo("SUM(营收)");
        assertThat(reg.find("平均订单金额").expression()).isEqualTo("AVG(amount)");
        assertThat(reg.find("订单数").expression()).isEqualTo("COUNT(*)");
    }

    private static void setField(Object target, String name, Object value) throws Exception {
        Field f = target.getClass().getDeclaredField(name);
        f.setAccessible(true);
        f.set(target, value);
    }
}
