# chain C 段 catalog 401 调查记录（2026-12-18）

> 结论先说：**两次 5/6 FAIL 无法复现，根因未定位**。本文件记录已排除的假设与新增的诊断手段。

## 现象

- `reports/e2e/chain-20261218-083005.md` / `chain-20261218-084834.md`：**5/6**
  —— A/B1/B2/D/E 全 PASS，**C. catalog 列出数据库 401**（`分页=False`）；`起栈耗时 1s`（`--only` 复用已有栈）。
- 同一天 04:48 与 19:06 的同命令都是 **6/6**（对照：`chain-20261217-044620.md`、`chain-20261218-190621.md`）。
- 时间线索：08:30 前后 `.git/FETCH_HEAD` 被写成 main `ae571033`（有人 fetch 过 main），除此之外仓库文件无变化。

## 已排除的假设（都有实验）

| 假设 | 实验 | 结果 |
|---|---|---|
| `B4_JWT_SECRET` 被外部环境覆盖成别的值 | `B4_JWT_SECRET=别的值 bash run-chain.sh --only` | **1/6**：B1/B2/C/D/E 全 401（不是只 C）→ 不符。正常未设时 6/6 |
| 栈是 `docker-compose.real-storage.yml` overlay 起的 | `-f docker-compose.yml -f docker-compose.real-storage.yml up` 后 `--only` | **6/6** → 排除 |
| 用了 main 的代码 | main 没有 `scripts/e2e/run-chain.sh`（git diff 显示该脚本只在我们分支） | 排除 |
| compose 的 catalog 环境不同 | 逐行对比 main 与本分支的 catalog 段：完全相同（`JWT_SIGNING_KEY=it-test-jwt-secret-at-least-32-bytes-long`、无 `JWT_ISSUER`） | 排除 |
| catalog 自身代码/镜像变了 | `platform/catalog` 的 auth 中间件最后改动早于 12 月；镜像 `shuqing/catalog:0.1.0` 是 12-17 04:00 构建的同一批，12-17 04:48 曾 6/6 通过 | 排除 |

补充：`platform/catalog/internal/middleware/auth.go` 的 401 只有三条来源
（missing/non-Bearer header、invalid or expired JWT token、invalid JWT claims）；
handler 还有一条 `missing tenant identity`（tenantId claim 为空）。链的 token 带
`tenantId=platform-admin`、`iss=shuqing-bigdata`、HS256、`exp=now+1800`，且同 token 被
encaps-layer / sql-gateway 接受 —— 所以不是整体签名错，也不是缺 Header。

## 未能重放的证据

- 08:30 的 it-catalog 容器日志：容器在 19:52 已被重建（`docker ps -a` 的 CreatedAt=19:52），旧日志随容器删除。
- GitHub Actions 日志/artifact 与 job 日志一样需要认证，拿不到当次 401 响应体。

## 已做的防复发/可诊断改动

- `scripts/e2e/run-chain.sh`：任一 FAIL 时把**响应体片段与 err** 打进终端与报告
  （新增「## 4. 失败诊断（响应体片段）」节）——下次一眼可分清是
  「invalid or expired JWT token」还是「missing tenant identity」。
- 若 `B4_JWT_SECRET` 被外部环境覆盖，脚本启动会显式警告（compose 的 JWT_SIGNING_KEY
  是固定字面值，两者不一致会让带 token 的段全部 401；实测 1/6）。

## 建议的下一步（若再复现）

1. 看报告 §4 的 body：`invalid or expired JWT token` → 查签名/issuer/时间；
   `missing tenant identity` → 查 claim 里 tenantId 是否被剥离。
2. 记下 `docker inspect it-catalog` 的 `JWT_SIGNING_KEY` 长度与非空（不要打印值），
   以及 `date`（时钟偏移）。
3. 在此文件补一条「时间 + 响应体 + 环境」再判。
