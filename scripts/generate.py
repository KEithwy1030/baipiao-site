#!/usr/bin/env python3
"""免费雷达信息差聚合站 · 生成器.

用法: python3 scripts/generate.py [数据文件] [输出目录]
默认数据: ~/workspace/baipiao/opportunities.json
默认输出: 本仓库根目录 (index.html + data.json + 分类页 + robots/sitemap/llms)

数据文件只读,绝不改它. 生成物是纯静态站,上 GitHub Pages(免费,推代码自动上线).
卡片是服务端直出的 HTML,爬虫不跑 JS 也能看到.

设计基线(2026-12-03 改版):
暖纸底 #F7F6F2,墨字 #17181A,品牌深青 #0F4C5C,行动绿 #0E7C5B;
8px 间距(8/16/24/32/48);卡片默认只露标题/价值/来源/标签,详情折叠;
首页先出列表,不做大横幅;过期统一写"截止日期 · 剩几天";
星级已砍掉(标准不明,反而减分);站内黑话(v56/本轮/站内档)不出现.
"""
import datetime
import email.utils
import html
import json
import os
import re
import sys
import xml.etree.ElementTree as ET
from urllib.parse import quote, urlparse

# 站地址. 2026-12-02 域名已买，切到 mianfeileida.com。
SITE_URL = "https://mianfeileida.com"
SITE_NAME = "免费雷达"
HOME_TITLE = "免费试用、限时免费与免费额度，每天更新｜免费雷达"
SITE_DESC = "每天更新免费试用、限时免费、AI 与云服务额度和创业扶持，附来源、申请条件、绑卡要求与截止时间。"

CAT_LABELS = {
    "ai_credits": "AI 额度", "ai_policy": "AI 政策", "assets": "免费素材",
    "cloud_dev": "云与开发", "contest": "比赛奖金", "creator": "创作者",
    "ending_soon": "即将到期", "finance": "金融消费", "free_tier": "免费档",
    "games": "游戏", "media": "影视媒体", "monitor": "监控运维",
    "referral": "邀请福利", "saas": "SaaS 工具", "small": "小羊毛",
    "startup": "创业额度", "student": "学生", "subsidy": "政府补贴",
    "travel": "出行旅游", "cheap_sub": "便宜订阅",
    "other": "其他分类",
}
# 只给条数够的分类做单页,太薄的页不做(2-3 条的页搜不到也留不住人)
# 2026-12-02 老k点头并组：免费档并进 AI 额度，AI 政策并进创业额度。
# 数据里的旧分类不动，生成时改映射；新条目落在旧分类也会自动并进组。
CAT_MERGE = {"free_tier": "ai_credits", "ai_policy": "startup"}
CAT_PAGES = ["ai_credits", "startup", "contest", "cloud_dev", "media",
             "creator", "saas", "subsidy", "student", "cheap_sub"]
CAT_SEO = {
    "ai_credits": ("AI API 免费额度与试用",
                    "整理 AI 模型、API 和工具的免费额度与试用，标注领取方式、绑卡条件和截止时间。"),
    "startup": ("创业公司免费云额度与扶持",
                  "面向初创团队整理云计算、AI 和软件额度及扶持项目，附申请门槛、有效期和来源。"),
    "contest": ("AI 比赛、黑客松与奖金机会",
                  "整理 AI 比赛、黑客松和创作征集的报名条件、奖金或参赛额度与截止时间。"),
    "cloud_dev": ("免费云服务器、GPU 与开发者额度",
                    "整理云服务器、GPU、数据库和开发工具的免费额度，标注绑卡要求与使用限制。"),
    "media": ("影视、视频与媒体免费试用",
                "整理影视媒体、视频制作和内容工具的免费档与限时试用，附适用条件和官方来源。"),
    "creator": ("创作者工具免费额度与权益",
                   "整理适合视频、设计和内容创作的免费工具额度与权益，标注领取条件和有效期。"),
    "saas": ("SaaS 工具免费版与免费试用",
               "整理 SaaS 工具免费档和试用活动，说明功能限制、绑卡要求与取消或到期规则。"),
    "subsidy": ("政府补贴与公共服务申报信息",
                   "整理政府补贴和公共服务活动的申请资格、办理入口与截止时间，具体以主管部门为准。"),
    "student": ("学生免费软件、AI 与开发者权益",
                  "整理学生可申请的软件、AI 和开发者免费权益，标注身份要求、额度与有效期。"),
    "cheap_sub": ("软件与 AI 工具订阅优惠",
                     "整理软件与 AI 工具的订阅优惠，说明适用地区、价格条件和续费规则。"),
    "other": ("其他免费工具、试用与限时优惠",
                "浏览未归入主要专题的免费工具、试用和限时活动，领取前请核对来源页面的资格与规则。"),
}


def esc(s):
    return html.escape("" if s is None else str(s), quote=True)


def json_for_script(value):
    """Serialize JSON safely inside an HTML script element."""
    return json.dumps(value, ensure_ascii=False).replace("<", "\\u003c")


def is_http_url(value):
    if not isinstance(value, str):
        return False
    try:
        parsed = urlparse(value)
    except (TypeError, ValueError):
        return False
    return parsed.scheme.lower() in ("http", "https") and bool(parsed.netloc)


PRIVATE_CONTEXT = re.compile(
    r"我们|我(?:的|已|在|做|没|不|有|没有)|GeoSeen|NameCheck|Awan|电视管家|"
    r"hugo@|kaimomedia[.]com|他在贵州|已领到手|已验通|已实跑|"
    r"余额已确认|掩码|未取回|待提交|卡在 LinkedIn|"
    r"站内档|本轮|v56|雷达扫描|雷达扫源|找客", re.I)
PRIVATE_CREDENTIAL = re.compile(
    r"(?i)(?:(?:[a-z0-9]{1,20}-)?(?:sk|tok|api|key)-[a-z0-9_-]{4,}"
    r"(?:…|[.]{2,}|[*]{2,})[a-z0-9_-]{2,}|"
    r"(?:sk|tok|key|api)[_-][a-z0-9_-]{10,}|"
    r"eyJ[a-zA-Z0-9_-]{20,}|"
    r"(?:key|token|secret).{0,24}(?:[*]{2,}|[.]{3}|…|掩码))")
PRIVATE_EMAIL = re.compile(r"[A-Za-z0-9_.+-]+@[A-Za-z0-9.-]+[.][A-Za-z]{2,}")

def public_text(value):
    """Drop sentence-sized internal notes and credential-like text from public output."""
    text = str(value or "").strip()
    if not text:
        return ""
    sentences = re.split(r"(?<=[。！？；;]) *", text)
    safe = [sentence for sentence in sentences
            if not (PRIVATE_CONTEXT.search(sentence)
                    or PRIVATE_CREDENTIAL.search(sentence)
                    or PRIVATE_EMAIL.search(sentence))]
    return "".join(safe).strip(" ，,；;。！？")


def offer_anchor(item):
    return "offer-" + str(item.get("id") or "")


def verification_status(item):
    label = item.get("verified_label", "")
    if re.search(r"未.*核实|尚未核实|未能核实", label):
        return "未独立核实"
    if "多家交叉核实" in label:
        return "多来源交叉核实"
    if any(term in label for term in ("第三方", "聚合站", "论坛帖", "媒体报道")):
        return "第三方来源"
    if "官方" in label:
        return "官方来源已核实"
    if label.startswith("已核实"):
        return "已核实（说明见详情）"
    if label.startswith("据"):
        return "来源说明见详情"
    return "核实说明见详情"


def feed_pubdate(value, fallback):
    try:
        dt = datetime.datetime.fromisoformat(value)
    except (ValueError, TypeError):
        dt = fallback
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=fallback.tzinfo or datetime.timezone.utc)
    return email.utils.format_datetime(dt)


def write_feed(out_dir, items, updated):
    root = ET.Element("rss", {"version": "2.0"})
    channel = ET.SubElement(root, "channel")
    ET.SubElement(channel, "title").text = "免费雷达：免费试用与免费额度"
    ET.SubElement(channel, "link").text = SITE_URL + "/"
    ET.SubElement(channel, "description").text = (
        "免费试用、免费额度、创业扶持与限时机会更新。")
    ET.SubElement(channel, "language").text = "zh-CN"
    ET.SubElement(channel, "lastBuildDate").text = feed_pubdate(
        updated.isoformat(), updated)
    latest = sorted(items, key=lambda item: item.get("added_at") or "",
                    reverse=True)[:50]
    for item in latest:
        category = item["category"]
        slug = category.replace("_", "-") if category in CAT_PAGES else "other"
        link = SITE_URL + "/" + slug + ".html#" + offer_anchor(item)
        entry = ET.SubElement(channel, "item")
        ET.SubElement(entry, "title").text = item["name"]
        ET.SubElement(entry, "link").text = link
        ET.SubElement(entry, "guid", {"isPermaLink": "true"}).text = link
        ET.SubElement(entry, "pubDate").text = feed_pubdate(
            item.get("added_at"), updated)
        ET.SubElement(entry, "category").text = item["cat"]
        details = [item.get(field, "") for field in
                   ("value", "what", "how", "requirements", "warning",
                    "expiry_text")]
        details = [detail for detail in details if detail]
        details.append("来源页面：" + item["source_url"])
        ET.SubElement(entry, "description").text = " · ".join(details)
    body = ET.tostring(root, encoding="utf-8", xml_declaration=True)
    with open(os.path.join(out_dir, "feed.xml"), "wb") as f:
        f.write(body)


def source_domain(url):
    try:
        host = urlparse(url or "").netloc
    except Exception:
        host = ""
    if host.startswith("www."):
        host = host[4:]
    return host or "来源页"


def expiry_info(it, updated):
    """返回截止显示文案和样式类。"""
    dl = it.get("deadline")
    if dl:
        try:
            dt = datetime.datetime.fromisoformat(dl)
        except (ValueError, TypeError):
            dt = None
        if dt is not None:
            if dt.tzinfo is None:
                dt = dt.replace(tzinfo=updated.tzinfo or datetime.timezone(
                    datetime.timedelta(hours=8)))
            elif updated.tzinfo is not None:
                dt = dt.astimezone(updated.tzinfo)
            secs = (dt - updated).total_seconds()
            if secs <= 0:
                return ("已过期", "expired")
            if dt.date() == updated.date():
                return ("今天截止", "today")
            if secs <= 24 * 3600:
                return ("剩不到 24 小时", "today")
            if secs <= 48 * 3600:
                return ("剩不到 2 天", "soon")
            days = int(secs // 86400)
            return ("截止 %d月%d日 · 剩%d天" % (dt.month, dt.day, days), "")
    lab = (it.get("deadline_label") or "").strip()
    if lab:
        return (lab, "")
    return ("长期", "")


def card_html(it, anchor=False):
    badges = ('<span class="badge free">免绑卡</span>' if not it["needs_card"]
              else '<span class="badge card">要绑卡</span>')
    if it["expiry_cls"]:
        badges += ('<span class="badge ' + it["expiry_cls"] + '">'
                   + esc(it["expiry_text"]) + '</span>')
    elif it["expiry_text"]:
        badges += '<span class="badge">' + esc(it["expiry_text"]) + '</span>'
    anchor_attr = (' id="' + esc(offer_anchor(it)) + '"' if anchor else '')
    h = ('<article class="card"' + anchor_attr
         + ' data-id="' + esc(it["id"]) + '" data-cat="' + esc(it["category"])
         + '" data-nocard="' + ("1" if it["needs_card"] else "0")
         + '" data-exp="' + ("1" if it["expiring"] else "0") + '">')
    h += ('<h3><a href="' + esc(it["source_url"])
          + '" target="_blank" rel="noopener">' + esc(it["name"]) + '</a></h3>')
    if it["value"]:
        h += '<p class="value">' + esc(it["value"]) + '</p>'
    h += ('<p class="meta">' + esc(it["cat"]) + ' · 来源 '
          + esc(it["source_domain"]) + ' · '
          + esc(verification_status(it)) + '</p>')
    h += '<div class="badges">' + badges + '</div>'
    det = ""
    if it["what"]:
        det += '<p>' + esc(it["what"]) + '</p>'
    if it["why"]:
        det += '<p class="why">' + esc(it["why"]) + '</p>'
    if it.get("how"):
        det += '<p class="req">怎么领：' + esc(it["how"]) + '</p>'
    if it["requirements"]:
        det += '<p class="req">门槛：' + esc(it["requirements"]) + '</p>'
    if it["warning"]:
        det += '<p class="warn">' + esc(it["warning"]) + '</p>'
    if it["verified_label"]:
        det += '<p class="ver">' + esc(it["verified_label"]) + '</p>'
    if det:
        h += '<details><summary>展开详情</summary>' + det + '</details>'
    h += ('<a class="go" href="' + esc(it["source_url"])
          + '" target="_blank" rel="noopener">去官网看看 →</a>')
    slug = it["category"] if it["category"] in CAT_PAGES else "other"
    share_url = (SITE_URL + "/" + slug.replace("_", "-") + ".html#"
                 + quote(offer_anchor(it), safe="-_.~"))
    h += ('<button class="share" type="button" data-share-url="'
          + esc(share_url) + '" data-share-title="' + esc(it["name"])
          + '">分享</button></article>')
    return h


def main():
    data_path = sys.argv[1] if len(sys.argv) > 1 else os.path.expanduser(
        "~/workspace/baipiao/opportunities.json")
    out_dir = sys.argv[2] if len(sys.argv) > 2 else os.path.join(
        os.path.dirname(os.path.abspath(__file__)), "..")
    with open(data_path, encoding="utf-8") as f:
        d = json.load(f)

    updated = datetime.datetime.fromisoformat(d["updated_at"])
    if updated.tzinfo is None:
        updated = updated.replace(tzinfo=datetime.timezone(
            datetime.timedelta(hours=8)))
    today = updated.strftime("%Y-%m-%d")
    items = []
    redacted_fields = 0
    for index, it in enumerate(d["items"]):
        source_url = it.get("source_url", "")
        if not is_http_url(source_url):
            raise ValueError(
                "items[%d].source_url must be an absolute HTTP(S) URL" % index)
        cat = CAT_MERGE.get(it.get("category", ""), it.get("category", ""))
        ex_text, ex_cls = expiry_info(it, updated)
        if ex_cls == "expired":
            continue
        public_fields = {}
        for field in ("name", "value", "what", "why", "how",
                      "requirements", "warning", "verified_label"):
            raw = it.get(field, "")
            public_fields[field] = public_text(raw)
            if raw and public_fields[field] != str(raw).strip():
                redacted_fields += 1
        if not public_fields["name"]:
            raise ValueError("items[%d].name has no public-safe text" % index)
        items.append({
            "id": it.get("id", ""), **public_fields,
            "category": cat,
            "cat": CAT_LABELS.get(cat, cat),
            "stars": int(it.get("stars") or 0),
            "deadline_label": it.get("deadline_label", ""),
            "expiry_text": ex_text, "expiry_cls": ex_cls,
            "expiring": ex_cls in ("soon", "today"),
            "needs_card": bool(it.get("needs_card")),
            "source_url": source_url,
            "source_domain": source_domain(source_url),
            "added_at": it.get("added_at", ""),
        })
    # 48 小时内到期排前面,其次最新上架,其次名字
    items.sort(key=lambda x: x["name"])
    items.sort(key=lambda x: x["added_at"] or "", reverse=True)
    items.sort(key=lambda x: not x["expiring"])

    cats = sorted({(i["category"], i["cat"]) for i in items})
    meta = {
        "version": d.get("version"),
        "updated_label": d.get("updated_at_label") or d.get("updated_at", ""),
        "today": today,
        "total": len(items),
        "nocard": sum(1 for i in items if not i["needs_card"]),
        "expiring": sum(1 for i in items if i["expiring"]),
    }
    payload = {"meta": meta, "cats": [[a, b] for a, b in cats],
               "items": items}

    os.makedirs(out_dir, exist_ok=True)
    with open(os.path.join(out_dir, "data.json"), "w", encoding="utf-8") as f:
        json.dump(payload, f, ensure_ascii=False, indent=1)

    fresh = [i for i in items if i.get("added_at") == today]
    expiring_sec = [i for i in items
                    if i["expiring"] and i.get("added_at") != today]
    cat_items = {}
    for c in CAT_PAGES:
        cat_items[c] = [i for i in items if i["category"] == c]
    cat_items["other"] = [i for i in items if i["category"] not in CAT_PAGES]
    page_ids = CAT_PAGES + ["other"]

    # ---- 首页 ----
    if fresh:
        newtoday = ("<h2>今日新增</h2><div class=\"grid\" id=\"freshSec\">"
                    + "".join(card_html(i) for i in fresh) + "</div>")
    else:
        newtoday = ""
    if expiring_sec:
        expsec = ("<h2>即将过期</h2><div class=\"grid\" id=\"expSec\">"
                  + "".join(card_html(i) for i in expiring_sec) + "</div>")
    else:
        expsec = ""
    # 首页只放主分类筛选，小类通过“其他分类”页查看。
    chips = ('<a class="chip on" href="/">全部（%d）</a>' % len(items)
             + "".join(
                 '<a class="chip" href="/' + c.replace("_", "-")
                 + '.html">' + esc(CAT_LABELS[c]) + '（%d）</a>'
                 % len(cat_items[c]) for c in CAT_PAGES)
             + '<a class="chip" href="/other.html">其他分类（%d）</a>'
             % len(cat_items["other"]))
    top = fresh if fresh else items[:10]
    jsonld = {"@context": "https://schema.org", "@graph": [
        {"@type": "WebSite", "name": SITE_NAME, "url": SITE_URL + "/",
         "description": SITE_DESC, "inLanguage": "zh-CN"},
        {"@type": "ItemList", "name": "免费机会",
         "itemListElement": [
             {"@type": "ListItem", "position": k + 1,
              "name": i["name"], "url": i["source_url"]}
             for k, i in enumerate(top[:10])]},
    ]}
    html_out = TEMPLATE.replace("__SITE_URL__", SITE_URL)
    html_out = html_out.replace("__HOME_TITLE__", esc(HOME_TITLE))
    html_out = html_out.replace("__SITE_DESC__", esc(SITE_DESC))
    html_out = html_out.replace("__UPDATED__", esc(meta["updated_label"]))
    html_out = html_out.replace("__EXPIRING__", str(meta["expiring"]))
    html_out = html_out.replace("__FRESH__", str(len(fresh)))
    html_out = html_out.replace("__JSONLD__",
                                json_for_script(jsonld))
    html_out = html_out.replace("__NEWTODAY__", newtoday)
    html_out = html_out.replace("__EXPIRINGSEC__", expsec)
    html_out = html_out.replace("__CHIPS__", chips)
    # 首页只直出最新 120 条控制体积；完整机会在分类页与 data.json。
    html_out = html_out.replace("__LIST__",
                                "".join(card_html(i) for i in items[:120]))
    html_out = html_out.replace(
        "__COUNT__", "共 %d 条 · 首页显示最新 120 条，全部见上方分类页" % len(items))
    html_out = html_out.replace("__TOTAL__", str(len(items)))
    with open(os.path.join(out_dir, "index.html"), "w", encoding="utf-8") as f:
        f.write(html_out)
    write_feed(out_dir, items, updated)

    # ---- 分类页 ----
    for c in page_ids:
        lst = cat_items[c]
        slug = c.replace("_", "-")
        label = CAT_LABELS[c]
        nc = sum(1 for i in lst if not i["needs_card"])
        ex = sum(1 for i in lst if i["expiring"])
        fr = sum(1 for i in lst if i.get("added_at") == today)
        answer = ("这里是还能领的%s，一共 %d 条，数据截至 %s，每天早晚更新。"
                  "其中 %d 条不用绑卡，%d 条 48 小时内到期。"
                  % (label, len(lst), meta["updated_label"], nc, ex))
        seo_heading, seo_description = CAT_SEO[c]
        seo_title = seo_heading + "｜" + SITE_NAME
        seo_description += " 当前收录 %d 条，数据更新至 %s。" % (
            len(lst), meta["updated_label"])
        faqs = [
            ("领%s要绑卡吗？" % label,
             "本页 %d 条里 %d 条不用绑卡，%d 条要绑卡；每条卡片上都标了免绑卡还是要绑卡。"
             % (len(lst), nc, len(lst) - nc)),
            ("今天新上了几条%s？" % label,
             ("今天新上 %d 条，都在下面列着。" % fr) if fr else
             "今天暂无新上。可以浏览现有机会，或订阅 RSS 查看后续更新；每天早晚更新。"),
            ("快到期的%s有几条？" % label,
             ("%d 条 48 小时内到期，标着“剩不到 24 小时”“剩不到 2 天”或“今天截止”的先领。" % ex)
             if ex else "目前没有 48 小时内到期的。"),
        ]
        page_ld = {"@context": "https://schema.org", "@graph": [
            {"@type": "CollectionPage", "name": seo_title,
             "url": SITE_URL + "/" + slug + ".html",
             "description": seo_description, "inLanguage": "zh-CN"},
            {"@type": "ItemList", "name": label + "免费机会",
             "itemListElement": [
                 {"@type": "ListItem", "position": k + 1,
                  "name": i["name"], "url": i["source_url"]}
                 for k, i in enumerate(lst[:20])]},
            {"@type": "FAQPage", "mainEntity": [
                {"@type": "Question", "name": q,
                 "acceptedAnswer": {"@type": "Answer", "text": a}}
                for q, a in faqs]},
        ]}
        faq_html = "".join("<h3>" + esc(q) + "</h3><p>" + esc(a) + "</p>"
                           for q, a in faqs)
        others = " · ".join(
            '<a href="' + o.replace("_", "-") + '.html">' + CAT_LABELS[o] + '</a>'
            for o in page_ids if o != c)
        page = CAT_TEMPLATE.replace("__SITE_URL__", SITE_URL)
        page = page.replace("__SLUG__", slug)
        page = page.replace("__LABEL__", esc(label))
        page = page.replace("__SEO_HEADING__", esc(seo_heading))
        page = page.replace("__SEO_TITLE__", esc(seo_title))
        page = page.replace("__ANSWER__", esc(answer))
        page = page.replace("__DESC__", esc(seo_description))
        page = page.replace("__UPDATED__", esc(meta["updated_label"]))
        page = page.replace("__JSONLD__",
                            json_for_script(page_ld))
        page = page.replace("__FAQ__", faq_html)
        page = page.replace("__LIST__",
                            "".join(card_html(i, anchor=True) for i in lst))
        page = page.replace("__COUNT__", "共 %d 条" % len(lst))
        page = page.replace("__TOTAL__", str(len(lst)))
        page = page.replace("__OTHERS__", others)
        with open(os.path.join(out_dir, slug + ".html"), "w",
                  encoding="utf-8") as f:
            f.write(page)

    # ---- 收录标准页 ----
    std = STANDARDS_TEMPLATE.replace("__SITE_URL__", SITE_URL)
    with open(os.path.join(out_dir, "standards.html"), "w",
              encoding="utf-8") as f:
        f.write(std)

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
    for c in page_ids:
        urls.append((SITE_URL + "/" + c.replace("_", "-") + ".html",
                     today, "daily", "0.8"))
    urls.append((SITE_URL + "/standards.html", today, "weekly", "0.5"))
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
            + "条目标注来源和核实口径；领取前请核对官网的要求与截止时间。\n")
    if fresh:
        llms += "## 今日新上\n"
        for i in fresh:
            llms += "- [%s](%s): %s\n" % (i["name"], i["source_url"],
                                           i["value"] or i["what"])
    llms += "## 分类\n"
    for c in page_ids:
        llms += ("- [%s](%s/%s.html): %d 条\n"
                 % (CAT_LABELS[c], SITE_URL, c.replace("_", "-"),
                    len(cat_items[c])))
    llms += ("## 页面\n- [首页](%s/)\n- [收录标准](%s/standards.html)\n"
             "- [RSS 订阅](%s/feed.xml)\n"
             "- [数据](%s/data.json)\n"
             % (SITE_URL, SITE_URL, SITE_URL, SITE_URL))
    with open(os.path.join(out_dir, "llms.txt"), "w", encoding="utf-8") as f:
        f.write(llms)
    print("generated: %d items, %d no-card, %d expiring<48h, %d fresh today, "
          "%d cat pages, %d internal fields omitted -> %s"
          % (meta["total"], meta["nocard"], meta["expiring"],
             len(fresh), len(page_ids), redacted_fields, out_dir))


CSS = """:root{--bg:#F7F6F2;--card:#fff;--ink:#17181A;--body:#3A3D42;--secondary:#5B5F66;--meta:#6B7280;--line:#E5E2DA;--brand:#0F4C5C;--cta:#0E7C5B;--cta-dk:#0B5C45;--cta-bg:#E6F4EF;--amber:#B45309;--amber-bg:#FEF3C7;--red:#B42318;--red-bg:#FEF3F2}
*{box-sizing:border-box}
body{margin:0;font-family:"Inter","PingFang SC","Hiragino Sans GB","Noto Sans SC","Source Han Sans SC","Microsoft YaHei",sans-serif;background:var(--bg);color:var(--ink);line-height:1.6}
a{color:var(--brand)}
.wrap{max-width:1120px;margin:0 auto;padding:0 16px 64px}
.topbar{position:sticky;top:0;z-index:10;background:var(--bg);border-bottom:1px solid var(--line)}
.topbar-in{max-width:1120px;margin:0 auto;padding:12px 16px;display:flex;align-items:center;gap:16px}
.logo{display:flex;align-items:center;gap:8px;font-size:19px;font-weight:700;color:var(--ink);text-decoration:none;white-space:nowrap}
.logo svg{flex:0 0 auto}
.search{flex:1}
.search input{width:100%;height:44px;padding:0 14px;font-size:16px;border:1px solid #C9C4B8;border-radius:8px;background:#fff;font-family:inherit}
.search input:focus{outline:2px solid var(--brand);outline-offset:0;border-color:var(--brand)}
h1{margin:24px 0 0;font-size:24px;line-height:1.4}
.sub{color:var(--secondary);margin:8px 0 0;font-size:15px;line-height:1.7}
.fresh{font-size:13px;color:var(--meta);margin:16px 0 0}
.fresh b{color:var(--ink)}
h2{font-size:19px;margin:32px 0 16px;border-left:4px solid var(--brand);padding-left:10px}
.chips{display:flex;gap:8px;overflow-x:auto;padding:16px 0 8px;scrollbar-width:none}
.chips::-webkit-scrollbar{display:none}
.chip{display:inline-flex;align-items:center;flex:0 0 auto;height:44px;padding:0 16px;border:1px solid var(--line);background:#fff;border-radius:999px;font-size:14px;cursor:pointer;color:var(--ink);font-family:inherit;text-decoration:none}
.chip.on{background:var(--brand);color:#fff;border-color:var(--brand)}
.toggles{display:flex;gap:8px;flex-wrap:wrap;margin:8px 0 0}
.pill{height:44px;padding:0 16px;border:1px solid var(--line);background:#fff;border-radius:999px;font-size:14px;cursor:pointer;color:var(--ink);font-family:inherit}
.pill.on{background:var(--cta-bg);border-color:var(--cta);color:var(--cta-dk);font-weight:600}
.count{color:var(--meta);font-size:13px;margin:16px 0}
.grid{display:grid;grid-template-columns:1fr;gap:12px}
@media(min-width:760px){.grid{grid-template-columns:1fr 1fr;gap:16px}}
.card{background:var(--card);border:1px solid var(--line);border-radius:12px;padding:16px}
.card:hover{box-shadow:0 2px 12px rgba(0,0,0,.08)}
.card h3{margin:0;font-size:17px;line-height:1.45;font-weight:600}
.card h3 a{color:var(--ink);text-decoration:none}
.card h3 a:hover{color:var(--brand);text-decoration:underline}
.value{font-size:20px;font-weight:700;margin:8px 0 0;font-variant-numeric:tabular-nums}
.meta{font-size:13px;color:var(--meta);margin:8px 0 0}
.badges{display:flex;gap:6px;flex-wrap:wrap;margin-top:8px}
.badge{font-size:12px;font-weight:600;border-radius:999px;padding:4px 8px;background:#EEF2F7;color:#445;border:1px solid transparent}
.badge.free{background:var(--cta-bg);color:var(--cta-dk)}
.badge.card{background:var(--amber-bg);color:var(--amber)}
.badge.soon{background:var(--amber-bg);color:var(--amber)}
.badge.today{background:var(--red-bg);color:var(--red)}
.card details{margin-top:8px}
.card summary{cursor:pointer;color:var(--brand);font-size:14px;padding:8px 0}
.card details p{margin:8px 0;font-size:15px;line-height:1.7;color:var(--body)}
.card .why{color:var(--secondary)}
.card .warn{color:var(--amber);background:#FFFBEB;border:1px solid #FDE68A;border-radius:8px;padding:8px 10px;font-size:14px}
.card .req{color:var(--secondary);font-size:14px}
.card .ver{color:var(--meta);font-size:13px}
.go{display:inline-block;margin-top:12px;color:var(--brand);text-decoration:none;font-size:14px;font-weight:600;padding:10px 0}
.go:hover{text-decoration:underline}
.share{margin:12px 0 0 12px;padding:8px 10px;border:1px solid var(--line);border-radius:6px;background:#fff;color:var(--brand);font:inherit;font-size:14px;cursor:pointer}
.share:hover{border-color:var(--brand)}
.more{display:block;width:100%;height:48px;margin:16px 0 0;border:1px solid var(--line);background:#fff;border-radius:8px;font-size:15px;cursor:pointer;color:var(--ink);font-family:inherit}
.more:hover{border-color:var(--brand);color:var(--brand)}
footer{color:var(--meta);font-size:13px;margin-top:48px;border-top:1px solid var(--line);padding-top:16px;line-height:1.7}
footer a{color:var(--brand)}
.empty{color:var(--meta);text-align:center;padding:32px 0}
.faq h3{font-size:16px;margin:16px 0 4px}
.faq p{margin:4px 0 8px;font-size:15px;color:var(--body);line-height:1.7}
#top{position:fixed;right:16px;bottom:16px;width:48px;height:48px;border-radius:50%;border:1px solid var(--line);background:#fff;color:var(--ink);font-size:20px;cursor:pointer;box-shadow:0 2px 12px rgba(0,0,0,.12);display:none;z-index:20}
#top.show{display:block}
@media(max-width:480px){h1{font-size:20px}.value{font-size:18px}}
"""

LOGO_SVG = ('<svg width="28" height="28" viewBox="0 0 64 64" aria-hidden="true">'
            '<circle cx="32" cy="32" r="30" fill="#0F4C5C"/>'
            '<circle cx="32" cy="32" r="21" fill="none" stroke="#F7F6F2" stroke-width="3"/>'
            '<circle cx="32" cy="32" r="12" fill="none" stroke="#F7F6F2" stroke-width="3"/>'
            '<line x1="32" y1="32" x2="50" y2="16" stroke="#F7F6F2" stroke-width="3" stroke-linecap="round"/>'
            '<circle cx="50" cy="16" r="3.5" fill="#D97706"/>'
            '<circle cx="32" cy="32" r="4" fill="#F7F6F2"/></svg>')

JS = """
var shown=20, vis=[];
var cards=Array.prototype.slice.call(document.querySelectorAll('#list .card'));
var secCards=[];
['freshSec','expSec'].forEach(function(id){var g=document.getElementById(id); if(g){secCards=secCards.concat(Array.prototype.slice.call(g.querySelectorAll('.card')));}});
var ncBtn=document.getElementById('nocard'), exBtn=document.getElementById('exp');
var nc=false, ex=false;
if(ncBtn){ncBtn.addEventListener('click',function(){nc=!nc; ncBtn.classList.toggle('on',nc); ncBtn.setAttribute('aria-pressed',nc); reset();});}
if(exBtn){exBtn.addEventListener('click',function(){ex=!ex; exBtn.classList.toggle('on',ex); exBtn.setAttribute('aria-pressed',ex); reset();});}
function reset(){shown=20; apply();}
function matches(el,q){
  if(nc&&el.dataset.nocard==='1') return false;
  if(ex&&el.dataset.exp!=='1') return false;
  if(q&&el.textContent.indexOf(q)===-1) return false;
  return true;
}
function apply(){
  var q=(document.getElementById('q').value||'').trim();
  vis=cards.filter(function(el){return matches(el,q);});
  secCards.forEach(function(el){el.style.display=matches(el,q)?'':'none';});
  ['freshSec','expSec'].forEach(function(id){
    var g=document.getElementById(id); if(!g) return;
    var any=false;
    Array.prototype.slice.call(g.querySelectorAll('.card')).forEach(function(el){if(el.style.display!=='none') any=true;});
    var h=g.previousElementSibling;
    if(h&&h.tagName==='H2') h.style.display=any?'':'none';
    g.style.display=any?'':'none';
  });
  paint();
}
function paint(){
  cards.forEach(function(el){el.style.display='none';});
  vis.forEach(function(el,i){ if(i<shown) el.style.display=''; });
  var cnt=document.getElementById('count');
  if(cnt){
    var total=Number(cnt.dataset.total||cards.length);
    var scope=cards.length;
    cnt.textContent=(total>scope?'全站 '+total+' 条；首页仅检索最新 '+scope+' 条，匹配 '+vis.length+' 条':'共 '+vis.length+' 条')
      +(vis.length>shown?'（当前显示 '+Math.min(shown,vis.length)+' 条）':'');
  }
  var nr=document.getElementById('noresult');
  if(nr) nr.style.display = vis.length===0 ? '' : 'none';
  var more=document.getElementById('more');
  if(more) more.style.display = vis.length>shown ? '' : 'none';
}
document.getElementById('q').addEventListener('input',function(){reset();});
document.addEventListener('click',function(event){
  var share=event.target.closest('.share');
  if(share){
    var shareData={title:share.dataset.shareTitle,url:share.dataset.shareUrl};
    var shareCard=share.closest('.card');
    if(shareCard&&typeof gtag==='function'){
      gtag('event','offer_share_click',{
        item_id:shareCard.dataset.id||'',
        category:shareCard.dataset.cat||''
      });
    }
    if(navigator.share){navigator.share(shareData).catch(function(){});}
    else if(navigator.clipboard){
      navigator.clipboard.writeText(shareData.url).then(function(){
        share.textContent='已复制';
        window.setTimeout(function(){share.textContent='分享';},1800);
      }).catch(function(){share.textContent='复制失败';});
    }
    return;
  }
  var subscribe=event.target.closest('a[href="/feed.xml"]');
  if(subscribe&&typeof gtag==='function'){
    gtag('event','rss_feed_open',{page_path:location.pathname});
    return;
  }
  var link=event.target.closest('.card h3 a, .card a.go');
  if(!link||typeof gtag!=='function') return;
  var card=link.closest('.card');
  if(!card) return;
  gtag('event','offer_outbound_click',{
    item_id:card.dataset.id||'',
    category:card.dataset.cat||'',
    destination_domain:new URL(link.href).hostname
  });
});
var more=document.getElementById('more');
if(more){more.addEventListener('click',function(){shown+=20; paint();});}
var topBtn=document.getElementById('top');
window.addEventListener('scroll',function(){ if(topBtn) topBtn.classList.toggle('show', window.scrollY>800); });
if(topBtn){topBtn.addEventListener('click',function(){window.scrollTo({top:0,behavior:'smooth'});});}
var fragmentTarget=null;
if(location.hash){
  try{
    var target=document.getElementById(decodeURIComponent(location.hash.slice(1)));
    var targetIndex=cards.indexOf(target);
    if(targetIndex>=0){
      shown=Math.ceil((targetIndex+1)/20)*20;
      fragmentTarget=target;
    }
  }catch(e){}
}
apply();
if(fragmentTarget) window.setTimeout(function(){fragmentTarget.scrollIntoView();},0);
"""

TEMPLATE = """<!DOCTYPE html>
<html lang="zh-CN">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>__HOME_TITLE__</title>
<meta name="description" content="__SITE_DESC__">
<link rel="canonical" href="__SITE_URL__/">
<link rel="alternate" type="application/rss+xml" title="免费雷达更新" href="__SITE_URL__/feed.xml">
<link rel="icon" type="image/svg+xml" href="/favicon.svg">
<link rel="icon" type="image/png" href="/icon-512.png">
<link rel="apple-touch-icon" href="/icon-512.png">
<meta name="theme-color" content="#F7F6F2">
<meta property="og:type" content="website">
<meta property="og:title" content="__HOME_TITLE__">
<meta property="og:description" content="__SITE_DESC__">
<meta property="og:url" content="__SITE_URL__/">
<meta property="og:image" content="__SITE_URL__/og-image.png">
<meta name="twitter:card" content="summary_large_image">
<meta name="twitter:image" content="__SITE_URL__/og-image.png">
<script type="application/ld+json">__JSONLD__</script>
<style>""" + CSS + """</style>
<script async src="https://www.googletagmanager.com/gtag/js?id=G-6QRF6R7Z25"></script><script>window.dataLayer=window.dataLayer||[];function gtag(){dataLayer.push(arguments);}gtag('js',new Date());gtag('config','G-6QRF6R7Z25');</script>
</head>
<body>
<div class="topbar"><div class="topbar-in">
<a class="logo" href="/">""" + LOGO_SVG + """免费雷达</a>
<div class="search"><input id="q" type="search" placeholder="搜名字、内容、价值…" aria-label="搜索"></div>
</div></div>
<div class="wrap">
<h1>免费试用、限时免费、免费额度与创业扶持</h1>
<p class="fresh">今日新增 <b>__FRESH__</b> 条 · <b>__EXPIRING__</b> 条 48 小时内到期 · 条目标注来源与核实口径 · 数据截至 __UPDATED__ · <a href="/feed.xml">订阅更新</a></p>
<div class="chips" id="chips">__CHIPS__</div>
<div class="toggles">
<button class="pill" id="nocard" type="button" aria-pressed="false">仅看免绑卡</button>
<button class="pill" id="exp" type="button" aria-pressed="false">仅看 48 小时内到期</button>
</div>
__NEWTODAY__
__EXPIRINGSEC__
<h2>全部机会</h2>
<div class="count" id="count" data-total="__TOTAL__">__COUNT__</div>
<div class="grid" id="list">__LIST__</div>
<p class="empty" id="noresult" style="display:none">没找到，换个词试试。</p>
<button class="more" id="more" type="button">加载更多</button>
<footer>
<p>每天早晚更新。条目标注来源和核实口径，领取前请核对官网规则；要身份证、要银行卡的活动不收录。本站不挂广告，不放邀请码和推广链接。</p>
<p><a href="/feed.xml">RSS 订阅</a> · <a href="/standards.html">收录标准</a> · <a href="mailto:hugo@kaimomedia.com">报告过期或错误</a> · 数据仅供参考，额度与规则以来源页面为准。</p>
</footer>
</div>
<button id="top" type="button" aria-label="回到顶部">↑</button>
<script>""" + JS + """</script>
<script>(function(){try{fetch("https://hrqlyfsvhjvggnwksbbs.supabase.co/rest/v1/site_requests",{method:"POST",headers:{"apikey":"eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9.eyJpc3MiOiJzdXBhYmFzZSIsInJlZiI6ImhycWx5ZnN2aGp2Z2dud2tzYmJzIiwicm9sZSI6ImFub24iLCJpYXQiOjE3OTY5MjAxMTUsImV4cCI6MjExMjQ5NjExNX0.AEoTOytPuABEEOxeNewt5uNFExSm9HxKrExr49FlKE4","Authorization":"Bearer eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9.eyJpc3MiOiJzdXBhYmFzZSIsInJlZiI6ImhycWx5ZnN2aGp2Z2dud2tzYmJzIiwicm9sZSI6ImFub24iLCJpYXQiOjE3OTY5MjAxMTUsImV4cCI6MjExMjQ5NjExNX0.AEoTOytPuABEEOxeNewt5uNFExSm9HxKrExr49FlKE4","Content-Type":"application/json","Prefer":"return=minimal"},body:JSON.stringify({site:"mianfeileida.com",path:location.pathname,user_agent:navigator.userAgent,referer:document.referrer||null}),keepalive:true}).catch(function(){});}catch(e){}})();</script>
</body>
</html>
"""

CAT_TEMPLATE = """<!DOCTYPE html>
<html lang="zh-CN">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>__SEO_TITLE__</title>
<meta name="description" content="__DESC__">
<link rel="canonical" href="__SITE_URL__/__SLUG__.html">
<link rel="alternate" type="application/rss+xml" title="免费雷达更新" href="__SITE_URL__/feed.xml">
<link rel="icon" type="image/svg+xml" href="/favicon.svg">
<link rel="icon" type="image/png" href="/icon-512.png">
<link rel="apple-touch-icon" href="/icon-512.png">
<meta name="theme-color" content="#F7F6F2">
<meta property="og:type" content="website">
<meta property="og:title" content="__SEO_TITLE__">
<meta property="og:description" content="__DESC__">
<meta property="og:url" content="__SITE_URL__/__SLUG__.html">
<meta property="og:image" content="__SITE_URL__/og-image.png">
<meta name="twitter:card" content="summary_large_image">
<meta name="twitter:image" content="__SITE_URL__/og-image.png">
<script type="application/ld+json">__JSONLD__</script>
<style>""" + CSS + """</style>
<script async src="https://www.googletagmanager.com/gtag/js?id=G-6QRF6R7Z25"></script><script>window.dataLayer=window.dataLayer||[];function gtag(){dataLayer.push(arguments);}gtag('js',new Date());gtag('config','G-6QRF6R7Z25');</script>
</head>
<body>
<div class="topbar"><div class="topbar-in">
<a class="logo" href="/">""" + LOGO_SVG + """免费雷达</a>
<div class="search"><input id="q" type="search" placeholder="搜名字、内容、价值…" aria-label="搜索"></div>
</div></div>
<div class="wrap">
<h1>__SEO_HEADING__</h1>
<p class="sub">__ANSWER__</p>
<p class="fresh">数据截至 __UPDATED__ · 每天早晚更新</p>
<div class="toggles">
<button class="pill" id="nocard" type="button" aria-pressed="false">仅看免绑卡</button>
<button class="pill" id="exp" type="button" aria-pressed="false">仅看 48 小时内到期</button>
</div>
<div class="count" id="count" data-total="__TOTAL__">__COUNT__</div>
<div class="grid" id="list">__LIST__</div>
<p class="empty" id="noresult" style="display:none">没找到，换个词试试。</p>
<button class="more" id="more" type="button">加载更多</button>
<div class="faq">
<h2>常见问题</h2>
__FAQ__
</div>
<footer>
<p><a href="/">← 回免费雷达首页</a> · 其他分类：__OTHERS__ · <a href="/feed.xml">RSS 订阅</a></p>
<p>条目标注来源与核实口径，领取前请核对官网规则；要身份证、要银行卡的活动不收录。本站不挂广告，不放邀请码和推广链接。数据仅供参考，额度与规则以来源页面为准。</p>
<p><a href="/standards.html">收录标准</a> · <a href="mailto:hugo@kaimomedia.com">报告过期或错误</a></p>
</footer>
</div>
<button id="top" type="button" aria-label="回到顶部">↑</button>
<script>""" + JS + """</script>
<script>(function(){try{fetch("https://hrqlyfsvhjvggnwksbbs.supabase.co/rest/v1/site_requests",{method:"POST",headers:{"apikey":"eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9.eyJpc3MiOiJzdXBhYmFzZSIsInJlZiI6ImhycWx5ZnN2aGp2Z2dud2tzYmJzIiwicm9sZSI6ImFub24iLCJpYXQiOjE3OTY5MjAxMTUsImV4cCI6MjExMjQ5NjExNX0.AEoTOytPuABEEOxeNewt5uNFExSm9HxKrExr49FlKE4","Authorization":"Bearer eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9.eyJpc3MiOiJzdXBhYmFzZSIsInJlZiI6ImhycWx5ZnN2aGp2Z2dud2tzYmJzIiwicm9sZSI6ImFub24iLCJpYXQiOjE3OTY5MjAxMTUsImV4cCI6MjExMjQ5NjExNX0.AEoTOytPuABEEOxeNewt5uNFExSm9HxKrExr49FlKE4","Content-Type":"application/json","Prefer":"return=minimal"},body:JSON.stringify({site:"mianfeileida.com",path:location.pathname,user_agent:navigator.userAgent,referer:document.referrer||null}),keepalive:true}).catch(function(){});}catch(e){}})();</script>
</body>
</html>
"""

STANDARDS_TEMPLATE = """<!DOCTYPE html>
<html lang="zh-CN">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>收录标准 - 免费雷达</title>
<meta name="description" content="免费雷达整理免费试用、免费额度和创业扶持，标注来源与核实口径。">
<link rel="canonical" href="__SITE_URL__/standards.html">
<link rel="alternate" type="application/rss+xml" title="免费雷达更新" href="__SITE_URL__/feed.xml">
<link rel="icon" type="image/svg+xml" href="/favicon.svg">
<link rel="icon" type="image/png" href="/icon-512.png">
<link rel="apple-touch-icon" href="/icon-512.png">
<meta name="theme-color" content="#F7F6F2">
<meta property="og:type" content="website">
<meta property="og:title" content="收录标准 - 免费雷达">
<meta property="og:description" content="免费雷达整理免费试用、免费额度和创业扶持，标注来源与核实口径。">
<meta property="og:url" content="__SITE_URL__/standards.html">
<meta property="og:image" content="__SITE_URL__/og-image.png">
<meta name="twitter:card" content="summary_large_image">
<meta name="twitter:image" content="__SITE_URL__/og-image.png">
<style>""" + CSS + """</style>
<script async src="https://www.googletagmanager.com/gtag/js?id=G-6QRF6R7Z25"></script><script>window.dataLayer=window.dataLayer||[];function gtag(){dataLayer.push(arguments);}gtag('js',new Date());gtag('config','G-6QRF6R7Z25');</script>
</head>
<body>
<div class="topbar"><div class="topbar-in">
<a class="logo" href="/">""" + LOGO_SVG + """免费雷达</a>
</div></div>
<div class="wrap">
<h1>收录标准</h1>
<p class="sub">免费雷达整理免费试用、免费额度和创业扶持，标注来源与核实口径。</p>
<h2>收什么</h2>
<p>免费试用、免费额度、创业扶持、比赛奖金、学生优惠。只整理能找到来源页面、并可说明门槛和截止时间的机会。</p>
<h2>不收什么</h2>
<p>要身份证、要银行卡的“免费”活动一律不收；仅限邀请、要预付押金、核心功能锁在付费后的，也不收。</p>
<h2>怎么核实</h2>
<p>卡片会区分官方来源核实、多来源交叉核实和第三方整理；未能独立核实的条目会明确标注。领取前请以活动官网的资格、价格和截止时间为准。</p>
<h2>过期了怎么办</h2>
<p>到期自动下架，不悄悄留着；每天早晚各更新一次，上新和下架都记在当天的数据里。</p>
<h2>发现错误</h2>
<p>链接打不开、规则变了、已经过期，写信给 <a href="mailto:hugo@kaimomedia.com">hugo@kaimomedia.com</a>，核实后会改。</p>
<footer>
<p><a href="/">← 回免费雷达首页</a> · <a href="/feed.xml">RSS 订阅</a></p>
<p>本站不挂广告，不放邀请码和推广链接。数据仅供参考，额度与规则以来源页面为准。</p>
</footer>
</div>
<script>(function(){try{fetch("https://hrqlyfsvhjvggnwksbbs.supabase.co/rest/v1/site_requests",{method:"POST",headers:{"apikey":"eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9.eyJpc3MiOiJzdXBhYmFzZSIsInJlZiI6ImhycWx5ZnN2aGp2Z2dud2tzYmJzIiwicm9sZSI6ImFub24iLCJpYXQiOjE3OTY5MjAxMTUsImV4cCI6MjExMjQ5NjExNX0.AEoTOytPuABEEOxeNewt5uNFExSm9HxKrExr49FlKE4","Authorization":"Bearer eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9.eyJpc3MiOiJzdXBhYmFzZSIsInJlZiI6ImhycWx5ZnN2aGp2Z2dud2tzYmJzIiwicm9sZSI6ImFub24iLCJpYXQiOjE3OTY5MjAxMTUsImV4cCI6MjExMjQ5NjExNX0.AEoTOytPuABEEOxeNewt5uNFExSm9HxKrExr49FlKE4","Content-Type":"application/json","Prefer":"return=minimal"},body:JSON.stringify({site:"mianfeileida.com",path:location.pathname,user_agent:navigator.userAgent,referer:document.referrer||null}),keepalive:true}).catch(function(){});}catch(e){}})();</script>
</body>
</html>
"""

if __name__ == "__main__":
    main()
