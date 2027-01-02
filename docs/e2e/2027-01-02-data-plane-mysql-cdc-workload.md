# 数据面 E2E 第一刀（kind 3 节点）：MySQL 8.4 业务写场景 → binlog → CDC JSONL（204/204 对账一致）

> 日期：2027-01-02 ｜ 归属：部署设计线（deveco）｜ 性质：**kind 3 节点运行时实测（单 MySQL 实例，本地一次性测试栈）**
> 关联：`docs/adr/ADR-DEPLOY-002-数据可靠性分级与容灾口径.md`（数据面/CDC 口径）；`tests/data-plane/mysql-cdc/`（MySQL 清单 + 业务模拟器 + CDC 消费器）

## 环境与配置（kind `bdp-mysql`，v1.29.2，3 节点）

- 3 节点：`bdp-mysql-control-plane` + `bdp-mysql-worker` + `bdp-mysql-worker2`。
- `tests/data-plane/mysql-cdc/mysql.yaml`：命名空间 `e2e-mysql`，MySQL **8.4.13**（`docker.m.daocloud.io/library/mysql:8.4`），
  启动参数 `--server-id=1 --log-bin=mysql-bin --binlog-format=ROW --binlog-row-image=FULL --gtid-mode=ON --enforce-gtid-consistency=ON --binlog-row-metadata=FULL`；
  readinessProbe `mysqladmin ping`。首次拉镜像 9m38s，重启（换参数）复用节点本地镜像 20s 完成 rollout。
- 业务库 `biz`（三表 `orders` / `order_items` / `payments`）；`workload_sim.py --orders 40 --seed 42`（pymysql 事务提交，DDL 幂等重建）；
  `cdc_reader.py`（pymysqlreplication `BinLogStreamReader`，`blocking=False`，`only_schemas=[biz]`，ROW 事件 → JSONL）。
- 消费路径：`kubectl -n e2e-mysql port-forward svc/mysql 13306:3306` → 本机 Python 经 `127.0.0.1:13306` 连接（root 空密码仅本测试栈）。

## 结果 1：业务写场景产生 204 条 ROW 变更，CDC 消费 204 条且逐维一致

| 维度 | `WORKLOAD_SUMMARY.expected_events`（模拟器期望） | `CDC_SUMMARY`（binlog 实读） | 对账 |
| --- | --- | --- | --- |
| by_op `c` | 137（order_items 84 + orders 40 + payments 13） | 137 | ✅ |
| by_op `u` | 61（orders 61：金额回填 + PAID/CANCELLED 状态流转） | 61 | ✅ |
| by_op `d` | 6（order_items 5 + payments 1） | 6 | ✅ |
| by_table `orders` | 101（40 c + 61 u） | 101 | ✅ |
| by_table `order_items` | 89（84 c + 5 d） | 89 | ✅ |
| by_table `payments` | 14（13 c + 1 d） | 14 | ✅ |
| 总数 / JSONL 行数 | **204** | **204** | ✅ |

- 终态行数：`orders=40`（无删单）、`order_items=79`（84−5）、`payments=12`（13−1），与 DML 计数闭合。

## 结果 2：事件内容为带列名的 before/after 镜像（`binlog-row-metadata=FULL`）

- `c` 事件示例：`{"schema":"biz","table":"orders","op":"c","before":{},"after":{"order_id":1,"customer_id":1040,"status":"CREATED","amount":"0.00"}}`
- `u` 事件示例：`orders.order_id=1` 金额回填（`before.amount=0.00` → `after.amount=29.90`，列名完整）
- `d` 事件示例：`order_items.item_id=70` 删除（`before` 五列完整，`after={}`）、`payments` 删除 1 条（`order_id=33`）

## 发现与修复（实测暴露的模拟器缺陷）

- 首轮（`--orders 16`，配置未含 `binlog-row-metadata=FULL`）出现 **CDC 80 ≠ 期望 81**：`payments` 少 1 个 `d`。
  根因：模拟器在 `i % 11 == 0` 删除 `payments(order_id=i)`，但支付只在 `i % 3 == 0` 生成，`order_id=11` 无支付行 → `DELETE` 匹配 0 行却仍计入期望。修正为 `i % 33 == 0`（`--orders 40` 时 `order_id=33` 真实删除）。
- 首轮事件列为 `UNKNOWN_COL0..`（缺列名元数据）；MySQL 清单补 `--binlog-row-metadata=FULL` 后复测列名与值正确，且 204/204 对账一致。

## 边界（如实登记）

- 本切片只覆盖 **MySQL → binlog → JSONL 文件**；**未接 Kafka / Iceberg / Flink / Spark**（下一批），JSONL 为单机文件非持久 sink。
- CDC 消费端为 port-forward + root 空密码的本地 Python 进程（模拟 CDC 消费端）；非生产级 Debezium/Flink CDC 部署形态，未测断点续传/位点持久化（GTID 已开启但消费器每次从当前位点起读）。
- 单 MySQL 实例（无主从/无 HA），未测高并发/大事务/长事务；不宣称任何 RTO/RPO/SLA 达标或 PR-1 通过。
