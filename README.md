# 免费雷达信息差聚合站

每天更新的免费机会聚合：免费试用、免费额度、创业扶持、比赛奖金。数据底本是免费雷达一直在维护的 `opportunities.json`（每天早晚两轮更新），本站只展示，不另建库。

## 重新生成

```bash
python3 scripts/generate.py
```

默认读 `~/workspace/baipiao/opportunities.json`，在仓库根目录生成 `index.html` + `data.json` + 11 个分类页 + 3 个指南计算器页 + `robots.txt` / `sitemap.xml` / `llms.txt`。（2026-12-02 并组：免费档→AI 额度，AI 政策→创业额度。）也可以显式传参：

```bash
python3 scripts/generate.py /path/to/opportunities.json /path/to/outdir
```

生成只更新本地文件，不会发布。发布前先检查数据和页面改动，并确认当前要发布的目标分支。

## 发布

```bash
python3 scripts/publish.py
```

该脚本会通过 GitHub API 直接更新托管仓库的 `main` 分支并触发上线，也不会检查当前 Git 分支。没有明确发布安排时不要运行。

## 规则

- 数据文件只读，绝不改它；本站只展示。
- 每条机会必须点开来源核实过、有来源链接；要身份证、要银行卡的“免费”活动不收。
- v1 不挂广告，不放邀请码和推广链接。
- 部署：GitHub Pages；自定义域名 `mianfeileida.com` 由根目录 `CNAME` 指向，生成器中的站点地址也设为该域名。
- 获客执行与访客统计：见 [GROWTH_PLAN.md](GROWTH_PLAN.md)。

## 指南与本地验收

scripts/guides.py 维护指南内容、额度、输入范围、预设与独立复核日期。生成器同步生成三个指南及首页、分类页、sitemap、llms 入口。

    python3 scripts/generate.py
    python3 scripts/check_site.py
    node scripts/check_interactions.cjs

检查只用 Python 与 Node.js 标准库，不发网络请求。交互检查执行实际生成脚本，覆盖默认值、预设、无效输入和分享恢复；不替代真实浏览器布局验收。当前容器拒绝 Chromium 启动与端口监听，视觉检查仍待在开发者工作站执行。
