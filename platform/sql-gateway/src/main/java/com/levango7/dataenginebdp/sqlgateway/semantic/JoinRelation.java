package com.levango7.dataenginebdp.sqlgateway.semantic;

import java.util.Locale;

/**
 * 跨表 join 语义关系：声明两个逻辑表如何关联。
 *
 * <p>业务方在语义模型中登记逻辑表间的 join 关系（左逻辑表、右逻辑表、
 * join 类型与两端关联键的逻辑列名），门面据此在多表查询中按表别名
 * 感知地重写列引用，并对未声明的跨逻辑表 join 给出告警。</p>
 *
 * @param leftLogical  左逻辑表名（大小写不敏感）
 * @param rightLogical 右逻辑表名（大小写不敏感）
 * @param joinType     join 类型（INNER/LEFT/RIGHT/FULL，默认 INNER）
 * @param leftKey      左逻辑表关联键（逻辑列名）
 * @param rightKey     右逻辑表关联键（逻辑列名）
 */
public record JoinRelation(
        String leftLogical,
        String rightLogical,
        String joinType,
        String leftKey,
        String rightKey) {

    /** join 类型为空时返回 INNER；统一大写。 */
    public String joinType() {
        return joinType == null || joinType.isBlank()
                ? "INNER" : joinType.toUpperCase(Locale.ROOT);
    }

    /** 左逻辑表名为空时返回空串。 */
    public String leftLogical() {
        return leftLogical == null ? "" : leftLogical;
    }

    /** 右逻辑表名为空时返回空串。 */
    public String rightLogical() {
        return rightLogical == null ? "" : rightLogical;
    }
}
