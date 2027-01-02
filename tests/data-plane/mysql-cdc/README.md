# MySQL 业务场景模拟 + binlog CDC（数据面 E2E 第一刀）

在 kind 上起真实 MySQL 8.4（binlog ROW/FULL/GTID），用 `workload_sim.py` 模拟
「下单 → 明细 → 支付 → 取消 → 删除」业务写操作，用 `cdc_reader.py`（pymysqlreplication）
实时消费 binlog，把 ROW 变更转成 JSONL CDC 事件（c/u/d + before/after），并核对事件计数。

## 文件

| 文件 | 说明 |
| --- | --- |
| `mysql.yaml` | 命名空间 `e2e-mysql` + MySQL 8.4 Deployment（开启 binlog ROW/FULL/GTID）+ Service |
| `workload_sim.py` | 业务写场景模拟（orders / order_items / payments），输出 `WORKLOAD_SUMMARY` JSON（预期事件计数） |
| `cdc_reader.py` | binlog CDC 消费器：JSONL 事件 + `CDC_SUMMARY` JSON + `*.summary.json` |
| `requirements.txt` | `pymysql`、`mysql-replication` |

## 步骤

```bash
# 1) 集群 + MySQL（kind 示例，镜像走 docker.m.daocloud.io 源）
kind create cluster --name bdp-mysql --image docker.m.daocloud.io/kindest/node:v1.29.2
kubectl apply -f tests/data-plane/mysql-cdc/mysql.yaml
kubectl -n e2e-mysql rollout status deploy/mysql --timeout=600s

# 2) 端口转发到本地（root 空密码仅用于本测试栈）
kubectl -n e2e-mysql port-forward svc/mysql 13306:3306 &

# 3) 安装依赖（本机任意 Python 3.11+；或按团队镜像源）
python -m pip install -r tests/data-plane/mysql-cdc/requirements.txt

# 4) 先起 CDC 消费器，再运行业务模拟
python tests/data-plane/mysql-cdc/cdc_reader.py --port 13306 --out /tmp/cdc-events.jsonl --idle-timeout 6 &
sleep 3
python tests/data-plane/mysql-cdc/workload_sim.py --port 13306 --orders 16 --seed 42
wait   # cdc_reader 空闲超时后输出 CDC_SUMMARY

# 5) 核对：cdc README 中的 by_op/by_table 应等于 workload 的 expected_events 汇总
```

## 口径与边界

- 本读取器通过端口转发以 `root@127.0.0.1` 读 binlog（等效 CDC 消费端），不是生产级 Debezium/Flink CDC 集群；
  事件只落 JSONL 文件，**尚未接 Kafka / Iceberg**（后续批）。
- MySQL 使用 `MYSQL_ALLOW_EMPTY_PASSWORD=yes`，仅限本地一次性测试栈；不得照搬到共享/生产环境。
- `workload_sim.py` 每次会 DROP/CREATE 三张表（幂等重跑，DDL 不产生行事件）。
