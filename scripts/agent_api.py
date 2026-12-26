#!/usr/bin/env python3
"""免费雷达 Agent 数据层生成器(独立脚本,不碰 generate.py 首页结构)。

用法: python3 scripts/agent_api.py
输入: 站点根 data.json(generate.py 已做公开白名单+内部词过滤)
      + ~/workspace/baipiao/opportunities.json(只取 deadline 日期字段)
输出: api/*.json、agents.html、skill.md、feed.json,并给 llms.txt 幂等追加
      Agent 接口段。publish 时须在 generate.py 之后运行本脚本再推送。
"""
import hashlib
import html
import json
import os
import re
import datetime

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SITE = "https://mianfeileida.com"
TZ = datetime.timezone(datetime.timedelta(hours=8))

AMOUNT = re.compile(r"([$¥€])\s?([\d,]+(?:\.\d+)?)")
CUR = {"$": "USD", "¥": "CNY", "€": "EUR"}


def parse_amount(text):
    m = AMOUNT.search(text or "")
    if not m:
        return None, None
    try:
        return float(m.group(2).replace(",", "")), CUR[m.group(1)]
    except ValueError:
        return None, None


def main():
    with open(os.path.join(ROOT, "data.json"), encoding="utf-8") as f:
        data = json.load(f)
    meta, items = data["meta"], data["items"]
    deadlines = {}
    opp_path = os.path.expanduser("~/workspace/baipiao/opportunities.json")
    if os.path.exists(opp_path):
        with open(opp_path, encoding="utf-8") as f:
            for it in json.load(f).get("items", []):
                if it.get("deadline"):
                    deadlines[it["id"]] = it["deadline"]

    # 过期锚定生成时刻(北京时间):不沿用 data.json 生成时可能已过期的标记。
    now = datetime.datetime.now(TZ)

    def expiring_now(i):
        dl = deadlines.get(i["id"]) or i.get("deadline")
        if not dl:
            return False
        try:
            dt = datetime.datetime.fromisoformat(dl)
        except (ValueError, TypeError):
            return False
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=TZ)
        secs = (dt - now).total_seconds()
        return 0 < secs <= 48 * 3600

    def full(i):
        amt, cur = parse_amount(i.get("value") or i.get("name"))
        return {
            "id": i["id"], "title": i["name"],
            "value_text": i.get("value", ""),
            "value_amount": amt, "currency": cur,
            "category": i["category"], "category_label": i.get("cat", ""),
            "what": i.get("what", ""), "how": i.get("how", ""),
            "requirements": i.get("requirements", ""),
            "warning": i.get("warning", ""),
            "needs_card": bool(i.get("needs_card")),
            "deadline": deadlines.get(i["id"]),
            "deadline_label": i.get("deadline_label", ""),
            "expiry_text": i.get("expiry_text", ""),
            "expiring_48h": expiring_now(i),
            "added_at": i.get("added_at", ""),
            "verified_label": i.get("verified_label", ""),
            "stars": i.get("stars", 0),
            "source_url": i.get("source_url", ""),
            "detail_url": SITE + "/offer/" + i["id"] + "",
        }

    def lite(i):
        r = full(i)
        return {k: r[k] for k in ("id", "title", "value_text",
                "value_amount", "currency", "category", "needs_card",
                "deadline", "expiring_48h", "added_at", "detail_url",
                "source_url")}

    # today 口径与生成日期一致(北京时间),不锚数据更新日期。
    today = now.strftime("%Y-%m-%d")
    try:
        week_ago = (datetime.date.fromisoformat(today)
                    - datetime.timedelta(days=7)).isoformat()
    except ValueError:
        week_ago = today
    checksum = hashlib.sha256(
        (str(meta.get("version")) + "|" + ",".join(
            sorted(i["id"] for i in items))).encode()).hexdigest()[:16]
    head = {
        "site": "免费雷达", "site_url": SITE,
        "version": meta.get("version"),
        "generated_at": now.isoformat(timespec="seconds"),
        "data_updated_label": meta.get("updated_label", ""),
        "today": today,
        "today_basis": "生成日期(北京时间)",
        "expiring_basis": "按 generated_at 计算:截止在未来 48 小时内且未过期",
        "total": len(items), "checksum": checksum,
        "docs": SITE + "/agents",
        "poll_advice": "每天 2 次足够(早晚各一);先看 version/checksum 变没变,"
                       "没变不用拉全量。增量用 today/recent,比对 id 去重。",
    }

    api_dir = os.path.join(ROOT, "api")
    os.makedirs(os.path.join(api_dir, "category"), exist_ok=True)
    sizes = {}

    def dump(rel, payload):
        path = os.path.join(ROOT, rel)
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "w", encoding="utf-8") as f:
            json.dump(payload, f, ensure_ascii=False, separators=(",", ":"))
        sizes[rel] = os.path.getsize(path)

    fresh = [i for i in items if i.get("added_at") == today]
    expiring = [i for i in items if expiring_now(i)]
    recent = [i for i in items if (i.get("added_at") or "") >= week_ago]
    cats = {}
    for i in items:
        cats.setdefault(i["category"], []).append(i)

    dump("api/opportunities.json",
         {**head, "count": len(items), "items": [full(i) for i in items]})
    dump("api/opportunities-lite.json",
         {**head, "count": len(items), "items": [lite(i) for i in items]})
    dump("api/today.json",
         {**head, "count": len(fresh), "items": [full(i) for i in fresh]})
    dump("api/expiring.json",
         {**head, "count": len(expiring),
          "items": [full(i) for i in expiring]})
    dump("api/recent.json",
         {**head, "count": len(recent), "since": week_ago,
          "items": [lite(i) for i in recent]})
    cat_index = []
    for cat in sorted(cats):
        slug = cat.replace("_", "-")
        dump("api/category/%s.json" % slug,
             {**head, "category": cat, "count": len(cats[cat]),
              "items": [full(i) for i in cats[cat]]})
        cat_index.append({"category": cat, "count": len(cats[cat]),
                          "url": SITE + "/api/category/%s.json" % slug})
    dump("api/index.json", {**head, "endpoints": [
        {"url": SITE + "/api/today.json", "desc": "今日新增(全字段)"},
        {"url": SITE + "/api/expiring.json", "desc": "48 小时内到期(全字段)"},
        {"url": SITE + "/api/recent.json", "desc": "近 7 天新增(精简字段)"},
        {"url": SITE + "/api/opportunities-lite.json",
         "desc": "全量精简版,适合定期比对"},
        {"url": SITE + "/api/opportunities.json", "desc": "全量全字段"},
        {"url": SITE + "/api/category/<slug>.json", "desc": "按分类"},
        {"url": SITE + "/feed.json", "desc": "JSON Feed 订阅(最新 50 条)"},
        {"url": SITE + "/feed.xml", "desc": "RSS 订阅"},
        {"url": SITE + "/skill.md", "desc": "可下载的 agent 监控指令文件"},
    ], "categories": cat_index,
        "fields": {
            "id": "唯一标识,增量去重用", "title": "标题",
            "value_text": "价值原文", "value_amount": "价值金额(解析值,可能为空)",
            "currency": "币种 USD/CNY/EUR", "category": "分类键",
            "what": "是什么", "how": "怎么领", "requirements": "门槛",
            "warning": "风险提示", "needs_card": "是否要绑卡",
            "deadline": "截止时间 ISO8601(可能为空,以 deadline_label 为准)",
            "expiring_48h": "是否 48 小时内到期",
            "added_at": "上架日期", "verified_label": "核实口径",
            "source_url": "来源/领取链接", "detail_url": "本站详情页"}})

    # JSON Feed
    latest = sorted(items, key=lambda i: i.get("added_at") or "",
                    reverse=True)[:50]
    dump("feed.json", {
        "version": "https://jsonfeed.org/version/1.1",
        "title": "免费雷达:免费试用与免费额度",
        "home_page_url": SITE + "/", "feed_url": SITE + "/feed.json",
        "language": "zh-CN",
        "items": [{
            "id": i["id"], "url": SITE + "/offer/" + i["id"] + "",
            "external_url": i.get("source_url", ""), "title": i["name"],
            "content_text": " · ".join(x for x in (
                i.get("value"), i.get("what"), i.get("how"),
                i.get("requirements")) if x),
            "date_published": (i.get("added_at") or today) + "T00:00:00+08:00",
            "tags": [i.get("cat", i["category"])],
        } for i in latest]})

    write_agents_page(head, len(fresh), len(expiring), cat_index)
    write_skill(head)
    patch_llms(head)
    for rel in sorted(sizes):
        print("%-42s %8d bytes" % (rel, sizes[rel]))
    print("version=%s total=%d fresh=%d expiring=%d checksum=%s"
          % (head["version"], len(items), len(fresh), len(expiring), checksum))


PROMPT_ZH = """帮我长期监控免费雷达(mianfeileida.com),它每天更新免费试用、限时免费和免费额度。
每天早晚各查一次 https://mianfeileida.com/api/today.json 和 https://mianfeileida.com/api/expiring.json。
先比对返回里的 version 和 checksum,和上次一样就不用往下看。
有新条目时,按我的偏好筛选(把这句换成你的:比如只要 AI 额度、云服务和创业扶持,不要游戏和消费券;要绑卡的单独标注),
符合的提醒我:标题、值多少钱、怎么领、要不要绑卡、截止时间、领取链接。
同一条只提醒一次,记住提醒过的 id。48 小时内到期且符合偏好的,优先提醒。
领取前提醒我核对官网要求,不要替我注册、绑卡或付费。"""

PROMPT_EN = """Monitor Free Radar (mianfeileida.com) for me long-term. It publishes free trials,
limited-time freebies and free credits daily.
Twice a day (morning and evening), fetch https://mianfeileida.com/api/today.json
and https://mianfeileida.com/api/expiring.json.
First compare the version and checksum fields with last time; if unchanged, stop.
For new items, filter by my preferences (replace this with yours, e.g. only AI
credits, cloud and startup programs; no games or coupons; flag card-required ones),
and notify me with: title, value, how to claim, card required or not, deadline,
and the claim link. Notify each id only once; remember notified ids.
Prioritize matching items expiring within 48 hours.
Remind me to verify requirements on the official site before claiming.
Never register, add a card, or pay on my behalf."""


def write_skill(head):
    body = """# 免费雷达监控 skill

让你的 agent 定期监控 https://mianfeileida.com 的免费试用、限时免费与免费额度,
有符合主人偏好的新机会就提醒。接口说明:%s/agents

## 触发与频率
- 每天 2 次(早晚各一)足够;本站每天早晚更新,更高频没有新数据。
- 礼貌抓取:单次只拉需要的接口,不要并发刷全量;带正常 User-Agent。

## 步骤
1. 拉 `https://mianfeileida.com/api/today.json` 与
   `https://mianfeileida.com/api/expiring.json`。
2. 比对返回的 `version`/`checksum` 与上次记录;相同则结束,不打扰主人。
3. 新条目按主人偏好筛选(category、needs_card、value_amount、关键词),
   用 `id` 去重,同一条只提醒一次。
4. 提醒内容:标题、value_text、how、needs_card、deadline/deadline_label、
   source_url。48 小时内到期(expiring_48h=true)优先。
5. 领取前提醒主人核对官网;不替主人注册、绑卡、付费。

## 接口
- 今日新增 /api/today.json · 48 小时内到期 /api/expiring.json
- 近 7 天 /api/recent.json · 全量精简 /api/opportunities-lite.json
- 全量 /api/opportunities.json · 分类 /api/category/<slug>.json
- 索引与字段说明 /api/index.json
""" % SITE
    with open(os.path.join(ROOT, "skill.md"), "w", encoding="utf-8") as f:
        f.write(body)


def patch_llms(head):
    path = os.path.join(ROOT, "llms.txt")
    if not os.path.exists(path):
        return
    text = open(path, encoding="utf-8").read()
    marker = "## 给 Agent 的数据接口"
    section = (
        marker + "\n"
        "本站为 agent 准备了机器可读接口,适合定时监控信息差:\n"
        "- [接口索引](%s/api/index.json):全部接口、字段含义、分类清单\n"
        "- [今日新增](%s/api/today.json) · [48 小时内到期](%s/api/expiring.json)"
        " · [近 7 天](%s/api/recent.json)\n"
        "- [全量精简](%s/api/opportunities-lite.json) · [全量](%s/api/opportunities.json)"
        " · 分类 /api/category/<slug>.json\n"
        "- [Agent 接入说明](%s/agents) · [监控 skill 文件](%s/skill.md)"
        " · [JSON Feed](%s/feed.json)\n"
        "轮询建议:每天 2 次;先比对 version/checksum,没变不用拉全量;"
        "增量用 today/recent 并按 id 去重。字段:id、title、value_text、"
        "value_amount、currency、category、how、requirements、needs_card、"
        "deadline、added_at、verified_label、source_url、detail_url。\n"
        % (SITE, SITE, SITE, SITE, SITE, SITE, SITE, SITE, SITE))
    if marker in text:
        text = re.sub(re.escape(marker) + r".*?(?=\n## |\Z)",
                      section.rstrip(), text, flags=re.S)
    else:
        text = text.rstrip() + "\n" + section
    with open(path, "w", encoding="utf-8") as f:
        f.write(text)


def write_agents_page(head, fresh_n, expiring_n, cat_index):
    e = html.escape
    cat_rows = "".join(
        '<li><a href="/api/category/%s.json">%s</a> %d 条</li>'
        % (c["category"].replace("_", "-"), e(c["category"]), c["count"])
        for c in cat_index)
    page = """<!DOCTYPE html>
<html lang="zh-CN"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>给 Agent 用:免费雷达数据接口</title>
<meta name="description" content="免费雷达为 AI agent 准备的机器可读接口:今日新增、48 小时内到期、全量机会 JSON,附可直接复制给 Codex/Muse 的监控指令。">
<link rel="canonical" href="%(site)s/agents">
<link rel="alternate" type="application/rss+xml" title="免费雷达更新" href="%(site)s/feed.xml">
<link rel="alternate" type="application/feed+json" title="免费雷达更新 (JSON Feed)" href="%(site)s/feed.json">
<link rel="icon" type="image/svg+xml" href="/favicon.svg">
<meta name="theme-color" content="#0A4F5C">
<meta property="og:type" content="website">
<meta property="og:title" content="给 Agent 用:免费雷达数据接口">
<meta property="og:description" content="免费雷达为 AI agent 准备的机器可读接口:今日新增、48 小时内到期、全量机会 JSON,附可直接复制给 Codex/Muse 的监控指令。">
<meta property="og:url" content="%(site)s/agents">
<meta property="og:image" content="%(site)s/og-image.png">
<meta name="twitter:card" content="summary_large_image">
<meta name="twitter:title" content="给 Agent 用:免费雷达数据接口">
<meta name="twitter:description" content="免费雷达为 AI agent 准备的机器可读接口:今日新增、48 小时内到期、全量机会 JSON。">
<meta name="twitter:image" content="%(site)s/og-image.png">
<script type="application/ld+json">{"@context":"https://schema.org","@type":"WebPage","name":"给 Agent 用:免费雷达数据接口","description":"免费雷达为 AI agent 准备的机器可读接口:今日新增、48 小时内到期、全量机会 JSON,附可直接复制给 Codex/Muse 的监控指令。","url":"%(site)s/agents","inLanguage":"zh-CN","isPartOf":{"@type":"WebSite","name":"免费雷达","url":"%(site)s/"}}</script>
<style>
:root{--bg:#EEF2F2;--card:#fff;--ink:#12262B;--body:#33474D;--meta:#6E8288;--line:#D8E1E1;--brand:#0A4F5C;--signal:#E4572E;--signal-bg:#FDECE4;--radius:10px}
@media(prefers-color-scheme:dark){:root{--bg:#0C1A1E;--card:#12262B;--ink:#E8F1F1;--body:#C3D4D6;--meta:#7E969B;--line:#234047;--brand:#3FA7B8;--signal:#F0764A;--signal-bg:#3A2318}}
*{box-sizing:border-box}body{margin:0;font-family:"PingFang SC","Hiragino Sans GB","Microsoft YaHei","Noto Sans SC",sans-serif;background:var(--bg);color:var(--ink);line-height:1.6;font-size:15px}
.wrap{max-width:860px;margin:0 auto;padding:28px 16px 64px}
h1{font-size:26px;margin:0 0 6px}h2{font-size:19px;margin:34px 0 10px}
p,li{color:var(--body)}a{color:var(--brand)}
.lead{font-size:16px}.meta{color:var(--meta);font-size:13px}
.card{background:var(--card);border:1px solid var(--line);border-radius:var(--radius);padding:16px 18px;margin:12px 0}
code{font-family:ui-monospace,SFMono-Regular,Menlo,Consolas,monospace;font-size:13px;background:var(--signal-bg);padding:1px 5px;border-radius:4px;word-break:break-all}
pre{white-space:pre-wrap;word-break:break-word;background:var(--card);border:1px solid var(--line);border-radius:var(--radius);padding:16px;font-family:inherit;font-size:14px;color:var(--body)}
table{border-collapse:collapse;width:100%%;font-size:14px}td,th{border-bottom:1px solid var(--line);padding:7px 8px;text-align:left;vertical-align:top}
.num{font-variant-numeric:tabular-nums;font-weight:700;color:var(--signal)}
ul{padding-left:20px}.cats{columns:2}
</style></head><body><main class="wrap">
<h1>给 Agent 用:免费雷达数据接口</h1>
<p class="lead">免费雷达每天更新免费试用、限时免费、AI 与云服务额度和创业扶持。
人看<a href="/">首页</a>,agent 用这里的 JSON 接口定时监控,有新机会就提醒主人。</p>
<p class="meta">当前版本 v%(version)s · 数据更新 %(updated)s · 在架 %(total)d 条 ·
今日新增 <span class="num">%(fresh)d</span> 条 · 48 小时内到期 <span class="num">%(expiring)d</span> 条</p>

<h2>接口清单</h2>
<div class="card"><table>
<tr><th>接口</th><th>用途</th></tr>
<tr><td><code>GET /api/today.json</code></td><td>今日新增,全字段。日常监控拉这个</td></tr>
<tr><td><code>GET /api/expiring.json</code></td><td>48 小时内到期,全字段。优先提醒</td></tr>
<tr><td><code>GET /api/recent.json</code></td><td>近 7 天新增,精简字段。漏查时补</td></tr>
<tr><td><code>GET /api/opportunities-lite.json</code></td><td>全量精简版,适合定期比对</td></tr>
<tr><td><code>GET /api/opportunities.json</code></td><td>全量全字段</td></tr>
<tr><td><code>GET /api/category/&lt;slug&gt;.json</code></td><td>按分类,清单见下</td></tr>
<tr><td><code>GET /api/index.json</code></td><td>接口索引、字段说明、分类清单</td></tr>
<tr><td><code>GET /feed.json</code> · <code>GET /feed.xml</code></td><td>JSON Feed / RSS 订阅,最新 50 条</td></tr>
<tr><td><code>GET /skill.md</code></td><td>可下载的 agent 监控指令文件,装上就能跑</td></tr>
</table></div>

<h2>怎么判断有没有新东西</h2>
<ul>
<li>每个接口都带 <code>version</code>、<code>generated_at</code>、<code>checksum</code>。
先比对 version/checksum,和上次一样就结束,不用拉全量。</li>
<li>增量:拉 today/recent,按 <code>id</code> 和已提醒记录去重,同一条只提醒一次。</li>
<li>频率:每天 2 次足够(本站早晚更新)。礼貌抓取:只拉需要的接口,
不要并发刷全量,带正常 User-Agent,尊重缓存。</li>
</ul>

<h2>字段含义</h2>
<div class="card"><table>
<tr><th>字段</th><th>含义</th></tr>
<tr><td><code>id</code></td><td>唯一标识,去重用</td></tr>
<tr><td><code>title</code> / <code>value_text</code></td><td>标题 / 价值原文</td></tr>
<tr><td><code>value_amount</code> / <code>currency</code></td><td>价值金额与币种(解析值,可能为空)</td></tr>
<tr><td><code>category</code></td><td>分类键,如 ai_credits、startup、cloud_dev</td></tr>
<tr><td><code>what</code> / <code>how</code> / <code>requirements</code></td><td>是什么 / 怎么领 / 门槛</td></tr>
<tr><td><code>needs_card</code></td><td>是否要绑卡(true 要绑,注意自动续费)</td></tr>
<tr><td><code>deadline</code> / <code>deadline_label</code></td><td>截止时间 / 截止说明(以说明为准)</td></tr>
<tr><td><code>expiring_48h</code></td><td>是否 48 小时内到期</td></tr>
<tr><td><code>added_at</code> / <code>verified_label</code></td><td>上架日期 / 核实口径</td></tr>
<tr><td><code>source_url</code> / <code>detail_url</code></td><td>来源领取链接 / 本站详情页</td></tr>
</table></div>

<h2>复制给你的 Agent(中文)</h2>
<p>把下面这段发给你的 Codex、Muse 或其他能跑定时任务的 agent,
它就能替你盯着。偏好那句换成你自己的。</p>
<pre>%(prompt_zh)s</pre>

<h2>Copy to your agent (English)</h2>
<pre>%(prompt_en)s</pre>

<h2>分类接口</h2>
<ul class="cats">%(cats)s</ul>

<p class="meta">领取前请核对官网的要求与截止时间;要绑卡的条目注意自动续费价格。
接口数据与首页同源,每天早晚更新。today 按生成日期(北京时间)计,
48 小时内到期按生成时刻计算,已过期条目不标。</p>
<p class="meta"><a href="/">首页</a> · <a href="/subscribe">订阅更新</a> ·
<a href="/standards">收录标准</a> ·
<a href="https://www.xiaodouzhinan.com/?utm_source=mianfeileida&utm_medium=footer&utm_campaign=sister_site" target="_blank" rel="noopener">小豆指南</a></p>
</main></body></html>
""" % {"site": SITE, "version": head["version"],
       "updated": e(head["data_updated_label"]), "total": head["total"],
       "fresh": fresh_n, "expiring": expiring_n,
       "prompt_zh": e(PROMPT_ZH), "prompt_en": e(PROMPT_EN),
       "cats": cat_rows}
    with open(os.path.join(ROOT, "agents.html"), "w", encoding="utf-8") as f:
        f.write(page)


if __name__ == "__main__":
    main()
