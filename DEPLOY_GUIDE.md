# 英语提分中心 V3.3 远程题库部署与运维指南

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
