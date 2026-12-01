#!/usr/bin/env python3
"""白嫖雷达信息差聚合站 · 生成器.

用法: python3 scripts/generate.py [数据文件] [输出目录]
默认数据: ~/workspace/baipiao/opportunities.json
默认输出: 本仓库根目录 (index.html + data.json)

数据文件只读,绝不改它. 生成物是纯静态站,上 GitHub Pages(免费,推代码自动上线).
"""
import datetime
import html
import json
import os
import sys

CAT_LABELS = {
    "ai_credits": "AI 额度", "ai_policy": "AI 政策", "assets": "免费素材",
    "cloud_dev": "云与开发", "contest": "比赛奖金", "creator": "创作者",
    "ending_soon": "即将到期", "finance": "金融消费", "free_tier": "免费档",
    "games": "游戏", "media": "影视媒体", "monitor": "监控运维",
    "referral": "邀请福利", "saas": "SaaS 工具", "small": "小羊毛",
    "startup": "创业额度", "student": "学生", "subsidy": "政府补贴",
    "travel": "出行旅游",
}


def esc(s):
    return html.escape(str(s or ""), quote=True)


def main():
    data_path = sys.argv[1] if len(sys.argv) > 1 else os.path.expanduser(
        "~/workspace/baipiao/opportunities.json")
    out_dir = sys.argv[2] if len(sys.argv) > 2 else os.path.join(
        os.path.dirname(os.path.abspath(__file__)), "..")
    with open(data_path, encoding="utf-8") as f:
        d = json.load(f)

    updated = datetime.datetime.fromisoformat(d["updated_at"])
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
        items.append({
            "id": it.get("id", ""), "name": it.get("name", ""),
            "value": it.get("value", ""), "what": it.get("what", ""),
            "why": it.get("why", ""), "requirements": it.get("requirements", ""),
            "warning": it.get("warning", ""),
            "category": it.get("category", ""),
            "cat": CAT_LABELS.get(it.get("category", ""), it.get("category", "")),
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
        "today": updated.strftime("%Y-%m-%d"),
        "total": len(items),
        "nocard": sum(1 for i in items if not i["needs_card"]),
        "expiring": sum(1 for i in items if i["expiring"]),
        "claimed_n": len(claimed),
    }
    payload = {"meta": meta, "cats": [[a, b] for a, b in cats],
               "items": items, "claimed": claimed, "pending": pending}

    with open(os.path.join(out_dir, "data.json"), "w", encoding="utf-8") as f:
        json.dump(payload, f, ensure_ascii=False, indent=1)

    html_out = TEMPLATE.replace("__DATA_JSON__", json.dumps(payload, ensure_ascii=False))
    html_out = html_out.replace("__UPDATED__", esc(meta["updated_label"]))
    html_out = html_out.replace("__TOTAL__", str(meta["total"]))
    html_out = html_out.replace("__NOCARD__", str(meta["nocard"]))
    html_out = html_out.replace("__EXPIRING__", str(meta["expiring"]))
    html_out = html_out.replace("__CLAIMED_N__", str(meta["claimed_n"]))
    html_out = html_out.replace("__VERSION__", str(meta["version"]))
    with open(os.path.join(out_dir, "index.html"), "w", encoding="utf-8") as f:
        f.write(html_out)
    print("generated: %d items, %d no-card, %d expiring<48h, %d claimed -> %s"
          % (meta["total"], meta["nocard"], meta["expiring"], meta["claimed_n"], out_dir))


TEMPLATE = """<!DOCTYPE html>
<html lang="zh-CN">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>白嫖雷达 · 每天更新的免费机会</title>
<meta name="description" content="免费试用、免费额度、创业扶持、比赛奖金，每天上新。领之前先看清门槛。">
<style>
*{box-sizing:border-box}body{margin:0;font-family:-apple-system,BlinkMacSystemFont,"PingFang SC","Hiragino Sans GB","Microsoft YaHei",sans-serif;background:#f6f4ef;color:#222;line-height:1.6}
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
</style>
</head>
<body>
<div class="wrap">
<header>
<h1>白嫖雷达</h1>
<p class="sub">免费试用、免费额度、创业扶持、比赛奖金，每天上新。领之前先看清门槛。</p>
<p class="meta">数据截至 __UPDATED__ · v__VERSION__ 版 · 每天早晚更新</p>
</header>
<div class="stats">
<div class="stat"><b>__TOTAL__</b><span>在架机会</span></div>
<div class="stat"><b>__NOCARD__</b><span>不用绑卡</span></div>
<div class="stat"><b>__EXPIRING__</b><span>48 小时内到期</span></div>
<div class="stat"><b>__CLAIMED_N__</b><span>已领到手</span></div>
</div>
<h2 id="new-h">今日新上</h2>
<div id="newtoday"></div>
<h2>已领到手</h2>
<div id="claimed"></div>
<h2>全部机会</h2>
<div class="bar">
<input id="q" type="search" placeholder="搜名字、内容、价值…">
<div class="chips" id="chips"></div>
<div class="toggles">
<label><input type="checkbox" id="nocard"> 仅看免绑卡</label>
<label><input type="checkbox" id="exp"> 仅看 48 小时内到期</label>
</div>
</div>
<div class="count" id="count"></div>
<div id="list"></div>
<footer>
<p>每天早晚更新一次。所有条目都点开来源核实过，领之前请先读清要求和截止时间；要身份证、要银行卡的“免费”活动一律不收。本站不挂广告，不放邀请码和推广链接。</p>
<p>数据仅供参考，额度与规则以来源页面为准。</p>
</footer>
</div>
<script type="application/json" id="site-data">__DATA_JSON__</script>
<script>
var D = JSON.parse(document.getElementById('site-data').textContent);
var cats = D.cats, items = D.items, cur = 'all';
function star(n){ return '★'.repeat(n) + '☆'.repeat(Math.max(0,5-n)); }
function esc(s){ return String(s||'').replace(/&/g,'&amp;').replace(/</g,'&lt;').replace(/>/g,'&gt;').replace(/"/g,'&quot;'); }
function card(it){
  var b = '<span class="badge">' + esc(it.cat) + '</span>';
  if(it.expiring) b += '<span class="badge hot">48 小时内到期</span>';
  b += it.needs_card ? '<span class="badge card">要绑卡</span>' : '<span class="badge free">免绑卡</span>';
  if(it.deadline_label) b += '<span class="badge">' + esc(it.deadline_label) + '</span>';
  var h = '<div class="card"><h3><a href="' + esc(it.source_url) + '" target="_blank" rel="noopener">' + esc(it.name) + '</a></h3>';
  h += '<div class="badges">' + b + '</div>';
  h += '<div class="stars">' + star(it.stars) + '</div>';
  if(it.value) h += '<p><b>' + esc(it.value) + '</b></p>';
  if(it.what) h += '<p>' + esc(it.what) + '</p>';
  if(it.why) h += '<p class="why">' + esc(it.why) + '</p>';
  if(it.requirements) h += '<p class="req">门槛：' + esc(it.requirements) + '</p>';
  if(it.warning) h += '<p class="warn">' + esc(it.warning) + '</p>';
  if(it.verified_label) h += '<p class="ver">' + esc(it.verified_label) + '</p>';
  h += '<a class="go" href="' + esc(it.source_url) + '" target="_blank" rel="noopener">去看看 →</a></div>';
  return h;
}
var fresh = items.filter(function(it){ return it.added_at && it.added_at === D.meta.today; });
fresh.sort(function(a,b){ return b.stars - a.stars; });
var nh = document.getElementById('new-h'), nd = document.getElementById('newtoday');
if(fresh.length){ nd.innerHTML = fresh.map(card).join(''); }
else { nh.style.display = 'none'; nd.style.display = 'none'; }
document.getElementById('claimed').innerHTML = D.claimed.map(function(c){
  return '<div class="card"><h3>' + esc(c.name) + '</h3><p><b>' + esc(c.value) + '</b></p>'
    + (c.use ? '<p class="why">' + esc(c.use) + '</p>' : '')
    + (c.status ? '<p class="req">' + esc(c.status) + '</p>' : '')
    + (c.expires ? '<p class="ver">' + esc(c.expires) + '</p>' : '') + '</div>';
}).join('') || '<p class="empty">暂无</p>';
var chips = document.getElementById('chips');
chips.innerHTML = '<button class="chip on" data-c="all">全部</button>' + cats.map(function(c){
  return '<button class="chip" data-c="' + esc(c[0]) + '">' + esc(c[1]) + '</button>';
}).join('');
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
  var list = items.filter(function(it){
    if(cur !== 'all' && it.category !== cur) return false;
    if(nc && it.needs_card) return false;
    if(ex && !it.expiring) return false;
    if(q && (it.name + ' ' + it.what + ' ' + it.value + ' ' + (it.why||'')).indexOf(q) === -1) return false;
    return true;
  });
  document.getElementById('count').textContent = '共 ' + list.length + ' 条';
  document.getElementById('list').innerHTML = list.map(card).join('') || '<p class="empty">没有符合的，去掉几个筛选试试</p>';
}
document.getElementById('q').addEventListener('input', render);
document.getElementById('nocard').addEventListener('change', render);
document.getElementById('exp').addEventListener('change', render);
render();
</script>
</body>
</html>
"""

if __name__ == "__main__":
    main()
