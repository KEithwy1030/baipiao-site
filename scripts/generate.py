#!/usr/bin/env python3
"""免费雷达信息差聚合站 · 生成器.

用法: python3 scripts/generate.py [数据文件] [输出目录]
默认数据: ~/workspace/baipiao/opportunities.json
默认输出: 本仓库根目录 (index.html + data.json + 分类页 + robots/sitemap/llms)

数据文件只读,绝不改它. 生成物是纯静态站,上 GitHub Pages(免费,推代码自动上线).
卡片是服务端直出的 HTML,爬虫不跑 JS 也能看到.
"""
import datetime
import html
import json
import os
import sys

# 站地址. 域名买下后改成 https://mianfeileida.com, 再跑一遍生成器 + 发布.
SITE_URL = "https://keithwy1030.github.io/baipiao-site"
SITE_NAME = "免费雷达"
SITE_DESC = "免费试用、免费额度、创业扶持、比赛奖金，每天上新。领之前先看清门槛。"

CAT_LABELS = {
    "ai_credits": "AI 额度", "ai_policy": "AI 政策", "assets": "免费素材",
    "cloud_dev": "云与开发", "contest": "比赛奖金", "creator": "创作者",
    "ending_soon": "即将到期", "finance": "金融消费", "free_tier": "免费档",
    "games": "游戏", "media": "影视媒体", "monitor": "监控运维",
    "referral": "邀请福利", "saas": "SaaS 工具", "small": "小羊毛",
    "startup": "创业额度", "student": "学生", "subsidy": "政府补贴",
    "travel": "出行旅游",
}
# 只给条数够的分类做单页,太薄的页不做(2-3 条的页搜不到也留不住人)
# 2026-12-02 老k点头并组：免费档并进 AI 额度，AI 政策并进创业额度。
# 数据里的旧分类不动，生成时改映射；新条目落在旧分类也会自动并进组。
CAT_MERGE = {"free_tier": "ai_credits", "ai_policy": "startup"}
CAT_PAGES = ["ai_credits", "startup", "contest", "cloud_dev", "media"]


def esc(s):
    return html.escape(str(s or ""), quote=True)


def star(n):
    n = int(n or 0)
    return "★" * n + "☆" * max(0, 5 - n)


def card_html(it):
    b = '<span class="badge">' + esc(it["cat"]) + '</span>'
    if it["expiring"]:
        b += '<span class="badge hot">48 小时内到期</span>'
    b += ('<span class="badge card">要绑卡</span>' if it["needs_card"]
          else '<span class="badge free">免绑卡</span>')
    if it["deadline_label"]:
        b += '<span class="badge">' + esc(it["deadline_label"]) + '</span>'
    h = ('<article class="card" data-cat="' + esc(it["category"])
         + '" data-nocard="' + ("1" if it["needs_card"] else "0")
         + '" data-exp="' + ("1" if it["expiring"] else "0") + '">')
    h += ('<h3><a href="' + esc(it["source_url"])
          + '" target="_blank" rel="noopener">' + esc(it["name"]) + '</a></h3>')
    h += '<div class="badges">' + b + '</div>'
    h += '<div class="stars">' + star(it["stars"]) + '</div>'
    if it["value"]:
        h += '<p><b>' + esc(it["value"]) + '</b></p>'
    if it["what"]:
        h += '<p>' + esc(it["what"]) + '</p>'
    if it["why"]:
        h += '<p class="why">' + esc(it["why"]) + '</p>'
    if it.get("how"):
        h += '<p class="req">怎么领：' + esc(it["how"]) + '</p>'
    if it["requirements"]:
        h += '<p class="req">门槛：' + esc(it["requirements"]) + '</p>'
    if it["warning"]:
        h += '<p class="warn">' + esc(it["warning"]) + '</p>'
    if it["verified_label"]:
        h += '<p class="ver">' + esc(it["verified_label"]) + '</p>'
    h += ('<a class="go" href="' + esc(it["source_url"])
          + '" target="_blank" rel="noopener">去看看 →</a></article>')
    return h


def main():
    data_path = sys.argv[1] if len(sys.argv) > 1 else os.path.expanduser(
        "~/workspace/baipiao/opportunities.json")
    out_dir = sys.argv[2] if len(sys.argv) > 2 else os.path.join(
        os.path.dirname(os.path.abspath(__file__)), "..")
    with open(data_path, encoding="utf-8") as f:
        d = json.load(f)

    updated = datetime.datetime.fromisoformat(d["updated_at"])
    today = updated.strftime("%Y-%m-%d")
    items = []
    for it in d["items"]:
        exp = False
        dl = it.get("deadline")
        if dl:
            try:
                dt = datetime.datetime.fromisoformat(dl)
                exp = 0 < (dt - updated).total_seconds() <= 48 * 3600
            except ValueError:
                exp = False
        cat = CAT_MERGE.get(it.get("category", ""), it.get("category", ""))
        items.append({
            "id": it.get("id", ""), "name": it.get("name", ""),
            "value": it.get("value", ""), "what": it.get("what", ""),
            "why": it.get("why", ""), "how": it.get("how", ""),
            "requirements": it.get("requirements", ""),
            "warning": it.get("warning", ""),
            "category": cat,
            "cat": CAT_LABELS.get(cat, cat),
            "stars": int(it.get("stars") or 0),
            "deadline_label": it.get("deadline_label", ""),
            "expiring": exp, "needs_card": bool(it.get("needs_card")),
            "source_url": it.get("source_url", ""),
            "verified_label": it.get("verified_label", ""),
            "added_at": it.get("added_at", ""),
        })
    # 48 小时内到期排前面,其次星级,其次名字
    items.sort(key=lambda x: (not x["expiring"], -x["stars"], x["name"]))

    claimed = [{
        "name": c.get("name", ""), "value": c.get("value", ""),
        "use": c.get("use", ""), "status": c.get("status", ""),
        "expires": c.get("expires_label", ""),
    } for c in d.get("claimed", [])]
    pending = [{
        "name": p.get("name", ""), "value": p.get("value", ""),
        "status": p.get("status", ""),
    } for p in d.get("pending_applications", [])]

    cats = sorted({(i["category"], i["cat"]) for i in items})
    meta = {
        "version": d.get("version"),
        "updated_label": d.get("updated_at_label") or d.get("updated_at", ""),
        "today": today,
        "total": len(items),
        "nocard": sum(1 for i in items if not i["needs_card"]),
        "expiring": sum(1 for i in items if i["expiring"]),
        "claimed_n": len(claimed),
    }
    payload = {"meta": meta, "cats": [[a, b] for a, b in cats],
               "items": items, "claimed": claimed, "pending": pending}

    with open(os.path.join(out_dir, "data.json"), "w", encoding="utf-8") as f:
        json.dump(payload, f, ensure_ascii=False, indent=1)

    fresh = [i for i in items if i.get("added_at") == today]
    fresh.sort(key=lambda x: -x["stars"])
    cat_items = {}
    for c in CAT_PAGES:
        cat_items[c] = [i for i in items if i["category"] == c]

    # ---- 首页 ----
    if fresh:
        newtoday = ("<h2>今日新上</h2><div>"
                    + "".join(card_html(i) for i in fresh) + "</div>")
    else:
        newtoday = ""
    if claimed:
        claimed_html = "".join(
            '<div class="card"><h3>' + esc(c["name"]) + '</h3><p><b>'
            + esc(c["value"]) + '</b></p>'
            + ('<p class="why">' + esc(c["use"]) + '</p>' if c["use"] else '')
            + ('<p class="req">' + esc(c["status"]) + '</p>' if c["status"] else '')
            + ('<p class="ver">' + esc(c["expires"]) + '</p>' if c["expires"] else '')
            + '</div>' for c in claimed)
    else:
        claimed_html = '<p class="empty">暂无</p>'
    # 首页筛选只留 5 个单页组；小类的东西还在列表里，搜得到、看得到
    chips = ('<button class="chip on" data-c="all">全部</button>'
             + "".join('<button class="chip" data-c="' + c + '">'
                       + esc(CAT_LABELS[c]) + '</button>' for c in CAT_PAGES))
    catlinks = " · ".join(
        '<a href="' + c.replace("_", "-") + '.html">' + CAT_LABELS[c] + '</a>'
        for c in CAT_PAGES)
    top = fresh if fresh else sorted(items, key=lambda x: -x["stars"])[:10]
    jsonld = {"@context": "https://schema.org", "@graph": [
        {"@type": "WebSite", "name": SITE_NAME, "url": SITE_URL + "/",
         "description": SITE_DESC, "inLanguage": "zh-CN"},
        {"@type": "ItemList", "name": "今日新上",
         "itemListElement": [
             {"@type": "ListItem", "position": k + 1,
              "name": i["name"], "url": i["source_url"]}
             for k, i in enumerate(top[:10])]},
    ]}
    html_out = TEMPLATE.replace("__SITE_URL__", SITE_URL)
    html_out = html_out.replace("__UPDATED__", esc(meta["updated_label"]))
    html_out = html_out.replace("__TOTAL__", str(meta["total"]))
    html_out = html_out.replace("__NOCARD__", str(meta["nocard"]))
    html_out = html_out.replace("__EXPIRING__", str(meta["expiring"]))
    html_out = html_out.replace("__CLAIMED_N__", str(meta["claimed_n"]))
    html_out = html_out.replace("__VERSION__", str(meta["version"]))
    html_out = html_out.replace("__JSONLD__",
                                json.dumps(jsonld, ensure_ascii=False))
    html_out = html_out.replace("__NEWTODAY__", newtoday)
    html_out = html_out.replace("__CLAIMED__", claimed_html)
    html_out = html_out.replace("__CHIPS__", chips)
    html_out = html_out.replace("__CATLINKS__", catlinks)
    html_out = html_out.replace("__LIST__",
                                "".join(card_html(i) for i in items))
    html_out = html_out.replace("__COUNT__", "共 %d 条" % len(items))
    with open(os.path.join(out_dir, "index.html"), "w", encoding="utf-8") as f:
        f.write(html_out)

    # ---- 分类页 ----
    for c in CAT_PAGES:
        lst = cat_items[c]
        slug = c.replace("_", "-")
        label = CAT_LABELS[c]
        nc = sum(1 for i in lst if not i["needs_card"])
        ex = sum(1 for i in lst if i["expiring"])
        fr = sum(1 for i in lst if i.get("added_at") == today)
        answer = ("这里是还能领的%s，一共 %d 条，数据截至 %s，每天早晚更新。"
                  "其中 %d 条不用绑卡，%d 条 48 小时内到期。"
                  % (label, len(lst), meta["updated_label"], nc, ex))
        faqs = [
            ("领%s要绑卡吗？" % label,
             "本页 %d 条里 %d 条不用绑卡，%d 条要绑卡；每条卡片上都标了免绑卡还是要绑卡。"
             % (len(lst), nc, len(lst) - nc)),
            ("今天新上了几条%s？" % label,
             ("今天新上 %d 条，都在下面列着。" % fr) if fr else
             "今天暂无新上，明天再来；每天早晚各更新一次。"),
            ("快到期的%s有几条？" % label,
             ("%d 条 48 小时内到期，标着“48 小时内到期”的先领。" % ex)
             if ex else "目前没有 48 小时内到期的。"),
        ]
        page_ld = {"@context": "https://schema.org", "@graph": [
            {"@type": "CollectionPage", "name": label + "免费机会 - " + SITE_NAME,
             "url": SITE_URL + "/" + slug + ".html",
             "description": answer, "inLanguage": "zh-CN"},
            {"@type": "ItemList", "name": label + "免费机会",
             "itemListElement": [
                 {"@type": "ListItem", "position": k + 1,
                  "name": i["name"], "url": i["source_url"]}
                 for k, i in
                 enumerate(sorted(lst, key=lambda x: -x["stars"])[:20])]},
            {"@type": "FAQPage", "mainEntity": [
                {"@type": "Question", "name": q,
                 "acceptedAnswer": {"@type": "Answer", "text": a}}
                for q, a in faqs]},
        ]}
        faq_html = "".join("<h3>" + esc(q) + "</h3><p>" + esc(a) + "</p>"
                           for q, a in faqs)
        others = " · ".join(
            '<a href="' + o.replace("_", "-") + '.html">' + CAT_LABELS[o] + '</a>'
            for o in CAT_PAGES if o != c)
        page = CAT_TEMPLATE.replace("__SITE_URL__", SITE_URL)
        page = page.replace("__SLUG__", slug)
        page = page.replace("__LABEL__", esc(label))
        page = page.replace("__ANSWER__", esc(answer))
        page = page.replace("__DESC__", esc(answer))
        page = page.replace("__UPDATED__", esc(meta["updated_label"]))
        page = page.replace("__TOTAL__", str(len(lst)))
        page = page.replace("__JSONLD__",
                            json.dumps(page_ld, ensure_ascii=False))
        page = page.replace("__FAQ__", faq_html)
        page = page.replace("__LIST__",
                            "".join(card_html(i) for i in lst))
        page = page.replace("__OTHERS__", others)
        with open(os.path.join(out_dir, slug + ".html"), "w",
                  encoding="utf-8") as f:
            f.write(page)

    # ---- robots.txt / sitemap.xml / llms.txt ----
    robots = ("User-agent: *\nAllow: /\n"
              "User-agent: GPTBot\nAllow: /\n"
              "User-agent: OAI-SearchBot\nAllow: /\n"
              "User-agent: ChatGPT-User\nAllow: /\n"
              "User-agent: ClaudeBot\nAllow: /\n"
              "User-agent: PerplexityBot\nAllow: /\n"
              "User-agent: Googlebot\nAllow: /\n"
              "User-agent: Bingbot\nAllow: /\n"
              "Sitemap: " + SITE_URL + "/sitemap.xml\n")
    with open(os.path.join(out_dir, "robots.txt"), "w", encoding="utf-8") as f:
        f.write(robots)
    urls = [(SITE_URL + "/", today, "daily", "1.0")]
    for c in CAT_PAGES:
        urls.append((SITE_URL + "/" + c.replace("_", "-") + ".html",
                     today, "daily", "0.8"))
    sitemap = ('<?xml version="1.0" encoding="UTF-8"?>\n'
               '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n')
    for loc, lm, cf, pr in urls:
        sitemap += ("  <url><loc>%s</loc><lastmod>%s</lastmod>"
                    "<changefreq>%s</changefreq><priority>%s</priority></url>\n"
                    % (loc, lm, cf, pr))
    sitemap += "</urlset>\n"
    with open(os.path.join(out_dir, "sitemap.xml"), "w", encoding="utf-8") as f:
        f.write(sitemap)
    llms = ("# " + SITE_NAME + "\n> " + SITE_DESC
            + "所有条目都点开来源核实过，领之前请先读清要求和截止时间；"
            "要身份证、要银行卡的“免费”活动一律不收。\n")
    if fresh:
        llms += "## 今日新上\n"
        for i in fresh:
            llms += "- [%s](%s): %s\n" % (i["name"], i["source_url"],
                                           i["value"] or i["what"])
    llms += "## 分类\n"
    for c in CAT_PAGES:
        llms += ("- [%s](%s/%s.html): %d 条\n"
                 % (CAT_LABELS[c], SITE_URL, c.replace("_", "-"),
                    len(cat_items[c])))
    llms += ("## 页面\n- [首页](%s/)\n- [数据](%s/data.json)\n"
             % (SITE_URL, SITE_URL))
    with open(os.path.join(out_dir, "llms.txt"), "w", encoding="utf-8") as f:
        f.write(llms)
    print("generated: %d items, %d no-card, %d expiring<48h, %d claimed, "
          "%d cat pages -> %s"
          % (meta["total"], meta["nocard"], meta["expiring"],
             meta["claimed_n"], len(CAT_PAGES), out_dir))


CSS = """*{box-sizing:border-box}body{margin:0;font-family:-apple-system,BlinkMacSystemFont,"PingFang SC","Hiragino Sans GB","Microsoft YaHei",sans-serif;background:#f6f4ef;color:#222;line-height:1.6}
a{color:#1a5fb4}.wrap{max-width:960px;margin:0 auto;padding:0 14px 60px}
header{padding:28px 0 10px}h1{margin:0;font-size:30px;letter-spacing:1px}
.sub{color:#666;margin:6px 0 0;font-size:15px}
.meta{color:#888;font-size:13px;margin-top:8px}
.stats{display:flex;gap:10px;flex-wrap:wrap;margin:16px 0}
.stat{background:#fff;border:1px solid #e5e0d5;border-radius:10px;padding:10px 14px;flex:1;min-width:120px}
.stat b{font-size:22px;display:block}.stat span{color:#888;font-size:13px}
h2{font-size:19px;margin:28px 0 10px;border-left:4px solid #d97706;padding-left:10px}
.bar{position:sticky;top:0;background:#f6f4ef;padding:10px 0;z-index:5}
.bar input{width:100%;padding:11px 12px;font-size:16px;border:1px solid #ccc;border-radius:9px;background:#fff}
.chips{display:flex;gap:8px;flex-wrap:wrap;margin-top:10px}
.chip{border:1px solid #ccc;background:#fff;border-radius:999px;padding:5px 12px;font-size:14px;cursor:pointer}
.chip.on{background:#222;color:#fff;border-color:#222}
.toggles{display:flex;gap:14px;margin-top:10px;font-size:14px;color:#444}
.toggles label{display:flex;align-items:center;gap:5px;cursor:pointer}
.count{color:#888;font-size:13px;margin:12px 0}
.catlinks{color:#888;font-size:14px;margin:4px 0 0}
.card{background:#fff;border:1px solid #e5e0d5;border-radius:12px;padding:16px;margin-bottom:12px}
.card h3{margin:0 0 6px;font-size:17px}.card h3 a{color:#222;text-decoration:none}
.badges{display:flex;gap:6px;flex-wrap:wrap;margin-bottom:8px}
.badge{font-size:12px;border-radius:6px;padding:2px 8px;background:#eef2f7;color:#445}
.badge.hot{background:#fde8e8;color:#b91c1c}
.badge.free{background:#e6f4ea;color:#137333}
.badge.card{background:#fef3c7;color:#92400e}
.card p{margin:6px 0;font-size:14px}
.card .why{color:#555}.card .warn{color:#92400e;background:#fffbeb;border:1px solid #fde68a;border-radius:8px;padding:8px 10px;font-size:13px}
.card .req{color:#666;font-size:13px}.card .ver{color:#999;font-size:12px}
.go{display:inline-block;margin-top:10px;background:#1a5fb4;color:#fff;text-decoration:none;padding:8px 16px;border-radius:9px;font-size:15px}
.stars{color:#d97706;letter-spacing:2px;font-size:13px}
footer{color:#888;font-size:13px;margin-top:36px;border-top:1px solid #e5e0d5;padding-top:16px}
.empty{color:#888;text-align:center;padding:30px 0}
.faq h3{font-size:16px;margin:14px 0 4px}.faq p{margin:4px 0 10px;font-size:14px;color:#444}
"""

TEMPLATE = """<!DOCTYPE html>
<html lang="zh-CN">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>免费雷达 · 每天更新的免费机会</title>
<meta name="description" content="免费试用、免费额度、创业扶持、比赛奖金，每天上新。领之前先看清门槛。">
<link rel="canonical" href="__SITE_URL__/">
<meta property="og:type" content="website">
<meta property="og:title" content="免费雷达 · 每天更新的免费机会">
<meta property="og:description" content="免费试用、免费额度、创业扶持、比赛奖金，每天上新。领之前先看清门槛。">
<meta property="og:url" content="__SITE_URL__/">
<meta name="twitter:card" content="summary">
<script type="application/ld+json">__JSONLD__</script>
<style>""" + CSS + """</style>
</head>
<body>
<div class="wrap">
<header>
<h1>免费雷达</h1>
<p class="sub">免费试用、免费额度、创业扶持、比赛奖金，每天上新。领之前先看清门槛。</p>
<p class="meta">数据截至 __UPDATED__ · v__VERSION__ 版 · 每天早晚更新</p>
</header>
<div class="stats">
<div class="stat"><b>__TOTAL__</b><span>在架机会</span></div>
<div class="stat"><b>__NOCARD__</b><span>不用绑卡</span></div>
<div class="stat"><b>__EXPIRING__</b><span>48 小时内到期</span></div>
<div class="stat"><b>__CLAIMED_N__</b><span>已领到手</span></div>
</div>
<p class="catlinks">分类单页：__CATLINKS__</p>
__NEWTODAY__
<h2>已领到手</h2>
<div id="claimed">__CLAIMED__</div>
<h2>全部机会</h2>
<div class="bar">
<input id="q" type="search" placeholder="搜名字、内容、价值…">
<div class="chips" id="chips">__CHIPS__</div>
<div class="toggles">
<label><input type="checkbox" id="nocard"> 仅看免绑卡</label>
<label><input type="checkbox" id="exp"> 仅看 48 小时内到期</label>
</div>
</div>
<div class="count" id="count">__COUNT__</div>
<div id="list">__LIST__</div>
<footer>
<p>每天早晚更新一次。所有条目都点开来源核实过，领之前请先读清要求和截止时间；要身份证、要银行卡的“免费”活动一律不收。本站不挂广告，不放邀请码和推广链接。</p>
<p>数据仅供参考，额度与规则以来源页面为准。</p>
</footer>
</div>
<script>
var cur = 'all';
var cards = Array.prototype.slice.call(document.querySelectorAll('#list .card'));
var chips = document.getElementById('chips');
chips.addEventListener('click', function(e){
  if(e.target.dataset && e.target.dataset.c){
    cur = e.target.dataset.c;
    chips.querySelectorAll('.chip').forEach(function(x){ x.classList.toggle('on', x.dataset.c === cur); });
    render();
  }
});
function render(){
  var q = (document.getElementById('q').value || '').trim();
  var nc = document.getElementById('nocard').checked;
  var ex = document.getElementById('exp').checked;
  var n = 0;
  cards.forEach(function(el){
    var ok = true;
    if(cur !== 'all' && el.dataset.cat !== cur) ok = false;
    if(nc && el.dataset.nocard === '1') ok = false;
    if(ex && el.dataset.exp !== '1') ok = false;
    if(ok && q && el.textContent.indexOf(q) === -1) ok = false;
    el.style.display = ok ? '' : 'none';
    if(ok) n++;
  });
  document.getElementById('count').textContent = '共 ' + n + ' 条';
}
document.getElementById('q').addEventListener('input', render);
document.getElementById('nocard').addEventListener('change', render);
document.getElementById('exp').addEventListener('change', render);
render();
</script>
</body>
</html>
"""

CAT_TEMPLATE = """<!DOCTYPE html>
<html lang="zh-CN">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>__LABEL__免费机会 - 免费雷达</title>
<meta name="description" content="__DESC__">
<link rel="canonical" href="__SITE_URL__/__SLUG__.html">
<meta property="og:type" content="website">
<meta property="og:title" content="__LABEL__免费机会 - 免费雷达">
<meta property="og:description" content="__DESC__">
<meta property="og:url" content="__SITE_URL__/__SLUG__.html">
<meta name="twitter:card" content="summary">
<script type="application/ld+json">__JSONLD__</script>
<style>""" + CSS + """</style>
</head>
<body>
<div class="wrap">
<header>
<h1>__LABEL__免费机会</h1>
<p class="sub">__ANSWER__</p>
<p class="meta">数据截至 __UPDATED__ · 共 __TOTAL__ 条 · 每天早晚更新</p>
</header>
<div class="faq">
<h2>常见问题</h2>
__FAQ__
</div>
<h2>全部__LABEL__机会</h2>
<div id="list">__LIST__</div>
<footer>
<p><a href="__SITE_URL__/">← 回免费雷达首页</a> · 其他分类：__OTHERS__</p>
<p>所有条目都点开来源核实过，领之前请先读清要求和截止时间；要身份证、要银行卡的“免费”活动一律不收。本站不挂广告，不放邀请码和推广链接。数据仅供参考，额度与规则以来源页面为准。</p>
</footer>
</div>
</body>
</html>
"""

if __name__ == "__main__":
    main()
