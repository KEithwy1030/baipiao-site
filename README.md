# 免费雷达信息差聚合站

每天更新的免费机会聚合：免费试用、免费额度、创业扶持、比赛奖金。数据底本是免费雷达一直在维护的 `opportunities.json`（每天早晚两轮更新），本站只展示，不另建库。

## 重新生成

```bash
python3 scripts/generate.py
```

默认读 `~/workspace/baipiao/opportunities.json`，在仓库根目录生成 `index.html` + `data.json` + 5 个分类页 + `robots.txt` / `sitemap.xml` / `llms.txt`。（2026-12-02 并组：免费档→AI 额度，AI 政策→创业额度。）也可以显式传参：

```bash
python3 scripts/generate.py /path/to/opportunities.json /path/to/outdir
```

生成后提交并推送到 `main`，GitHub Pages 自动上线（推到 main 即上线）。

## 一键生成并推送

```bash
python3 scripts/publish.py
```

生成 + 推到 GitHub（经保险库 GitHub 直调通道，不走明文 token）。

## 规则

- 数据文件只读，绝不改它；本站只展示。
- 每条机会必须点开来源核实过、有来源链接；要身份证、要银行卡的“免费”活动不收。
- v1 不挂广告，不放邀请码和推广链接。
- 部署：GitHub Pages 免费，地址 https://keithwy1030.github.io/baipiao-site/ ；自定义域名 mianfeileida.com（待购买，买下后改 `scripts/generate.py` 里的站地址再发布）。
