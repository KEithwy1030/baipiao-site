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
import math
import os
import re
import sys
import xml.etree.ElementTree as ET
from urllib.parse import quote, urlparse

try:
    from .guides import GUIDES
except ImportError:
    from guides import GUIDES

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
# 2026-12-25 收录轮：分类页此前只有卡片、与首页重复，Google 13 页「已发现未抓取」。
# 每页加一段独有导语：这类机会给谁、怎么挑、坑在哪，让分类页有区别于首页的正文。
CAT_INTRO = {
    "ai_credits": "这一页收的是 AI 模型和 API 的免费额度：注册送的、每月重置的、限时开放的都有。挑的时候先看三件事：额度是按 Token、按次还是按金额算，有没有过期时间，调用时要不要绑卡。标注「免绑卡」的注册完就能调 API；要绑卡的多数是试用期后自动扣费，领之前先想好到期怎么取消。每条都附了来源页面，额度数字以官网当前页面为准，活动方随时可能下调或关闭新用户领取。",
    "startup": "这一页收的是面向创业团队的云额度、AI 额度和扶持计划，单项价值通常比个人免费档大得多，但门槛也高：多数要求有公司主体、官网或产品链接，有的还要审核材料。申请前先确认自己符合哪一档——个人开发者、已注册公司、拿到融资的团队，入口和额度都不同。额度一般有有效期（常见 12 个月），领到后先规划用在哪，别等过期才想起来。",
    "contest": "这一页收的是 AI 比赛、黑客松和创作征集：奖金、参赛算力额度、获奖权益都算。看一条比赛先看截止时间够不够做完作品，再看参赛资格（个人还是团队、地区限制）和作品归属条款。不少比赛报名即送模型或云额度，不冲奖也能领；但要交报名费、要押金的活动本站不收。临近截止的排在前面，标了剩余天数。",
    "cloud_dev": "这一页收的是云服务器、GPU、数据库和开发工具的免费额度。云厂商的免费档分两种：长期免费档（每月固定额度，用超才收费）和一次性试用金（到期清零）。领之前重点看绑卡要求和超额计费规则——绑了卡又忘了关服务，是这类额度最常见的扣费坑。GPU 类额度通常要排队或审核，标注的领取方式里写了要不要申请。",
    "media": "这一页收的是影视、视频制作和内容工具的免费档与限时试用，包括剪辑、配音、字幕、素材类工具。媒体工具的免费档常见限制是带水印、限导出分辨率或限商用，拿来做正式内容前先确认授权范围。试用型活动注意自动续费：开通时记下到期日，不用就提前取消。",
    "creator": "这一页收的是创作者能直接用上的免费工具额度与平台权益：剪辑、设计、封面、数据分析这类。挑的时候看免费档够不够日常更新频率用，导出有没有水印，素材能不能商用。平台类权益（流量扶持、创作激励）通常有粉丝量或更新频率门槛，卡片里标注了申请条件，不符合就别浪费时间提交。",
    "saas": "这一页收的是 SaaS 工具的免费版和免费试用。免费版适合长期轻量使用，重点看功能和用量上限；试用版功能全但到期要付费或降级，开通前先确认取消路径和到期后数据还在不在。本站标注了每条的限制和到期规则，选工具时优先免绑卡的，试错成本最低。",
    "subsidy": "这一页收的是政府补贴和公共服务申报信息：创业补贴、算力券、培训和扶持项目。补贴类信息时效性最强，资格、材料和截止时间以主管部门原文为准，本站只做整理和入口汇总，申报前务必点开来源核对。多数补贴有属地要求，先确认自己公司或户籍所在地是否在覆盖范围内。",
    "student": "这一页收的是学生能申请的软件、AI 和开发者免费权益。多数要验证学生身份：学校邮箱、学信网或学生证审核，验证方式写在每条的门槛里。学生权益通常按学年或 12 个月续期，毕业后自动失效；额度别囤，趁在校期间用起来。不是学生的不要借身份申请，被查到会封号。",
    "cheap_sub": "这一页收的是软件和 AI 工具的订阅优惠：首月低价、年付折扣、地区价差异。便宜订阅先看三件事：优惠价续费时涨到多少，适用地区和支付方式，取消后权益保留到什么时候。标注了续费规则的以官网为准；需要代充、共享账号的灰色渠道本站不收，只整理官方活动。",
    "other": "这一页收的是没归进主要专题的免费工具、试用和限时活动，品类比较杂，适合随便翻翻找灵感。每条同样标注来源、绑卡要求和截止时间；领取前点开来源页面核对资格与规则，过期或规则变化的活动会及时下架。想按品类找，去首页上方的分类页。",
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
    r"站内档|本轮|v56|雷达扫描|雷达扫源|找客|"
    # 内部编辑备注:给谁挑的、内部评级、收录过程,访客看不懂也不该看
    r"老k|小墨|漏收|大货|只留站|主档|[①②③④⑤]类|不代报名|不代领|"
    r"不推(?!荐)|备查|今早|打法|只作信息差|已推\s*Telegram|"
    r"只进站|只入库|不代申|入库待|先攒清单|补漏|新候选|只标|用户名拟|"
    r"已提交申请|未绑卡未付费|验通|状态待核|口径冲突|报名前须补|链接未补",
    re.I)
PRIVATE_CREDENTIAL = re.compile(
    r"(?i)(?:(?:[a-z0-9]{1,20}-)?(?:sk|tok|api|key)-[a-z0-9_-]{4,}"
    r"(?:…|[.]{2,}|[*]{2,})[a-z0-9_-]{2,}|"
    r"(?:sk|tok|key|api)[_-][a-z0-9_-]{10,}|"
    r"eyJ[a-zA-Z0-9_-]{20,}|"
    r"(?:key|token|secret).{0,24}(?:[*]{2,}|[.]{3}|…|掩码))")
PRIVATE_EMAIL = re.compile(r"[A-Za-z0-9_.+-]+@[A-Za-z0-9.-]+[.][A-Za-z]{2,}")

def _is_private(text):
    return bool(PRIVATE_CONTEXT.search(text)
                or PRIVATE_CREDENTIAL.search(text)
                or PRIVATE_EMAIL.search(text))


def public_text(value):
    """Drop internal notes and credential-like text from public output.

    内部备注常与访客信息挤在同一句里(如「金额够大货线,但前提是已有
    付费账号」),按分句剔除:只删带内部词的分句,干净分句保留。
    """
    text = str(value or "").strip()
    if not text:
        return ""
    text = text.replace("主脑", "编辑")
    # 括号里的内部备注整段去掉,不连累括号外的正文(如标题尾的「(漏收补录)」)
    text = re.sub(r"[（(][^）)]*[）)]",
                  lambda m: "" if _is_private(m.group(0)) else m.group(0),
                  text)
    safe = []
    for sentence in re.split(r"(?<=[。！？；;]) *", text):
        if not sentence.strip():
            continue
        if not _is_private(sentence):
            safe.append(sentence)
            continue
        ending = sentence[-1] if sentence[-1] in "。！？；;" else ""
        clauses = [c for c in sentence.rstrip("。！？；;").split("，")
                   if c.strip() and not _is_private(c)]
        if clauses:
            safe.append("，".join(clauses) + ending)
    out = "".join(safe).strip(" ，,；;。！？")
    out = re.sub(r"[①②③④⑤]+$", "", out).strip()
    while out.count("）") > out.count("（"):
        out = out.replace("）", "", 1)
    return out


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


def card_html(it, anchor=False, fresh=False):
    badges = ""
    if fresh:
        badges += '<span class="badge new">今日新增</span>'
    if it["expiry_cls"]:
        badges += ('<span class="badge ' + it["expiry_cls"] + '">'
                   + esc(it["expiry_text"]) + '</span>')
    elif it["expiry_text"] and it["expiry_text"] != "长期":
        badges += '<span class="badge">' + esc(it["expiry_text"]) + '</span>'
    badges += ('<span class="badge free">免绑卡</span>' if not it["needs_card"]
               else '<span class="badge card">要绑卡</span>')
    anchor_attr = (' id="' + esc(offer_anchor(it)) + '"' if anchor else '')
    h = ('<article class="card"' + anchor_attr
         + ' data-id="' + esc(it["id"]) + '" data-cat="' + esc(it["category"])
         + '" data-nocard="' + ("1" if it["needs_card"] else "0")
         + '" data-exp="' + ("1" if it["expiring"] else "0") + '">')
    h += ('<div class="card-top"><div class="badges">' + badges + '</div>'
          + '<span class="card-cat">' + esc(it["cat"]) + '</span></div>')
    h += ('<h3><a href="/offer/' + esc(it["id"]) + '.html">'
          + esc(it["name"]) + '</a></h3>')
    if it["value"]:
        h += '<p class="value">' + esc(it["value"]) + '</p>'
    h += ('<p class="meta">来源 ' + esc(it["source_domain"]) + ' · '
          + esc(verification_status(it)) + '</p>')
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
    h += '<div class="card-foot">'
    h += ('<a class="go" href="' + esc(it["source_url"])
          + '" target="_blank" rel="noopener">去官网领</a>')
    share_url = SITE_URL + "/offer/" + quote(it["id"], safe="-_.~") + ".html"
    h += ('<button class="share" type="button" data-share-url="'
          + esc(share_url) + '" data-share-title="' + esc(it["name"])
          + '">分享</button></div></article>')
    return h


def guide_inputs_html(inputs):
    return "".join(
        '<label class="guide-input">' + esc(label) + ' <span>' + esc(unit)
        + '</span><input type="number" min="' + str(low)
        + '" max="' + str(high) + '" value="' + str(default)
        + '" step="1" required data-guide-input></label>'
        for label, unit, default, low, high in inputs)


def guide_presets_html(presets):
    return "".join('<button type="button" class="guide-preset" data-values="'
                       + esc(",".join(map(str, values))) + '">' + esc(name)
                       + '</button>' for name, values in presets)


def guide_estimate(guide, values):
    """Render the same default estimate that the browser updates after edits."""
    def number(value):
        return format(value, ",.2f").rstrip("0").rstrip(".")

    results = []
    if guide["calculator"] == "daily_request_capacity":
        limits = [guide["rows"][0][1]] + [
            row[1] / consumption if consumption else math.inf
            for row, consumption in zip(guide["rows"][1:], values[1:])]
        summary = "按此负载每天最多约 %s 次动态请求（当前输入 %s 次）。" % (
            number(math.floor(min(limits))), number(values[0]))
        for limit in limits:
            if math.isinf(limit):
                results.append("不消耗此项额度")
            else:
                results.append("最多 %s 次/天 · %s" % (
                    number(math.floor(limit)),
                    "在额度内" if values[0] <= limit else "超出额度"))
    else:
        demand = math.prod(values)
        if guide["calculator"] == "transcription_hours":
            demand /= 60
            summary = "预计共需转写 %s 小时。" % number(demand)
        else:
            summary = "预计每月搜索 %s 次。" % number(demand)
        for row in guide["rows"]:
            quota = row[1]
            results.append(("够用" if demand <= quota else "超出")
                           + " · 用量 " + number(demand / quota * 100) + "%")
    return summary, results


def guide_rows_html(guide, results):
    return "".join('<tr data-guide-row><th scope="row">' + esc(name)
                   + '</th><td>' + format(quota, ",") + ' ' + esc(
                       ("次", "行", "行")[i] if guide["calculator"] == "daily_request_capacity"
                       else guide["unit"])
                   + '<small>' + esc(period) + '</small></td><td data-result>'
                   + esc(results[i]) + '</td><td>'
                   + esc(note) + '</td><td><a data-guide-source href="' + esc(url)
                   + '" target="_blank" rel="noopener">来源</a></td></tr>'
                   for i, (name, quota, period, note, url) in enumerate(guide["rows"]))


def guide_sections_html(sections):
    return "".join('<h2>' + esc(title) + '</h2>' +
                       "".join('<p>' + esc(p) + '</p>' for p in paragraphs)
                       for title, paragraphs in sections)


def guide_sources_html(sources):
    return " · ".join('<a data-guide-source href="' + esc(url) + '" target="_blank" rel="noopener">'
                         + esc(name) + '</a>' for name, url in sources)


def related_offers_html(related):
    if not related:
        return '<p class="empty">当前数据没有匹配的相关机会。</p>'
    return "".join('<article class="card"><h3><a data-guide-related href="/' + slug
                       + '.html#offer-' + esc(item["id"]) + '">'
                       + esc(item["name"]) + '</a></h3><p class="value">'
                       + esc(item["value"]) + '</p><p class="meta">'
                       + esc(item["cat"]) + ' · ' + esc(item["source_domain"])
                       + '</p></article>' for item, slug in related)


def guide_client_data(slug, guide):
    return {"slug": slug, "calculator": guide["calculator"],
            "unit": guide["unit"],
            "rows": [{"name": row[0], "quota": row[1]}
                       for row in guide["rows"]]}


def guide_cards(guides):
    return "".join('<article class="card"><h3><a data-guide-link="' + esc(slug) + '" href="/' + esc(slug)
                       + '.html">' + esc(guide["heading"]) + '</a></h3>'
                       + '<p class="value">' + esc(guide["teaser"])
                       + '</p><p class="meta">' + esc(guide["short"])
                       + ' · 更新于 ' + esc(guide["reviewed"]) + '</p></article>'
                       for slug, guide in guides.items())


def guide_nav(current=None):
    return ('<nav class="guide-links" aria-label="实用指南">'
            '<span class="gl-label">实用计算器</span>') + "".join(
        '<a data-guide-link="' + esc(slug) + '" href="/' + esc(slug) + '.html"'
        + (' aria-current="page"' if slug == current else '') + '>'
        + esc(guide["short"]) + '计算器</a>' for slug, guide in GUIDES.items()) + '</nav>'


def validate_guides():
    for slug, guide in GUIDES.items():
        if not re.fullmatch(r"[a-z0-9]+(?:-[a-z0-9]+)*", slug):
            raise ValueError("Invalid guide slug: " + slug)
        datetime.date.fromisoformat(guide["reviewed"])
        if guide["calculator"] not in (
                "monthly_requests", "daily_request_capacity", "transcription_hours"):
            raise ValueError("Unknown guide calculator: " + slug)
        if len(guide["inputs"]) != 3:
            raise ValueError("A guide calculator needs three inputs: " + slug)
        for label, unit, default, low, high in guide["inputs"]:
            if not all(type(value) is int for value in (default, low, high)) or not low <= default <= high:
                raise ValueError("Invalid guide input range: " + slug)
        for name, values in guide["presets"]:
            if len(values) != len(guide["inputs"]) or any(
                    type(value) is not int or not field[3] <= value <= field[4]
                    for value, field in zip(values, guide["inputs"])):
                raise ValueError("Invalid guide preset: " + slug)
        if guide["calculator"] == "daily_request_capacity" and len(guide["rows"]) != 3:
            raise ValueError("Daily capacity requires request, read and write quotas: " + slug)
        for name, quota, period, note, url in guide["rows"]:
            if not isinstance(quota, (int, float)) or not math.isfinite(quota) or quota <= 0:
                raise ValueError("Invalid guide quota: " + slug)
            if not is_http_url(url):
                raise ValueError("Invalid guide source URL: " + slug)
        if any(not is_http_url(url) for name, url in guide["sources"]):
            raise ValueError("Invalid guide source URL: " + slug)


def main():
    validate_guides()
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
        ex_text, ex_cls = expiry_info(
            {**it, "deadline_label": public_text(it.get("deadline_label", ""))},
            updated)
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
            "deadline_label": public_text(it.get("deadline_label", "")),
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
        newtoday = ('<h2 class="sec"><span class="dot" aria-hidden="true"></span>今日新增'
                    '<span class="sec-n">%d 条</span></h2><div class="grid" id="freshSec">'
                    % len(fresh)
                    + "".join(card_html(i, fresh=True) for i in fresh) + "</div>")
    else:
        newtoday = ""
    if expiring_sec:
        expsec = ('<h2 class="sec warn-sec">即将过期'
                  '<span class="sec-n">%d 条 · 48 小时内</span></h2><div class="grid" id="expSec">'
                  % len(expiring_sec)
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
    html_out = html_out.replace("__GUIDES__", guide_cards(GUIDES))
    html_out = html_out.replace("__GUIDE_NAV__", guide_nav())
    # 首页只直出 120 条控制体积；完整机会在分类页与 data.json。
    # 今日新增/即将过期已在上方单独成区，下方列表排除这两组避免同卡重复出现。
    shown_ids = {i["id"] for i in fresh} | {i["id"] for i in expiring_sec}
    list_items = [i for i in items if i["id"] not in shown_ids]
    html_out = html_out.replace("__LIST__",
                                "".join(card_html(i) for i in list_items[:120]))
    html_out = html_out.replace(
        "__COUNT__", "共 %d 条 · 下方显示 120 条，全部见上方分类页" % len(items))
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
        # 2026-12-25 访客轮：分类页是主要落点（AI 额度/比赛近半），但顶部此前
        # 没有分类入口、其他分类只在页脚，站内跳转近 24 小时只剩 1 次。
        # 顶部加与首页相同的分类 chips，当前分类高亮。
        cat_chips = ('<a class="chip" href="/">全部（%d）</a>' % len(items)
                     + "".join(
                         '<a class="chip%s" href="/%s.html">%s（%d）</a>'
                         % (" on" if o == c else "", o.replace("_", "-"),
                            esc(CAT_LABELS[o]), len(cat_items[o]))
                         for o in CAT_PAGES)
                     + '<a class="chip%s" href="/other.html">其他分类（%d）</a>'
                     % (" on" if c == "other" else "", len(cat_items["other"])))
        page = CAT_TEMPLATE.replace("__SITE_URL__", SITE_URL)
        page = page.replace("__SLUG__", slug)
        page = page.replace("__LABEL__", esc(label))
        page = page.replace("__SEO_HEADING__", esc(seo_heading))
        page = page.replace("__SEO_TITLE__", esc(seo_title))
        page = page.replace("__ANSWER__", esc(answer))
        page = page.replace("__INTRO__", esc(CAT_INTRO[c]))
        page = page.replace("__DESC__", esc(seo_description))
        page = page.replace("__UPDATED__", esc(meta["updated_label"]))
        page = page.replace("__JSONLD__",
                            json_for_script(page_ld))
        page = page.replace("__FAQ__", faq_html)
        page = page.replace("__LIST__",
                            "".join(card_html(i, anchor=True,
                                              fresh=(i.get("added_at") == today))
                                    for i in lst))
        page = page.replace("__COUNT__", "共 %d 条" % len(lst))
        page = page.replace("__TOTAL__", str(len(lst)))
        page = page.replace("__OTHERS__", others)
        page = page.replace("__CHIPS__", cat_chips)
        page = page.replace("__GUIDES__", guide_cards(GUIDES))
        page = page.replace("__GUIDE_NAV__", guide_nav())
        with open(os.path.join(out_dir, slug + ".html"), "w",
                  encoding="utf-8") as f:
            f.write(page)

    # ---- 收录标准页 ----
    std = STANDARDS_TEMPLATE.replace("__SITE_URL__", SITE_URL)
    with open(os.path.join(out_dir, "standards.html"), "w",
              encoding="utf-8") as f:
        f.write(std)

    sub = SUBSCRIBE_TEMPLATE.replace("__SITE_URL__", SITE_URL)
    with open(os.path.join(out_dir, "subscribe.html"), "w",
              encoding="utf-8") as f:
        f.write(sub)
    manifest = {
        "name": "免费雷达",
        "short_name": "免费雷达",
        "description": "每天更新免费试用、限时免费、AI 与云服务额度和创业扶持。",
        "lang": "zh-CN",
        "start_url": "/?utm_source=homescreen",
        "scope": "/",
        "display": "standalone",
        "background_color": "#EEF2F2",
        "theme_color": "#0A4F5C",
        "icons": [{"src": "/icon-512.png", "sizes": "512x512",
                   "type": "image/png", "purpose": "any"}],
    }
    with open(os.path.join(out_dir, "manifest.webmanifest"), "w",
              encoding="utf-8") as f:
        json.dump(manifest, f, ensure_ascii=False, indent=1)

    item_by_id = {item["id"]: item for item in items}
    for guide_slug, guide in GUIDES.items():
        default_summary, default_results = guide_estimate(
            guide, [field[2] for field in guide["inputs"]])
        related = []
        for item_id in guide["related"]:
            item = item_by_id.get(item_id)
            if item:
                page_slug = item["category"] if item["category"] in CAT_PAGES else "other"
                related.append((item, page_slug.replace("_", "-")))
        page = GUIDE_TEMPLATE.replace("__SITE_URL__", SITE_URL)
        replacements = {
            "__GUIDE_SLUG__": esc(guide_slug),
            "__GUIDE_TITLE__": esc(guide["title"]),
            "__GUIDE_DESCRIPTION__": esc(guide["description"]),
            "__GUIDE_HEADING__": esc(guide["heading"]),
            "__GUIDE_INTRO__": esc(guide["intro"]),
            "__GUIDE_REVIEWED__": esc(guide["reviewed"]),
            "__GUIDE_INPUTS__": guide_inputs_html(guide["inputs"]),
            "__GUIDE_PRESETS__": guide_presets_html(guide["presets"]),
            "__GUIDE_FORMULA__": esc(guide["formula"]),
            "__GUIDE_RESULT__": esc(default_summary),
            "__GUIDE_ROWS__": guide_rows_html(guide, default_results),
            "__GUIDE_HINT__": esc(guide["hint"]),
            "__GUIDE_SECTIONS__": guide_sections_html(guide["sections"]),
            "__GUIDE_SOURCES__": guide_sources_html(guide["sources"]),
            "__GUIDE_RELATED__": related_offers_html(related),
            "__GUIDE_DATA__": json_for_script(guide_client_data(guide_slug, guide)),
            "__GUIDE_NAV__": guide_nav(guide_slug),
            "__GUIDE_JSONLD__": json_for_script({
                "@context": "https://schema.org", "@type": "WebPage",
                "name": guide["title"], "description": guide["description"],
                "url": SITE_URL + "/" + guide_slug + ".html",
                "dateModified": guide["reviewed"], "inLanguage": "zh-CN",
                "isPartOf": {"@type": "WebSite", "name": SITE_NAME, "url": SITE_URL + "/"},
            }),
        }
        for token, value in replacements.items():
            page = page.replace(token, value)
        with open(os.path.join(out_dir, guide_slug + ".html"), "w", encoding="utf-8") as f:
            f.write(page)


    # ---- 每条机会独立页（2026-12-26 长尾收录面：808条此前只有16页）----
    offer_items = [i for i in items if i["name"] and i["value"] and i["what"]
                   and i["how"] and i["requirements"] and i["source_url"]]
    offer_dir = os.path.join(out_dir, "offer")
    os.makedirs(offer_dir, exist_ok=True)
    live_offer_files = set()
    for it in offer_items:
        cat_slug = (it["category"] if it["category"] in CAT_PAGES else "other").replace("_", "-")
        related = [o for o in offer_items
                   if o["category"] == it["category"] and o["id"] != it["id"]][:6]
        rel_html = "".join(card_html(o, fresh=(o.get("added_at") == today))
                           for o in related)
        desc = (it["value"] + "。" + it["what"])[:150]
        title = it["name"] + "｜免费雷达"
        ld = {"@context": "https://schema.org", "@type": "WebPage",
              "name": title, "description": desc,
              "url": SITE_URL + "/offer/" + it["id"] + ".html",
              "inLanguage": "zh-CN",
              "isPartOf": {"@type": "WebSite", "name": SITE_NAME, "url": SITE_URL + "/"}}
        badges = ""
        if it.get("added_at") == today:
            badges += '<span class="badge new">今日新增</span>'
        if it["expiry_cls"]:
            badges += ('<span class="badge ' + it["expiry_cls"] + '">'
                       + esc(it["expiry_text"]) + '</span>')
        badges += ('<span class="badge free">免绑卡</span>' if not it["needs_card"]
                   else '<span class="badge card">要绑卡</span>')
        body = '<section class="offer-panel">'
        body += '<div class="badges">' + badges + '</div>'
        body += '<p class="offer-value">' + esc(it["value"]) + '</p>'
        body += ('<dl class="offer-facts">'
                 '<div><dt>绑卡要求</dt><dd>'
                 + ("要绑卡" if it["needs_card"] else "免绑卡") + '</dd></div>'
                 '<div><dt>截止</dt><dd>' + esc(it["expiry_text"] or "长期")
                 + '</dd></div>'
                 '<div><dt>来源</dt><dd>' + esc(it["source_domain"]) + '</dd></div>'
                 '<div><dt>核实</dt><dd>' + esc(verification_status(it))
                 + '</dd></div></dl>')
        body += ('<a class="go big" href="' + esc(it["source_url"])
                 + '" target="_blank" rel="noopener">去来源页面领取</a>'
                 + '<span class="offer-src">来源：' + esc(it["source_domain"])
                 + '</span></section>')
        body += '<h2>是什么</h2><p>' + esc(it["what"]) + '</p>'
        if it["why"]:
            body += '<p>' + esc(it["why"]) + '</p>'
        body += '<h2>怎么领</h2><p>' + esc(it["how"]) + '</p>'
        body += '<h2>门槛</h2><p>' + esc(it["requirements"]) + '</p>'
        if it["warning"]:
            body += '<h2>注意</h2><p class="warn">' + esc(it["warning"]) + '</p>'
        if it["verified_label"]:
            body += '<p class="ver">' + esc(it["verified_label"]) + '</p>'
        if rel_html:
            body += '<h2>同类推荐</h2><div class="grid">' + rel_html + '</div>'
        page = OFFER_TEMPLATE.replace("__SITE_URL__", SITE_URL)
        page = page.replace("__TITLE__", esc(title))
        page = page.replace("__DESC__", esc(desc))
        page = page.replace("__ID__", esc(it["id"]))
        page = page.replace("__NAME__", esc(it["name"]))
        page = page.replace("__CAT__", esc(it["cat"]))
        page = page.replace("__CAT_SLUG__", cat_slug)
        page = page.replace("__UPDATED__", esc(meta["updated_label"]))
        page = page.replace("__JSONLD__", json_for_script(ld))
        page = page.replace("__BODY__", body)
        fname = it["id"] + ".html"
        live_offer_files.add(fname)
        with open(os.path.join(offer_dir, fname), "w", encoding="utf-8") as f:
            f.write(page)
    for old in os.listdir(offer_dir):
        if old.endswith(".html") and old not in live_offer_files:
            os.remove(os.path.join(offer_dir, old))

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
    urls.append((SITE_URL + "/subscribe.html", today, "monthly", "0.4"))
    for guide_slug, guide in GUIDES.items():
        urls.append((SITE_URL + "/" + guide_slug + ".html",
                     guide["reviewed"], "weekly", "0.7"))
    for it in offer_items:
        urls.append((SITE_URL + "/offer/" + it["id"] + ".html",
                     it["added_at"] or today, "weekly", "0.6"))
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
    llms += "## 实用指南\n"
    for guide_slug, guide in GUIDES.items():
        llms += "- [%s](%s/%s.html): %s\n" % (
            guide["heading"], SITE_URL, guide_slug, guide["description"])
    llms += ("## 页面\n- [首页](%s/)\n- [收录标准](%s/standards.html)\n"
             "- [RSS 订阅](%s/feed.xml)\n"
             "- [数据](%s/data.json)\n"
             % (SITE_URL, SITE_URL, SITE_URL, SITE_URL))
    with open(os.path.join(out_dir, "llms.txt"), "w", encoding="utf-8") as f:
        f.write(llms)
    print("generated: %d offer pages, %d items, %d no-card, %d expiring<48h, %d fresh today, "
          "%d cat pages, %d guides, %d internal fields omitted -> %s"
          % (len(offer_items), meta["total"], meta["nocard"], meta["expiring"],
             len(fresh), len(page_ids), len(GUIDES), redacted_fields, out_dir))


CSS = """:root{--bg:#EEF2F2;--card:#FFFFFF;--ink:#12262B;--body:#33474D;--secondary:#52666C;--meta:#6E8288;--line:#D8E1E1;--line-strong:#B9CACA;--brand:#0A4F5C;--brand-dk:#073A44;--brand-bg:#E0EDED;--signal:#E4572E;--signal-bg:#FDECE4;--cta:#0E7C5B;--cta-dk:#0B5C45;--cta-bg:#E2F2EB;--amber:#9A5B00;--amber-bg:#FBF0D9;--red:#B42318;--red-bg:#FDECEA;--topbar:#0A4F5C;--topbar-ink:#FFFFFF;--btn:#0A4F5C;--btn-hover:#073A44;--radius:10px;--radius-s:6px}
@media(prefers-color-scheme:dark){:root{--bg:#0C1A1E;--card:#12262B;--ink:#E8F1F1;--body:#C3D4D6;--secondary:#9DB4B8;--meta:#7E969B;--line:#234047;--line-strong:#31565F;--brand:#3FA7B8;--brand-dk:#7FC6D2;--brand-bg:#14333B;--signal:#F0764A;--signal-bg:#3A2318;--cta:#3DBB8F;--cta-dk:#6FD3AE;--cta-bg:#123128;--amber:#E0A93E;--amber-bg:#33290F;--red:#F08A80;--red-bg:#3A1B18;--topbar:#073A44;--topbar-ink:#FFFFFF;--btn:#0E6B7D;--btn-hover:#128096}}
*{box-sizing:border-box}
html{-webkit-text-size-adjust:100%}
body{margin:0;font-family:"PingFang SC","Hiragino Sans GB","Microsoft YaHei","Noto Sans SC","Source Han Sans SC",sans-serif;background:var(--bg);color:var(--ink);line-height:1.55;font-size:15px}
a{color:var(--brand)}
:where(a,button,input,summary):focus-visible{outline:2px solid var(--signal);outline-offset:2px;border-radius:4px}
.wrap{max-width:1140px;margin:0 auto;padding:0 16px 56px}
.topbar{position:sticky;top:0;z-index:30;background:var(--topbar);color:var(--topbar-ink)}
.topbar-in{max-width:1140px;margin:0 auto;padding:10px 16px;display:flex;align-items:center;gap:14px}
.logo{display:flex;align-items:center;gap:8px;font-size:18px;font-weight:800;letter-spacing:.02em;color:var(--topbar-ink);text-decoration:none;white-space:nowrap}
.logo svg{flex:0 0 auto}
.search{flex:1;min-width:0}
.search input{width:100%;height:42px;padding:0 14px;font-size:16px;border:1px solid transparent;border-radius:var(--radius-s);background:rgba(255,255,255,.96);color:#12262B;font-family:inherit}
.search input::placeholder{color:#6E8288}
.sub-btn{flex:0 0 auto;display:inline-flex;align-items:center;height:42px;padding:0 14px;border:1px solid rgba(255,255,255,.45);border-radius:var(--radius-s);color:#fff;text-decoration:none;font-size:14px;font-weight:600;white-space:nowrap}
.sub-btn:hover{background:rgba(255,255,255,.14)}
h1{margin:18px 0 0;font-size:22px;line-height:1.35;font-weight:800;letter-spacing:.01em}
.sub{color:var(--secondary);margin:6px 0 0;font-size:14px;line-height:1.65}
.signal-bar{display:flex;flex-wrap:wrap;align-items:baseline;gap:6px 20px;margin:12px 0 0;padding:10px 14px;background:var(--card);border:1px solid var(--line);border-left:4px solid var(--signal);border-radius:var(--radius-s)}
.signal-bar .stat{font-size:13px;color:var(--secondary);white-space:nowrap}
.signal-bar .num{font-family:ui-monospace,"SF Mono",Menlo,Consolas,monospace;font-size:19px;font-weight:700;font-variant-numeric:tabular-nums;color:var(--ink);margin-right:4px}
.signal-bar .hot .num{color:var(--signal)}
.signal-bar .upd{margin-left:auto;font-size:12px;color:var(--meta);white-space:nowrap}
.signal-bar a{font-weight:600;text-decoration:none}
.guide-links{display:flex;flex-wrap:nowrap;gap:16px;margin:10px 0 0;font-size:13px;overflow-x:auto;scrollbar-width:none;white-space:nowrap}.guide-links::-webkit-scrollbar{display:none}
.guide-links a{color:var(--secondary);text-decoration:none}
.guide-links a:hover{color:var(--brand);text-decoration:underline}
.guide-links .gl-label{color:var(--meta)}
.filterbar{position:relative;margin:12px -16px 0;padding:0 16px}
.filterbar::after{content:"";position:absolute;right:0;top:0;bottom:6px;width:36px;background:linear-gradient(90deg,transparent,var(--bg));pointer-events:none}
.chips{display:flex;gap:8px;overflow-x:auto;padding:2px 24px 8px 0;scrollbar-width:none;-webkit-overflow-scrolling:touch}
.chips::-webkit-scrollbar{display:none}
.chip{display:inline-flex;align-items:center;flex:0 0 auto;height:38px;padding:0 14px;border:1px solid var(--line-strong);background:var(--card);border-radius:999px;font-size:14px;cursor:pointer;color:var(--ink);font-family:inherit;text-decoration:none;font-variant-numeric:tabular-nums}
.chip:hover{border-color:var(--brand)}
.chip.on{background:var(--btn);color:#fff;border-color:var(--btn);font-weight:700}
.chip.toggle.on{background:var(--cta-bg);border-color:var(--cta);color:var(--cta-dk)}
.chip-sep{flex:0 0 auto;align-self:center;width:1px;height:22px;background:var(--line-strong)}
h2{font-size:18px;margin:26px 0 12px;font-weight:800}
h2.sec{display:flex;align-items:center;gap:8px}
h2.sec .dot{width:9px;height:9px;border-radius:50%;background:var(--signal);flex:0 0 auto;animation:pulse 2s ease-in-out infinite}
@keyframes pulse{0%,100%{opacity:1}50%{opacity:.35}}
@media(prefers-reduced-motion:reduce){h2.sec .dot{animation:none}*{transition:none!important}}
.sec-n{font-size:13px;font-weight:600;color:var(--signal);font-variant-numeric:tabular-nums}
.warn-sec .sec-n{color:var(--red)}
.count{color:var(--meta);font-size:13px;margin:12px 0;font-variant-numeric:tabular-nums}
.grid{display:grid;grid-template-columns:1fr;gap:10px}
@media(min-width:700px){.grid{grid-template-columns:1fr 1fr;gap:12px}}
@media(min-width:1024px){.grid{grid-template-columns:1fr 1fr 1fr}}
.card{display:flex;flex-direction:column;background:var(--card);border:1px solid var(--line);border-radius:var(--radius);padding:13px 14px 12px}
.card:hover{border-color:var(--line-strong)}
.card-top{display:flex;align-items:center;justify-content:space-between;gap:8px;margin-bottom:8px}
.card-cat{font-size:12px;color:var(--meta);white-space:nowrap}
.badges{display:flex;gap:5px;flex-wrap:wrap}
.badge{font-size:12px;font-weight:700;border-radius:4px;padding:2px 7px;background:var(--brand-bg);color:var(--brand-dk);font-variant-numeric:tabular-nums;line-height:1.5}
.badge.new{background:var(--signal);color:#fff}
.badge.free{background:var(--cta-bg);color:var(--cta-dk)}
.badge.card{background:var(--amber-bg);color:var(--amber)}
.badge.soon{background:var(--signal-bg);color:var(--signal)}
.badge.today{background:var(--red-bg);color:var(--red)}
.card h3{margin:0;font-size:16px;line-height:1.45;font-weight:700;display:-webkit-box;-webkit-line-clamp:2;-webkit-box-orient:vertical;overflow:hidden}
.card h3 a{color:var(--ink);text-decoration:none}
.card h3 a:hover{color:var(--brand);text-decoration:underline}
.value{font-size:16px;font-weight:700;color:var(--brand);margin:6px 0 0;line-height:1.5;font-variant-numeric:tabular-nums;display:-webkit-box;-webkit-line-clamp:2;-webkit-box-orient:vertical;overflow:hidden}
.meta{font-size:12.5px;color:var(--meta);margin:6px 0 0;white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
.card details{margin-top:6px}
.card summary{cursor:pointer;color:var(--brand);font-size:13.5px;font-weight:600;padding:6px 0;list-style:none}
.card summary::-webkit-details-marker{display:none}
.card summary::after{content:" ▾";font-size:11px}
.card details[open] summary::after{content:" ▴"}
.card details p{margin:6px 0;font-size:14px;line-height:1.65;color:var(--body)}
.card .why{color:var(--secondary)}
.card .warn,.warn{color:var(--amber);background:var(--amber-bg);border-radius:var(--radius-s);padding:8px 10px;font-size:13.5px}
.card .req{color:var(--secondary);font-size:13.5px}
.card .ver,.ver{color:var(--meta);font-size:12.5px}
.card-foot{display:flex;align-items:center;gap:10px;margin-top:auto;padding-top:10px}
.go{display:inline-flex;align-items:center;justify-content:center;min-height:40px;padding:0 18px;background:var(--btn);color:#fff;text-decoration:none;font-size:14px;font-weight:700;border-radius:var(--radius-s)}
.go:hover{background:var(--btn-hover)}
.go.big{min-height:48px;padding:0 26px;font-size:16px}
.share{min-height:40px;padding:0 12px;border:1px solid var(--line-strong);border-radius:var(--radius-s);background:transparent;color:var(--secondary);font:inherit;font-size:13.5px;cursor:pointer;margin-left:auto}
.share:hover{border-color:var(--brand);color:var(--brand)}
.more{display:block;width:100%;height:48px;margin:14px 0 0;border:1px solid var(--line-strong);background:var(--card);border-radius:var(--radius-s);font-size:15px;font-weight:600;cursor:pointer;color:var(--ink);font-family:inherit}
.more:hover{border-color:var(--brand);color:var(--brand)}
.cat-intro{color:var(--secondary);font-size:13.5px;line-height:1.75;max-width:820px}
details.intro-fold{margin:14px 0 0}
details.intro-fold summary{cursor:pointer;color:var(--brand);font-size:13.5px;font-weight:600;padding:6px 0}
.offer-panel{margin:14px 0 4px;padding:16px;background:var(--card);border:1px solid var(--line);border-left:4px solid var(--signal);border-radius:var(--radius)}
.offer-value{font-size:21px;font-weight:800;color:var(--brand-dk);line-height:1.45;margin:10px 0 0;font-variant-numeric:tabular-nums}
.offer-facts{display:grid;grid-template-columns:repeat(2,1fr);gap:10px 16px;margin:14px 0}
@media(min-width:700px){.offer-facts{grid-template-columns:repeat(4,1fr)}}
.offer-facts div{border-top:1px solid var(--line);padding-top:8px}
.offer-facts dt{font-size:12px;color:var(--meta)}
.offer-facts dd{margin:2px 0 0;font-size:15px;font-weight:700;font-variant-numeric:tabular-nums}
.offer-src{margin-left:12px;font-size:13px;color:var(--meta)}
.crumb{font-size:13px;color:var(--meta);margin:16px 0 0}
.crumb a{color:var(--secondary);text-decoration:none}
.crumb a:hover{color:var(--brand);text-decoration:underline}
.fresh{font-size:13px;color:var(--meta);margin:8px 0 0}
.fresh b{color:var(--ink)}
.wrap>p{line-height:1.75;color:var(--body)}
footer{color:var(--meta);font-size:13px;margin-top:44px;border-top:1px solid var(--line);padding-top:16px;line-height:1.75}
footer a{color:var(--brand)}
.empty{color:var(--meta);text-align:center;padding:32px 0}
.faq h3{font-size:15.5px;margin:16px 0 4px}
.faq p{margin:4px 0 8px;font-size:14.5px;color:var(--body);line-height:1.7}
#top{position:fixed;right:16px;bottom:16px;width:48px;height:48px;border-radius:50%;border:1px solid var(--line-strong);background:var(--card);color:var(--ink);font-size:20px;cursor:pointer;box-shadow:0 4px 16px rgba(10,40,48,.18);display:none;z-index:20}
#top.show{display:block}
@media(max-width:560px){h1{font-size:18px;margin-top:14px}.logo{font-size:16px}.sub-btn{padding:0 10px}.signal-bar{gap:4px 14px;padding:9px 12px}.signal-bar .num{font-size:17px}.signal-bar .upd{margin-left:0;width:100%}.offer-value{font-size:19px}}"""

LOGO_SVG = ('<svg width="28" height="28" viewBox="0 0 64 64" aria-hidden="true">'
            '<circle cx="32" cy="32" r="21" fill="none" stroke="#FFFFFF" stroke-opacity=".55" stroke-width="3.5"/>'
            '<circle cx="32" cy="32" r="12" fill="none" stroke="#FFFFFF" stroke-opacity=".8" stroke-width="3.5"/>'
            '<line x1="32" y1="32" x2="51" y2="14" stroke="#FFFFFF" stroke-width="3.5" stroke-linecap="round"/>'
            '<circle cx="51" cy="14" r="5" fill="#E4572E"/>'
            '<circle cx="32" cy="32" r="4.5" fill="#FFFFFF"/></svg>')

JS = """
var shown=20, vis=[];
// 首页只直出最新 120 条;搜索/筛选时按需拉 data.json 补齐全站,
// 否则搜 120 条之外的机会会误报「没找到」。分类页已是全量,不拉。
var allLoaded=false, allLoading=false;
var CAT_PAGES=['ai_credits','startup','contest','cloud_dev','media','creator','saas','subsidy','student','cheap_sub'];
function verStatus(label){
  label=label||'';
  if(/未.*核实|尚未核实|未能核实/.test(label)) return '未独立核实';
  if(label.indexOf('多家交叉核实')>=0) return '多来源交叉核实';
  if(/第三方|聚合站|论坛帖|媒体报道/.test(label)) return '第三方来源';
  if(label.indexOf('官方')>=0) return '官方来源已核实';
  if(label.indexOf('已核实')===0) return '已核实（说明见详情）';
  if(label.indexOf('据')===0) return '来源说明见详情';
  return '核实说明见详情';
}
function el(tag,cls,text){var e=document.createElement(tag); if(cls) e.className=cls; if(text!=null) e.textContent=text; return e;}
function buildCard(it){
  var card=el('article','card');
  card.dataset.id=it.id||''; card.dataset.cat=it.category||'';
  card.dataset.nocard=it.needs_card?'1':'0';
  card.dataset.exp=it.expiring?'1':'0';
  var top=el('div','card-top'), badges=el('div','badges');
  if(window.__radarToday&&it.added_at===window.__radarToday) badges.appendChild(el('span','badge new','今日新增'));
  if(it.expiry_text&&it.expiry_text!=='长期') badges.appendChild(el('span','badge'+(it.expiry_cls?' '+it.expiry_cls:''),it.expiry_text));
  badges.appendChild(el('span','badge '+(it.needs_card?'card':'free'),it.needs_card?'要绑卡':'免绑卡'));
  top.appendChild(badges); top.appendChild(el('span','card-cat',it.cat));
  card.appendChild(top);
  var h3=el('h3'), a=el('a',null,it.name);
  a.href='/offer/'+encodeURIComponent(it.id||'')+'.html';
  h3.appendChild(a); card.appendChild(h3);
  if(it.value) card.appendChild(el('p','value',it.value));
  card.appendChild(el('p','meta','来源 '+it.source_domain+' · '+verStatus(it.verified_label)));
  var det=el('details'); det.appendChild(el('summary',null,'展开详情'));
  var hasDet=false;
  [['what','',it.what],['why','why',it.why],['how','req',it.how?'怎么领：'+it.how:''],
   ['req','req',it.requirements?'门槛：'+it.requirements:''],['warn','warn',it.warning],
   ['ver','ver',it.verified_label]].forEach(function(f){
    if(f[2]){det.appendChild(el('p',f[1],f[2])); hasDet=true;}
  });
  if(hasDet) card.appendChild(det);
  var foot=el('div','card-foot');
  var go=el('a','go','去官网领');
  go.href=it.source_url; go.target='_blank'; go.rel='noopener';
  foot.appendChild(go);
  var share=el('button','share','分享'); share.type='button';
  share.dataset.shareUrl=location.origin+'/offer/'+encodeURIComponent(it.id||'')+'.html';
  share.dataset.shareTitle=it.name;
  foot.appendChild(share); card.appendChild(foot);
  return card;
}
function ensureAll(){
  if(allLoaded||allLoading) return;
  var cnt=document.getElementById('count');
  var list=document.getElementById('list');
  if(!cnt||!list||Number(cnt.dataset.total||0)<=cards.length) return;
  allLoading=true; paint();
  fetch('/data.json').then(function(r){return r.json();}).then(function(d){window.__radarToday=(d.meta||{}).today;
    var seen={};
    cards.forEach(function(c){seen[c.dataset.id]=1;});
    secCards.forEach(function(c){seen[c.dataset.id]=1;});
    (d.items||[]).forEach(function(it){
      if(seen[it.id]) return;
      var card=buildCard(it); card.style.display='none';
      list.appendChild(card); cards.push(card);
    });
    allLoaded=true; allLoading=false; apply();
  }).catch(function(){allLoading=false; paint();});
}
// article.card 不能简写 .card:「要绑卡」徽章的 class 是 "badge card",会被误选。
var cards=Array.prototype.slice.call(document.querySelectorAll('#list article.card'));
var secCards=[], secVis=0;
['freshSec','expSec'].forEach(function(id){var g=document.getElementById(id); if(g){secCards=secCards.concat(Array.prototype.slice.call(g.querySelectorAll('article.card')));}});
var ncBtn=document.getElementById('nocard'), exBtn=document.getElementById('exp');
var nc=false, ex=false;
if(ncBtn){ncBtn.addEventListener('click',function(){nc=!nc; ncBtn.classList.toggle('on',nc); ncBtn.setAttribute('aria-pressed',nc); ensureAll(); reset();});}
if(exBtn){exBtn.addEventListener('click',function(){ex=!ex; exBtn.classList.toggle('on',ex); exBtn.setAttribute('aria-pressed',ex); ensureAll(); reset();});}
function reset(){shown=20; apply();}
function matches(el,q){
  if(nc&&el.dataset.nocard==='1') return false;
  if(ex&&el.dataset.exp!=='1') return false;
  if(q){
    var text=el.textContent.toLowerCase();
    var terms=q.toLowerCase().split(/\\s+/);
    for(var i=0;i<terms.length;i++){ if(text.indexOf(terms[i])===-1) return false; }
  }
  return true;
}
function apply(){
  var q=(document.getElementById('q').value||'').trim();
  vis=cards.filter(function(el){return matches(el,q);});
  secVis=0;
  secCards.forEach(function(el){var m=matches(el,q); if(m) secVis++; el.style.display=m?'':'none';});
  ['freshSec','expSec'].forEach(function(id){
    var g=document.getElementById(id); if(!g) return;
    var any=false;
    Array.prototype.slice.call(g.querySelectorAll('article.card')).forEach(function(el){if(el.style.display!=='none') any=true;});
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
    var q=(document.getElementById('q').value||'').trim();
    if(allLoading) cnt.textContent='全站 '+total+' 条，正在加载全部条目…';
    else if(q||nc||ex) cnt.textContent='全站 '+total+' 条，匹配 '+(vis.length+secVis)+' 条'
      +(vis.length>shown?'（下方当前显示 '+Math.min(shown,vis.length)+' 条）':'');
    else cnt.textContent='共 '+total+' 条'
      +(vis.length>shown?'（当前显示 '+Math.min(shown,vis.length)+' 条）':'');
  }
  var nr=document.getElementById('noresult');
  if(nr) nr.style.display = (vis.length+secVis===0&&!allLoading) ? '' : 'none';
  var more=document.getElementById('more');
  if(more) more.style.display = vis.length>shown ? '' : 'none';
}
document.getElementById('q').addEventListener('focus',function(){ensureAll();});
document.getElementById('q').addEventListener('input',function(){ensureAll(); reset();});
document.addEventListener('click',function(event){
  var guideLink=event.target.closest('[data-guide-link]');
  if(guideLink&&typeof gtag==='function'){
    gtag('event','guide_open',{guide_id:guideLink.dataset.guideLink});
    return;
  }
  var share=event.target.closest('.share');
  if(share){
    var shareData={title:share.dataset.shareTitle,url:share.dataset.shareUrl};
    var shareCard=share.closest('article.card');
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
  var subPage=event.target.closest('a[href="/subscribe.html"]');
  if(subPage&&typeof gtag==='function'){
    gtag('event','subscribe_open',{page_path:location.pathname});
    return;
  }
  var subscribe=event.target.closest('a[href="/feed.xml"]');
  if(subscribe&&typeof gtag==='function'){
    gtag('event','rss_feed_open',{page_path:location.pathname});
    return;
  }
  var link=event.target.closest('.card h3 a, .card a.go');
  if(!link||typeof gtag!=='function') return;
  var card=link.closest('article.card');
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

REQUEST_LOG_JS = """(function(){try{fetch("https://hrqlyfsvhjvggnwksbbs.supabase.co/rest/v1/site_requests",{method:"POST",headers:{"apikey":"eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9.eyJpc3MiOiJzdXBhYmFzZSIsInJlZiI6ImhycWx5ZnN2aGp2Z2dud2tzYmJzIiwicm9sZSI6ImFub24iLCJpYXQiOjE3OTY5MjAxMTUsImV4cCI6MjExMjQ5NjExNX0.AEoTOytPuABEEOxeNewt5uNFExSm9HxKrExr49FlKE4","Authorization":"Bearer eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9.eyJpc3MiOiJzdXBhYmFzZSIsInJlZiI6ImhycWx5ZnN2aGp2Z2dud2tzYmJzIiwicm9sZSI6ImFub24iLCJpYXQiOjE3OTY5MjAxMTUsImV4cCI6MjExMjQ5NjExNX0.AEoTOytPuABEEOxeNewt5uNFExSm9HxKrExr49FlKE4","Content-Type":"application/json","Prefer":"return=minimal"},body:JSON.stringify({site:"mianfeileida.com",path:location.pathname,user_agent:navigator.userAgent,referer:document.referrer||null}),keepalive:true}).catch(function(){});}catch(e){}})();"""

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
<link rel="manifest" href="/manifest.webmanifest">
<meta name="theme-color" content="#0A4F5C">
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
<a class="sub-btn" href="/subscribe.html">订阅更新</a>
</div></div>
<div class="wrap">
<h1>免费试用、限时免费、免费额度与创业扶持</h1>
<div class="signal-bar">
<span class="stat hot"><span class="num">__FRESH__</span>今日新增</span>
<span class="stat hot"><span class="num">__EXPIRING__</span>48 小时内到期</span>
<span class="stat"><span class="num">__TOTAL__</span>条在架</span>
<span class="upd">条目标注来源与核实口径 · 数据截至 __UPDATED__</span>
</div>
__GUIDE_NAV__
<div class="filterbar"><div class="chips" id="chips">__CHIPS__<span class="chip-sep" aria-hidden="true"></span><button class="chip toggle" id="nocard" type="button" aria-pressed="false">仅看免绑卡</button><button class="chip toggle" id="exp" type="button" aria-pressed="false">仅看 48 小时内到期</button></div></div>
__NEWTODAY__
__EXPIRINGSEC__
<h2>更多机会</h2>
<div class="count" id="count" data-total="__TOTAL__">__COUNT__</div>
<div class="grid" id="list">__LIST__</div>
<p class="empty" id="noresult" style="display:none">没找到，换个词试试。</p>
<button class="more" id="more" type="button">加载更多</button>
<h2>实用指南与计算器</h2>
<div class="grid">__GUIDES__</div>
<footer>
<p>每天早晚更新。条目标注来源和核实口径，领取前请核对官网规则；要身份证、要银行卡的活动不收录。本站不挂广告，不放邀请码和推广链接。</p>
<p><a href="/feed.xml">RSS 订阅</a> · <a href="/standards.html">收录标准</a> · <a href="mailto:hugo@kaimomedia.com">报告过期或错误</a> · 姐妹站：<a href="https://www.xiaodouzhinan.com/?utm_source=mianfeileida&utm_medium=footer&utm_campaign=sister_site" target="_blank" rel="noopener">小豆指南</a>（小豆邀请码与使用攻略，非官方） · 数据仅供参考，额度与规则以来源页面为准。</p>
</footer>
</div>
<button id="top" type="button" aria-label="回到顶部">↑</button>
<script>""" + JS + """</script>
<script>""" + REQUEST_LOG_JS + """</script>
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
<link rel="manifest" href="/manifest.webmanifest">
<meta name="theme-color" content="#0A4F5C">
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
<a class="sub-btn" href="/subscribe.html">订阅更新</a>
</div></div>
<div class="wrap">
<h1>__SEO_HEADING__</h1>
<p class="sub">__ANSWER__</p>
<div class="filterbar"><div class="chips" id="chips">__CHIPS__<span class="chip-sep" aria-hidden="true"></span><button class="chip toggle" id="nocard" type="button" aria-pressed="false">仅看免绑卡</button><button class="chip toggle" id="exp" type="button" aria-pressed="false">仅看 48 小时内到期</button></div></div>
<details class="intro-fold"><summary>这一页怎么挑</summary><p class="cat-intro">__INTRO__</p></details>
<div class="count" id="count" data-total="__TOTAL__">__COUNT__</div>
<div class="grid" id="list">__LIST__</div>
<p class="empty" id="noresult" style="display:none">没找到，换个词试试。</p>
<button class="more" id="more" type="button">加载更多</button>
__GUIDE_NAV__
<h2>实用指南与计算器</h2>
<div class="grid">__GUIDES__</div>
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
<script>""" + REQUEST_LOG_JS + """</script>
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
<meta name="theme-color" content="#0A4F5C">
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
<script>""" + REQUEST_LOG_JS + """</script>
</body>
</html>
"""

SUBSCRIBE_TEMPLATE = """<!DOCTYPE html>
<html lang="zh-CN">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>订阅更新 - 免费雷达</title>
<meta name="description" content="免费雷达每天早晚更新。把本站加到手机主屏幕或收藏起来，下次一键打开看今日新增和即将到期的免费机会。">
<link rel="canonical" href="__SITE_URL__/subscribe.html">
<link rel="alternate" type="application/rss+xml" title="免费雷达更新" href="__SITE_URL__/feed.xml">
<link rel="icon" type="image/svg+xml" href="/favicon.svg">
<link rel="icon" type="image/png" href="/icon-512.png">
<link rel="apple-touch-icon" href="/icon-512.png">
<link rel="manifest" href="/manifest.webmanifest">
<meta name="theme-color" content="#0A4F5C">
<meta property="og:type" content="website">
<meta property="og:title" content="订阅更新 - 免费雷达">
<meta property="og:description" content="每天早晚更新。加到手机主屏幕或收藏起来，一键回来看今日新增。">
<meta property="og:url" content="__SITE_URL__/subscribe.html">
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
<h1>订阅更新</h1>
<p class="sub">本站每天早晚各更新一次：新上的免费机会排在最前面，48 小时内到期的单独标出来。很多额度窗口只有一两天，错过就不补。留一个一键回来的入口，比每次重新搜快。</p>
<h2>手机：加到主屏幕</h2>
<p>iPhone：用 Safari 打开本站，点底部「分享」，选「添加到主屏幕」。</p>
<p>安卓：用 Chrome 打开本站，点右上角菜单，选「添加到主屏幕」或「安装应用」。</p>
<p>加好后主屏幕上会有一个「免费雷达」图标，点开就是今日新增。</p>
<h2>电脑：收藏本站</h2>
<p>在首页按 Ctrl+D（Mac 是 Command+D）收藏。每天打开先看「今日新增」和「48 小时内到期」两处就够了。</p>
<h2>用 RSS 阅读器</h2>
<p>订阅地址：<a href="/feed.xml">mianfeileida.com/feed.xml</a>，把这个地址粘进你的阅读器即可，每天早晚推送新条目。</p>
<footer>
<p><a href="/">← 回免费雷达首页</a> · <a href="/ai-credits.html">AI 额度</a> · <a href="/standards.html">收录标准</a></p>
<p>本站不挂广告，不放邀请码和推广链接。数据仅供参考，额度与规则以来源页面为准。</p>
</footer>
</div>
<script>""" + REQUEST_LOG_JS + """</script>
</body>
</html>
"""

OFFER_TEMPLATE = """<!DOCTYPE html>
<html lang="zh-CN">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>__TITLE__</title>
<meta name="description" content="__DESC__">
<link rel="canonical" href="__SITE_URL__/offer/__ID__.html">
<link rel="alternate" type="application/rss+xml" title="免费雷达更新" href="__SITE_URL__/feed.xml">
<link rel="icon" type="image/svg+xml" href="/favicon.svg">
<meta name="theme-color" content="#0A4F5C">
<meta property="og:type" content="article">
<meta property="og:title" content="__TITLE__">
<meta property="og:description" content="__DESC__">
<meta property="og:url" content="__SITE_URL__/offer/__ID__.html">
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
</div></div>
<div class="wrap">
<p class="crumb"><a href="/">首页</a> / <a href="/__CAT_SLUG__.html">__CAT__</a></p>
<h1>__NAME__</h1>
<p class="fresh">数据截至 __UPDATED__ · 每天早晚更新 · <a href="/subscribe.html">订阅更新</a></p>
__BODY__
<footer>
<p><a href="/__CAT_SLUG__.html">← 更多__CAT__</a> · <a href="/">回免费雷达首页</a> · <a href="/subscribe.html">订阅更新</a></p>
<p>条目标注来源与核实口径，领取前请核对官网规则；额度与规则以来源页面为准。</p>
</footer>
</div>
<script>""" + REQUEST_LOG_JS + """</script>
<script>document.addEventListener('click',function(event){if(typeof gtag!=='function')return;var sub=event.target.closest('a[href="/subscribe.html"]');if(sub){gtag('event','subscribe_open',{page_path:location.pathname});return;}var go=event.target.closest('a.go');if(go){gtag('event','offer_outbound_click',{page_path:location.pathname,destination_domain:new URL(go.href).hostname});}});</script>
</body>
</html>
"""

GUIDE_TEMPLATE = """<!DOCTYPE html>
<html lang="zh-CN">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>__GUIDE_TITLE__</title>
<meta name="description" content="__GUIDE_DESCRIPTION__">
<link rel="canonical" href="__SITE_URL__/__GUIDE_SLUG__.html">
<link rel="icon" type="image/svg+xml" href="/favicon.svg">
<meta property="og:type" content="article">
<meta property="og:title" content="__GUIDE_TITLE__">
<meta property="og:description" content="__GUIDE_DESCRIPTION__">
<meta property="og:url" content="__SITE_URL__/__GUIDE_SLUG__.html">
<meta property="og:image" content="__SITE_URL__/og-image.png">
<meta name="twitter:card" content="summary_large_image">
<meta name="twitter:image" content="__SITE_URL__/og-image.png">
<link rel="alternate" type="application/rss+xml" title="免费雷达更新" href="__SITE_URL__/feed.xml">
<script type="application/ld+json">__GUIDE_JSONLD__</script>
<style>""" + CSS + """
.guide-page{max-width:900px}
.guide-inputs{display:grid;grid-template-columns:repeat(auto-fit,minmax(190px,1fr));gap:12px;margin:16px 0}
.guide-input{display:flex;flex-direction:column;gap:6px;font-size:14px;font-weight:600}
.guide-input span{font-size:12px;color:var(--meta);font-weight:400}
.guide-input input{height:44px;padding:0 12px;border:1px solid var(--line-strong);border-radius:8px;font:inherit;background:var(--card);color:var(--ink)}
.guide-presets{display:flex;flex-wrap:wrap;gap:8px}
.guide-preset,.guide-share{min-height:42px;padding:8px 12px;background:var(--card);color:var(--ink);border:1px solid var(--line);border-radius:8px;font:inherit;cursor:pointer}
.guide-preset:hover,.guide-share:hover{border-color:var(--brand);color:var(--brand)}
.guide-result{margin:16px 0;padding:14px 16px;background:var(--cta-bg);border-left:4px solid var(--cta);border-radius:8px;font-size:18px;font-weight:700}
.guide-input input:focus-visible,.guide-share:focus-visible,.guide-preset:focus-visible{outline:2px solid var(--brand);outline-offset:2px}
.guide-input input[aria-invalid="true"]{border-color:var(--red)}
.guide-share-url{display:block;width:100%;margin-top:12px;padding:10px;font:inherit;border:1px solid var(--line);border-radius:6px}
.guide-share-url[hidden]{display:none}
.guide-table tr.over-budget td[data-result]{color:var(--red);font-weight:600}
.guide-formula,.guide-hint{padding:12px 14px;background:var(--card);border:1px solid var(--line);border-radius:8px;color:var(--body)}
.guide-table-wrap{overflow-x:auto;margin-top:16px}
.guide-table{width:100%;border-collapse:collapse;background:var(--card);font-size:14px}
.guide-table th,.guide-table td{padding:10px;text-align:left;vertical-align:top;border:1px solid var(--line)}
.guide-table small{display:block;color:var(--meta);font-weight:400}
.guide-article{margin-top:32px}
.guide-article p{color:var(--body);line-height:1.8}
.guide-links{line-height:2}
@media(max-width:600px){.guide-table{min-width:700px}}
</style>
<script async src="https://www.googletagmanager.com/gtag/js?id=G-6QRF6R7Z25"></script>
<script>window.dataLayer=window.dataLayer||[];function gtag(){dataLayer.push(arguments);}gtag('js',new Date());gtag('config','G-6QRF6R7Z25');</script>
</head>
<body>
<div class="topbar"><div class="topbar-in"><a class="logo" href="/">""" + LOGO_SVG + """免费雷达</a></div></div>
<main class="wrap guide-page">
<p class="fresh"><a href="/">← 免费雷达首页</a> · <a href="/__GUIDE_SLUG__.html">实用指南</a> · 数据复核于 __GUIDE_REVIEWED__</p>
__GUIDE_NAV__
<h1>__GUIDE_HEADING__</h1>
<p class="sub">__GUIDE_INTRO__</p>
<section aria-labelledby="calc-title">
<h2 id="calc-title">按你的用量估算</h2>
<div class="guide-inputs">__GUIDE_INPUTS__</div>
<div class="guide-presets" aria-label="常见用量预设">__GUIDE_PRESETS__</div>
<p class="guide-result" id="guide-result" aria-live="polite">__GUIDE_RESULT__</p>
<noscript><p>以上按默认输入估算。修改用量或分享计算结果需要启用 JavaScript。</p></noscript>
<button class="guide-share" id="guide-share" type="button">复制当前计算链接</button>
<input class="guide-share-url" id="guide-share-url" type="text" readonly hidden aria-label="当前计算的分享链接">
<p id="guide-share-status" role="status"></p>
<p class="guide-formula"><strong>计算口径：</strong>__GUIDE_FORMULA__</p>
<div class="guide-table-wrap"><table class="guide-table"><thead><tr><th scope="col">服务</th><th scope="col">免费额度与周期</th><th scope="col">按当前用量估算</th><th scope="col">规则说明</th><th scope="col">来源</th></tr></thead>
<tbody>__GUIDE_ROWS__</tbody></table></div>
<p class="guide-hint">__GUIDE_HINT__</p>
</section>
<article class="guide-article">__GUIDE_SECTIONS__</article>
<section><h2>相关免费机会</h2><div class="grid">__GUIDE_RELATED__</div></section>
<section><h2>来源</h2><p class="guide-links">__GUIDE_SOURCES__</p></section>
<footer><p><a href="/">← 回免费雷达首页</a> · <a href="/standards.html">收录标准</a> · <a href="/feed.xml">RSS 订阅</a></p><p>额度与规则可能变化；申领前请核对来源页面。页面计算仅供估算。</p></footer>
</main>
<script type="application/json" id="guide-config">__GUIDE_DATA__</script>
<script>
(function(){
  var cfg=JSON.parse(document.getElementById('guide-config').textContent);
  var fields=Array.prototype.slice.call(document.querySelectorAll('[data-guide-input]'));
  var rows=Array.prototype.slice.call(document.querySelectorAll('[data-guide-row]'));
  var result=document.getElementById('guide-result');
  var shareButton=document.getElementById('guide-share');
  var shareField=document.getElementById('guide-share-url');
  var shareStatus=document.getElementById('guide-share-status');
  var formatter=new Intl.NumberFormat('zh-CN',{maximumFractionDigits:2});
  function track(name,props){if(typeof gtag==='function')gtag('event',name,Object.assign({guide_id:cfg.slug},props||{}));}
  function values(){
    var valid=true;
    var numbers=fields.map(function(field){
      var n=Number(field.value);
      var ok=field.value!==''&&Number.isSafeInteger(n)&&n>=Number(field.min)&&n<=Number(field.max);
      field.setAttribute('aria-invalid',String(!ok));
      if(!ok)valid=false;
      return n;
    });
    return valid?numbers:null;
  }
  function update(writeHash){
    var v=values(), demand, limits=[];
    shareField.hidden=true;
    shareStatus.textContent='';
    shareButton.disabled=!v;
    if(!v){
      result.textContent='请为每项输入范围内的整数。';
      rows.forEach(function(row){row.querySelector('[data-result]').textContent='等待有效输入';row.classList.remove('over-budget');});
      return false;
    }
    if(cfg.calculator==='monthly_requests'){demand=v[0]*v[1]*v[2];result.textContent='预计每月搜索 '+formatter.format(demand)+' 次。';}
    else if(cfg.calculator==='transcription_hours'){demand=v[0]*v[1]*v[2]/60;result.textContent='预计共需转写 '+formatter.format(demand)+' 小时。';}
    else{
      demand=v[0];
      limits=cfg.rows.map(function(row,i){if(i===0)return row.quota;if(i===1)return v[1]>0?row.quota/v[1]:Infinity;return v[2]>0?row.quota/v[2]:Infinity;});
      var maxRequests=Math.floor(Math.min.apply(Math,limits));
      result.textContent='按此负载每天最多约 '+formatter.format(maxRequests)+' 次动态请求（当前输入 '+formatter.format(demand)+' 次）。';
    }
    rows.forEach(function(row,i){
      var out=row.querySelector('[data-result]'), quota=cfg.rows[i].quota;
      if(cfg.calculator==='daily_request_capacity'){
        var cap=limits[i];
        out.textContent=Number.isFinite(cap)?'最多 '+formatter.format(Math.floor(cap))+' 次/天 · '+(demand<=cap?'在额度内':'超出额度'):'不消耗此项额度';
        row.classList.toggle('over-budget',demand>cap);
      }else{
        var pct=demand/quota*100;
        out.textContent=(demand<=quota?'够用':'超出')+' · 用量 '+formatter.format(pct)+'%';
        row.classList.toggle('over-budget',demand>quota);
      }
    });
    if(writeHash){history.replaceState(null,'',location.pathname+location.search+'#v='+v.join(','));}
    return true;
  }
  fields.forEach(function(field){
    field.addEventListener('input',function(){update(true);});
    field.addEventListener('change',function(){if(values())track('guide_calculate');});
  });
  document.querySelectorAll('.guide-preset').forEach(function(button){button.addEventListener('click',function(){
    button.dataset.values.split(',').forEach(function(value,i){fields[i].value=value;});
    if(update(true)){track('guide_preset_click',{preset:button.textContent});track('guide_calculate');}
  });});
  shareButton.addEventListener('click',function(){
    if(!update(true))return;
    var url=new URL(document.querySelector('link[rel="canonical"]').href);
    url.hash='v='+values().join(',');
    function manualCopy(){shareField.value=url.href;shareField.hidden=false;shareField.focus();shareField.select();shareStatus.textContent='请复制下方链接。';}
    if(navigator.clipboard&&navigator.clipboard.writeText){
      navigator.clipboard.writeText(url.href).then(function(){shareStatus.textContent='链接已复制，打开后会恢复这组用量。';}).catch(manualCopy);
    }else{manualCopy();}
    track('guide_share_click');
  });
  document.addEventListener('click',function(event){
    var guideLink=event.target.closest('[data-guide-link]');
    if(guideLink){track('guide_open',{guide_id:guideLink.dataset.guideLink});return;}
    if(event.target.closest('a[href="/feed.xml"]')){track('rss_feed_open');return;}
    var link=event.target.closest('[data-guide-source],[data-guide-related]');
    if(link)track(link.hasAttribute('data-guide-related')?'guide_related_click':'guide_source_click',{destination_domain:new URL(link.href).hostname});
  });
  function restoreShared(){
    if(location.hash.indexOf('#v=')!==0)return;
    var fragment=location.hash.slice(3);
    if(!/^[0-9]+(,[0-9]+){2}$/.test(fragment))return;
    var shared=fragment.split(',').map(Number);
    if(shared.some(function(n,i){return !Number.isSafeInteger(n)||n<Number(fields[i].min)||n>Number(fields[i].max);}))return;
    shared.forEach(function(n,i){fields[i].value=n;});
  }
  window.addEventListener('hashchange',function(){restoreShared();update(false);});
  restoreShared();
  update(false);
})();
</script>
<script>""" + REQUEST_LOG_JS + """</script>
</body>
</html>
"""

if __name__ == "__main__":
    main()
