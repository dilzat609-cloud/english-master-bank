# 英语提分中心 V3.3.1-D4.2 远程题库部署与运维指南

## 0. D4.2 语法题永久准入规则
- `grammar1`、`grammar2` 只接受 `qualityProfile: "D4.2"`、`formatVersion: 2` 的题目。
- 每个空必须使用英文原形提示词并保存技能标签；中文“动词/介词/连词”等旧式提示不能获准发布。
- 两个语法模块必须持续覆盖动词时态/语态、非谓语和词形变化。
- 每次发布、自动更新、rebase 后发布及安全回滚都必须同时通过 `validate_bank.py --check-only` 和 `tests/simulate_d42_long_term.py`。
- 回滚目标若包含旧式语法题会被门禁拒绝，不会污染 `main`、`published` 或 Pages。
- HTML 只从 D4.2 合格池抽取新题；远程失效、题库耗尽或旧缓存/旧回滚存在时，自动使用内置 D4.2 镜像。历史作答快照仍可回看，但不会重新进入每日新题池。

## 1. 主备双源严格一致性（仅发布已校验版本）
- **主源（GitHub Pages）**：`https://dilzat609-cloud.github.io/english-master-bank/manifest.json`
- **备源（jsDelivr `@published` 分支）**：`https://cdn.jsdelivr.net/gh/dilzat609-cloud/english-master-bank@published/manifest.json`
- 所有推送到 `main` 的改动必须通过 `validate_bank.py --check-only` 后，才由 `.github/workflows/bank-ci-cd.yml` 自动同步到 `published` 分支并部署 GitHub Pages；未通过校验的提交绝不会污染主源或备源。

## 2. 七大模块持续扩充与审核流程（0 付费）
1. 每日北京时间 05:00，Actions 自动调用 `scripts/auto_update_bank.py --fetch-candidates`（基于免费免密钥 Datamuse + FreeDictionaryAPI + MyMemory 按 20 个中考主题动态获取候选词与动词搭配，突破固定 50 词上限）写入 `staging/`（`reviewed: false`）。
2. 如需扩充阅读/完形/语法等 5 个模块，运行：
   `python3 scripts/auto_update_bank.py --scaffold all`
3. 查看与审核待发布条目：
   - 查看待审：`python3 scripts/review_staging.py --list`
   - 校验并批准：`python3 scripts/review_staging.py --approve vocab WD-R-101`
   - 驳回移除：`python3 scripts/review_staging.py --reject vocab WD-R-102`
4. 运行 `python3 scripts/auto_update_bank.py` 即可将全部 `reviewed: true` 条目经全量校验后合并发布，未审核条目完整保留。

## 3. 安全回退机制
- 在 GitHub Actions 手动触发 `Rollback Question Bank`，传入正常历史提交（如 `HEAD~1`）。
- 脚本会先进行正则与 `git rev-parse --verify` 参数校验，共享 `pages-bank-deploy` 并发锁，按整数元组严格单调递增 `bankVersion`，并同步更新 `main`、`published` 分支与 GitHub Pages。
