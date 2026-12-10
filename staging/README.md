# 题库待发布暂存区 (staging)

1. 每日北京时间 05:00 定时任务会从免费词典 API 自动抓取少量候选词写入 `staging/vocab.json`（默认 `"reviewed": false`）。
2. 人工校对后将条目改为 `"reviewed": true`（或直接放入其他模块的已审核新题）并推送到 `main`。
3. 自动合并脚本会**先执行完整校验**再提交，且**严格保留所有 `"reviewed": false` 未审核条目**，绝不丢失数据。
