# CI 失效事件记录：ci.yml 自 2026-12-16 起被 GitHub 判为 Invalid workflow

> 日期：2026-12-18 ｜ 分支：`chore/b0-b1-final` ｜ 修复提交：`f7ddf5f4`

## 发现

GitHub Actions API 显示该分支共有 **24 次 run 全部 failure**，且每次 `created_at == updated_at`、
**jobs total_count = 0**（不是某个 job 挂，是 workflow 根本没被加载）。

run 页面注解原文：

```
Invalid workflow file: .github/workflows/ci.yml#L1
(Line: 2813, Col: 13): Unexpected value ''
```

## 根因

`.github/workflows/ci.yml` 第 2813 行是「运行 pytest 集成测试」步骤的 `env:`，
但**只有一行注释、没有任何键值**：

```yaml
        env:
          # B2-b 方案一：karmada 域已退役，不再追加拉起，无对应 env。
```

YAML 解析为 `env: null` → GitHub Actions 校验失败（`Unexpected value ''`），整份 workflow 被拒。
该空块由 `dbec95ab`（2026-12-16 23:10，`chore(b2-b): 方案一——karmada 域整体退役`）引入：
删掉 karmada 相关 env 变量后漏删 `env:` 这一行。

> 注意：本地 PyYAML 能正常解析该文件（`safe_load` 把 null 显示为 None），所以此前
> 本地「YAML 合法」的检查发现不了 GitHub 的 schema 级拒绝——只有在 GitHub 侧看 run 注解才能看到。

## 修复

`f7ddf5f4`：删除空的 `env:` 行，把注释留在步骤层级（不进 mapping），并加注原因。

```
        working-directory: tests/integration
        # B2-b 方案一：karmada 域已退役，不再追加拉起，无对应 env。
        run: |
```

同时扫描全部 `.github/workflows/*.yml`，确认再无 null 的 `env:` / `with:` 等 mapping。

## 修复后的 CI 触发状态（重要）

`ci.yml` 的触发条件是：

- `push` → 仅 `main`、`release/**`（及 tag `v*`）
- `pull_request` → 仅 `main`
- `workflow_dispatch`

`chore/b0-b1-final` **不是** main / release 分支，**也没有开 PR**（`/pulls?head=…` 返回 0 条），
所以修好之后这次 push **不会自动触发 CI**（之前那批 "ci.yml failure" run 是
「文件非法时 GitHub 连过滤器都无法评估、于是对每次 push 都报一条失败」的假象）。
要拿到真实 CI 结论，需要：**从该分支向 main 开 PR**，或由有权限的人
`workflow_dispatch`（本地 ssh 凭据仅能 push；`~/.git-credentials` 里的 HTTPS 凭据已失效，无 API 权限）。

## 附带发现：08:30 / 08:48 两次链路 5/6 FAIL

`reports/e2e/chain-20261218-083005.md` / `chain-20261218-084834.md`（两份未跟踪产物）显示
C 段 `catalog 列出数据库` 返回 401（其余 5 段 PASS）。当时 `起栈耗时 1s`，是复用已有栈的 `--only` 运行。

2026-12-18 19:06 以相同命令复跑（本文件同批提交的 `chain-20261218-190621.md`）：
**6/6 PASS，C 段 200**，未能复现。原因未定；在拿到可复现证据前不应记为已解决。
