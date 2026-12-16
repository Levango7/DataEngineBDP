-- B5：为 real-storage 泳道准备各核心组件独立的 schema。
-- 为什么需要：各 Java 组件用 `DB_URL=...?currentSchema=<name>` 指向自己的 schema，
-- 但 PostgreSQL 的 currentSchema 只是搜索路径，**不会自动创建 schema**；
-- Hibernate 的 ddl-auto 建的是表，建不了 schema。故在此显式创建。
CREATE SCHEMA IF NOT EXISTS encaps_layer;
CREATE SCHEMA IF NOT EXISTS encaps_tenant;
CREATE SCHEMA IF NOT EXISTS sql_gateway;
CREATE SCHEMA IF NOT EXISTS rule_engine;