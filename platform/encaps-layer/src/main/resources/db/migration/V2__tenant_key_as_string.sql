-- Flyway 迁移 V2：租户标识统一为字符串业务键（补台账 #56 的另一半）
--
-- 背景：全仓 39 张带 tenant_id 的表里 35 张已是 varchar，写过 bigint 的共 4 张：
--   - quotas / workspaces            → 2026-10 已由 platform/encaps-tenant 的 V2 修复
--   - invite_codes / user_registrations → **本文件就是补这一处**
-- encaps-tenant 的 V2 头部注释已经点明了这两张表，但 encaps-layer 侧此前只有 V1、
-- 没有任何迁移跟进，导致 #56 实际只做了一半：非数字租户（Keycloak 的 tenantId 用户属性、
-- 本地降级的 platform-admin）在这两张表上仍然不可用。
--
-- 依据（实体侧，tenantId 已是字符串业务键）：
--   InviteCode.java:46         "绑定租户 ID（来自 tenants.id）" private Long tenantId;
--   UserRegistration.java:58   "绑定租户"               private Long tenantId;
-- 列宽取 varchar(255)，与本模块其余 Hibernate 生成列（role/status/note 等）一致。
--
-- 数字 -> 字符串是放宽转换：存量行按原值转文本保留（1 -> '1'），不需要回填规则。
-- USING tenant_id::text 为 PostgreSQL 标准改写表达式，与 encaps-tenant 的 V2 同构。
--
-- 注意：本文件只能执行一次（Flyway 会记录 checksum）。若目标库已手工改过这两列，
-- 请在执行前确认 information_schema.columns 的 data_type，避免重复 ALTER。

ALTER TABLE invite_codes       ALTER COLUMN tenant_id TYPE varchar(255) USING tenant_id::text;
ALTER TABLE user_registrations ALTER COLUMN tenant_id TYPE varchar(255) USING tenant_id::text;
