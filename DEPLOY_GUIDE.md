# 英语提分中心 V3.3-C 免费远程题库托管部署指南

## 一、方案选型（零费用、免登录读取、支持跨域 CORS）

1. **主数据源：GitHub Pages**
   - 格式：`https://<你的GitHub用户名>.github.io/<仓库名>/manifest.json`
   - 特点：完全免费、原生支持 HTTPS 与 `Access-Control-Allow-Origin: *` 跨域请求、无需用户登录、单文件 HTML（包括安卓 Via 浏览器 `file://` 本地打开）可直接 `fetch` 读取。
2. **备用数据源：jsDelivr CDN（或 Cloudflare Pages）**
   - jsDelivr 格式：`https://cdn.jsdelivr.net/gh/<你的GitHub用户名>/<仓库名>@main/manifest.json`
   - Cloudflare Pages 格式：`https://<项目名>.pages.dev/manifest.json`
   - 特点：当主源在部分地区网络波动或超时时，`V33Net` 会自动切换至备用源；若两者均不可达，自动回退本地缓存或 HTML 内置离线题库。

---

## 二、GitHub Pages 部署步骤（约 5 分钟）

1. 登录 GitHub（若无账号可免费注册），点击右上角 **New repository**。
2. 仓库名填写如 `english-master-bank`，选择 **Public（公开）**（必须公开才能免登录读取），点击 **Create repository**。
3. 将 `remote_bank/` 文件夹内的全部内容（`manifest.json` 与 `modules/` 目录）上传到仓库根目录。
4. 进入仓库 **Settings → Pages**：
   - **Source** 选择 `Deploy from a branch`
   - **Branch** 选择 `main` / `/ (root)`，点击 **Save**。
5. 等待 1~2 分钟后，访问 `https://<你的GitHub用户名>.github.io/english-master-bank/manifest.json`，能看到 JSON 内容即部署成功。

---

## 三、在 HTML 中启用真实远程地址

在 `english_master_v3_2.html` 中找到 `V33Bank` 的 `REMOTE_SOURCES` 配置（默认留空以处于待部署离线安全模式），填入你自己的真实地址即可：

```js
const REMOTE_SOURCES = [
  { id: 'github_pages', name: 'GitHub Pages 主源', manifestUrl: 'https://<你的用户名>.github.io/english-master-bank/manifest.json' },
  { id: 'jsdelivr_cdn', name: 'jsDelivr 备用源', manifestUrl: 'https://cdn.jsdelivr.net/gh/<你的用户名>/english-master-bank@main/manifest.json' }
];
```

---

## 四、后续新增题目与发布流程（无需再改 HTML）

1. 编辑 `modules/*.json` 中的对应模块，**新题目必须设置 `"reviewed": true`**，并递增该模块的 `version`（例如 `2026.12.10.1`）。
2. 在本地运行校验与清单生成脚本：
   ```bash
   python3 validate_bank.py
   ```
   脚本会自动校验 JSON 结构、唯一 ID、答案与选项匹配、填空数量、中文译文与解析完整性，并检测重复题目，最后更新 `manifest.json` 与 `sha256`。
3. 将修改后的 `modules/*.json` 与 `manifest.json` 推送/上传至 GitHub 仓库即可。客户端在每日北京时间 06:00 后首次打开、切回前台或恢复网络时会自动增量更新，并在下一学习日生效。
