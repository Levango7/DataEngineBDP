package com.levango7.dataenginebdp.sqlgateway.semantic;

import org.junit.jupiter.api.DisplayName;
import org.junit.jupiter.api.Test;

import java.lang.reflect.Field;
import java.util.List;

import static org.assertj.core.api.Assertions.assertThat;

class JoinRegistryTest {

    private static JoinRelation jr(String left, String right,
                                   String type, String leftKey, String rightKey) {
        return new JoinRelation(left, right, type, leftKey, rightKey);
    }

    @Test
    @DisplayName("按（左,右）逻辑表查找声明关系")
    void find_byPair() {
        JoinRegistry reg = new JoinRegistry(true,
                List.of(jr("sales.daily_revenue", "sales.daily_cost", "LEFT", "日期", "日期")));
        assertThat(reg.find("sales.daily_revenue", "sales.daily_cost")).hasSize(1);
        assertThat(reg.find("sales.daily_cost", "sales.daily_revenue")).isEmpty();
        assertThat(reg.find("sales.daily_revenue", "other.t")).isEmpty();
    }

    @Test
    @DisplayName("find 大小写不敏感")
    void find_caseInsensitive() {
        JoinRegistry reg = new JoinRegistry(true,
                List.of(jr("Sales.Daily_Revenue", "Sales.Daily_Cost", "LEFT", "日期", "日期")));
        assertThat(reg.find("SALES.DAILY_REVENUE", "sales.daily_cost")).hasSize(1);
    }

    @Test
    @DisplayName("declared 任一方向命中")
    void declared_eitherDirection() {
        JoinRegistry reg = new JoinRegistry(true,
                List.of(jr("a.t1", "a.t2", "INNER", "k", "k")));
        assertThat(reg.declared("a.t1", "a.t2")).isTrue();
        assertThat(reg.declared("a.t2", "a.t1")).isTrue();
        assertThat(reg.declared("a.t1", "a.t3")).isFalse();
    }

    @Test
    @DisplayName("joinType 空值归一为 INNER")
    void joinType_defaultInner() {
        JoinRelation rel = new JoinRelation("a.t1", "a.t2", null, "k", "k");
        assertThat(rel.joinType()).isEqualTo("INNER");
    }

    @Test
    @DisplayName("未激活：未启用或无关系")
    void inactive() {
        JoinRegistry disabled = new JoinRegistry(false,
                List.of(jr("a.t1", "a.t2", "INNER", "k", "k")));
        assertThat(disabled.isActive()).isFalse();
        JoinRegistry empty = new JoinRegistry(true, List.of());
        assertThat(empty.isActive()).isFalse();
    }

    @Test
    @DisplayName("all 返回全部关系")
    void all_returnsAll() {
        JoinRegistry reg = new JoinRegistry(true,
                List.of(jr("a.t1", "a.t2", "INNER", "k", "k"),
                        jr("a.t1", "a.t3", "LEFT", "k", "k")));
        assertThat(reg.all()).hasSize(2);
    }

    @Test
    @DisplayName("从 YAML join 源加载")
    void loadFromYaml() throws Exception {
        JoinRegistry reg = new JoinRegistry();
        setField(reg, "semanticEnabled", true);
        setField(reg, "joinsPath", "joins.yaml");
        reg.loadJoins();
        assertThat(reg.isActive()).isTrue();
        assertThat(reg.find("sales.daily_revenue", "sales.daily_cost")).hasSize(1);
        assertThat(reg.find("sales.daily_revenue", "sales.daily_cost").get(0).joinType())
                .isEqualTo("LEFT");
        assertThat(reg.find("sales.daily_revenue", "sales.customer")).hasSize(1);
        assertThat(reg.declared("sales.customer", "sales.daily_revenue")).isTrue();
    }

    private static void setField(Object target, String name, Object value) throws Exception {
        Field f = target.getClass().getDeclaredField(name);
        f.setAccessible(true);
        f.set(target, value);
    }
}
