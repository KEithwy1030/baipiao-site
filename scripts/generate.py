#!/usr/bin/env python3
"""免费雷达信息差聚合站 · 生成器.

用法: python3 scripts/generate.py [数据文件] [输出目录]
默认数据: ~/workspace/baipiao/opportunities.json
URL 规范 (2026-12-27): 对外 URL 一律无 .html 后缀 (/cloud-dev, /offer/<id>);磁盘文件仍是 .html,GitHub Pages 对无后缀路径直接返回同名 .html 文件 (实测 200),旧 .html 链接仍可打开但 canonical/sitemap/内链全部指向无后缀版,由 canonical 归并收录,不做跳转页。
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
    "free_tool": "免费工具", "free_training": "免费培训",
    "competition": "比赛奖金", "policy": "政策扶持",
    "startup_credits": "创业额度",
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
    r"只进站|只入库|不代申|入库待|先攒清单|补漏|新候选|只标|用户名拟|台账|"
    r"已提交申请|未绑卡未付费|验通|状态待核|口径冲突|报名前须补|链接未补|"
    r"凯默传媒|不替他报名|只留空间|他名下|跟不跟",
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
        link = SITE_URL + "/" + slug + "#" + offer_anchor(item)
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


def value_amount(it):
    """从价值文案里抽最大金额(折美元粗估),只用于版式排序与分层,不展示为结论。"""
    best, label = 0.0, ""
    for m in re.finditer(r"([$¥])\s?([\d,]+(?:\.\d+)?)\s*(万|k|K|M)?",
                         it.get("value") or ""):
        n = float(m.group(2).replace(",", ""))
        unit = m.group(3)
        if unit == "万":
            n *= 10000
        elif unit in ("k", "K"):
            n *= 1000
        elif unit == "M":
            n *= 1000000
        if m.group(1) == "¥":
            n /= 7.2
        if n > best:
            best, label = n, m.group(0).strip()
    return best, label


def badges_html(it, fresh=False):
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
    return badges


def badges_short(it, fresh=False):
    """精选版式用短徽章:长截止说明不进徽章,免得挤压标题列。"""
    badges = ""
    if fresh:
        badges += '<span class="badge new">今日新增</span>'
    if it["expiry_cls"]:
        badges += ('<span class="badge ' + it["expiry_cls"] + '">'
                   + esc(it["expiry_text"]) + '</span>')
    elif it["expiry_text"] and len(it["expiry_text"]) <= 12:
        badges += '<span class="badge">' + esc(it["expiry_text"]) + '</span>'
    badges += ('<span class="badge free">免绑卡</span>' if not it["needs_card"]
               else '<span class="badge card">要绑卡</span>')
    return badges


def card_attrs(it):
    return (' data-id="' + esc(it["id"]) + '" data-cat="' + esc(it["category"])
            + '" data-nocard="' + ("1" if it["needs_card"] else "0")
            + '" data-exp="' + ("1" if it["expiring"] else "0") + '"')


def share_btn(it, label="分享"):
    share_url = SITE_URL + "/offer/" + quote(it["id"], safe="-_.~") + "?utm_source=share&utm_medium=referral"
    return ('<button class="share" type="button" data-share-url="'
            + esc(share_url) + '" data-share-title="' + esc(it["name"])
            + '">' + esc(label) + '</button>')


def detail_html(it):
    det = ""
    if it["what"]:
        det += '<p>' + esc(it["what"]) + '</p>'
    if it.get("how"):
        det += '<p class="req">怎么领：' + esc(it["how"]) + '</p>'
    if it["requirements"]:
        det += '<p class="req">门槛：' + esc(it["requirements"]) + '</p>'
    if it["warning"]:
        det += '<p class="warn">' + esc(it["warning"]) + '</p>'
    if it["verified_label"]:
        det += '<p class="ver">' + esc(it["verified_label"]) + '</p>'
    if det:
        return '<details><summary>详情</summary>' + det + '</details>'
    return ""



# v6: 分类图标资产(自绘 SVG,一套笔触语言:1.8 描边/圆头/信号点)
def _ic(paths):
    return ('<svg class="cat-ic" viewBox="0 0 24 24" fill="none" stroke="currentColor" '
            'stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">'
            + paths + '</svg>')
CAT_ICONS = {
 "ai_credits": _ic('<path d="M12 3v3M12 18v3M3 12h3M18 12h3M5.6 5.6l2.1 2.1M16.3 16.3l2.1 2.1M18.4 5.6l-2.1 2.1M7.7 16.3l-2.1 2.1"/><circle cx="12" cy="12" r="3.2"/>'),
 "startup": _ic('<path d="M5 21c0-6 3-12 9-15 1.5-.8 4-1 5-1 0 1-.2 3.5-1 5-3 6-9 9-15 9"/><path d="M5 21c1-4 4-7 8-8"/><circle cx="15" cy="9" r="1.6"/>'),
 "contest": _ic('<path d="M7 4h10v5a5 5 0 0 1-10 0V4z"/><path d="M7 5H4a3 3 0 0 0 3 4M17 5h3a3 3 0 0 1-3 4M12 14v3M8.5 20h7M12 17v3"/>'),
 "cloud_dev": _ic('<path d="M7 18a4.5 4.5 0 1 1 .6-8.96A5.5 5.5 0 0 1 18.3 11 3.8 3.8 0 0 1 17.5 18H7z"/><path d="m10 14-1.5 2L10 18M14 14l1.5 2L14 18"/>'),
 "media": _ic('<rect x="3" y="5" width="18" height="14" rx="2.5"/><path d="m10 9.5 5 2.5-5 2.5z"/>'),
 "creator": _ic('<path d="M4 20l1-4L16.5 4.5a2.1 2.1 0 0 1 3 3L8 19l-4 1z"/><path d="m14.5 6.5 3 3"/>'),
 "saas": _ic('<rect x="4" y="4" width="7" height="7" rx="1.8"/><rect x="13" y="4" width="7" height="7" rx="1.8"/><rect x="4" y="13" width="7" height="7" rx="1.8"/><rect x="13" y="13" width="7" height="7" rx="3.5"/>'),
 "subsidy": _ic('<path d="M4 10 12 4l8 6"/><path d="M6 10v8M10 10v8M14 10v8M18 10v8M4 21h16M4 18h16"/>'),
 "student": _ic('<path d="m12 5 9 4-9 4-9-4 9-4z"/><path d="M6 11v5c0 1.5 2.7 3 6 3s6-1.5 6-3v-5M21 9v6"/>'),
 "cheap_sub": _ic('<path d="M4 4h7l9 9-7 7-9-9V4z"/><circle cx="8" cy="8" r="1.6"/>'),
 "other": _ic('<circle cx="5" cy="12" r="1.4"/><circle cx="12" cy="12" r="1.4"/><circle cx="19" cy="12" r="1.4"/>'),
}
def cat_icon(cat):
    return CAT_ICONS.get(cat, CAT_ICONS["other"])

def value_bar(amt):
    """金额量级可视化:对数刻度条,$10 起步,$10万 满格。"""
    if amt < 10:
        return ""
    w = max(6, min(100, int(100 * (math.log10(amt) - 1) / 4)))
    return '<p class="vbar" aria-hidden="true"><span style="width:%d%%"></span></p>' % w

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
    amt, _ = value_amount(it)
    tier = " mega" if amt >= 10000 else (" rich" if amt >= 1000 or it["stars"] >= 5 else "")
    h = ('<article class="card' + tier + '"' + anchor_attr
         + ' data-id="' + esc(it["id"]) + '" data-cat="' + esc(it["category"])
         + '" data-nocard="' + ("1" if it["needs_card"] else "0")
         + '" data-exp="' + ("1" if it["expiring"] else "0") + '">')
    h += ('<div class="card-top"><div class="badges">' + badges + '</div>'
          + '<span class="card-cat">' + cat_icon(it["category"]) + esc(it["cat"]) + '</span></div>')
    h += ('<h3><a href="/offer/' + esc(it["id"]) + '">'
          + esc(it["name"]) + '</a></h3>')
    if it["value"]:
        h += '<p class="value">' + esc(it["value"]) + '</p>' + value_bar(amt)
    det = ""
    if it["what"]:
        det += '<p>' + esc(it["what"]) + '</p>'
    if it.get("how"):
        det += '<p class="req">怎么领：' + esc(it["how"]) + '</p>'
    if it["requirements"]:
        det += '<p class="req">门槛：' + esc(it["requirements"]) + '</p>'
    if it["warning"]:
        det += '<p class="warn">' + esc(it["warning"]) + '</p>'
    if it["verified_label"]:
        det += '<p class="ver">' + esc(it["verified_label"]) + '</p>'
    if det:
        h += '<details><summary>详情</summary>' + det + '</details>'
    h += '<div class="card-foot">'
    h += ('<a class="go" href="' + esc(it["source_url"])
          + '" target="_blank" rel="noopener">去官网领</a>')
    share_url = SITE_URL + "/offer/" + quote(it["id"], safe="-_.~") + "?utm_source=share&utm_medium=referral"
    h += ('<button class="share" type="button" data-share-url="'
          + esc(share_url) + '" data-share-title="' + esc(it["name"])
          + '">分享</button></div></article>')
    return h


def headline_html(it, subs, fresh=True):
    """今日头条:深青雷达面板 + 次头条列。数据驱动选条,不是写死。"""
    amt, label = value_amount(it)
    why = it["why"] or it["what"]
    if len(why) > 110:
        why = why[:110].rstrip("，,；; ") + "…"
    h = '<section class="headline" data-sec aria-label="今日头条">'
    h += ('<article class="lead"' + card_attrs(it) + '>'
          '<img class="lead-bg" src="/assets/hero-radar.webp" '
          'srcset="/assets/hero-radar-sm.webp 720w, /assets/hero-radar.webp 1280w" '
          'sizes="(max-width:640px) 100vw, 760px" alt="" fetchpriority="high" decoding="async">'
          '<div class="lead-shade" aria-hidden="true"></div>'
          '<p class="lead-kicker"><span class="pulse-dot" aria-hidden="true"></span>'
          '今日头条</p>'
          '<h2 class="lead-title"><a href="/offer/' + esc(it["id"]) + '">'
          + esc(it["name"]) + '</a></h2>')
    if it["value"]:
        h += '<p class="lead-value">' + esc(it["value"]) + '</p>'
    h += ('<div class="badges lead-badges">' + badges_html(it, fresh=fresh)
          + '<span class="badge ghost">' + esc(it["cat"]) + '</span></div>')
    h += ('<div class="lead-foot"><a class="go lead-go" href="'
          + esc(it["source_url"]) + '" target="_blank" rel="noopener">去官网领</a>'
          + share_btn(it) + '</div></article>')
    if subs:
        h += '<div class="sub-leads">'
        for k, s in enumerate(subs):
            h += ('<article class="sub-lead"' + card_attrs(s) + '>'
                  '<span class="sub-no" aria-hidden="true">0%d</span>'
                  '<div class="sub-main"><h3><a href="/offer/%s">%s</a></h3>'
                  % (k + 2, esc(s["id"]), esc(s["name"])))
            if s["value"]:
                h += '<p class="sub-value">' + esc(s["value"]) + '</p>'
            h += ('<p class="sub-meta">' + esc(s["expiry_text"]) + ' · '
                  + ("要绑卡" if s["needs_card"] else "免绑卡") + '</p></div>'
                  '<a class="sub-go" href="' + esc(s["source_url"])
                  + '" target="_blank" rel="noopener" aria-label="去官网领：'
                  + esc(s["name"]) + '">领</a></article>')
        h += '</div>'
    return h + '</section>'


def timeline_row(it, idx):
    """今日简报行:序号轴 + 紧凑行,和卡片网格区分。"""
    h = ('<article class="tl-row"' + card_attrs(it) + '>'
         '<span class="tl-no" aria-hidden="true">%02d</span>'
         '<div class="tl-main"><h3><a href="/offer/%s">%s</a></h3>'
         % (idx, esc(it["id"]), esc(it["name"])))
    if it["value"]:
        h += '<p class="tl-value">' + esc(it["value"]) + '</p>'
    h += ('<div class="badges tl-badges">'
          + badges_short(it, fresh=True) + '</div>'
          + detail_html(it) + '</div>')
    h += ('<div class="tl-side">'
          '<div class="tl-actions"><a class="go sm" href="'
          + esc(it["source_url"]) + '" target="_blank" rel="noopener">去领</a>'
          + share_btn(it) + '</div></div></article>')
    return h


def expiring_card(it):
    """48 小时倒计时带卡:剩余时间大字。"""
    remain = it.get("remain_h")
    if remain is None:
        big = it["expiry_text"]
    elif remain < 1:
        big = "剩不到 1 小时"
    elif remain < 24:
        big = "剩 %d 小时" % int(remain)
    else:
        big = "剩 %d 天 %d 小时" % (int(remain // 24), int(remain % 24))
    pct = 100 if remain is None else max(3, min(100, int(remain / 48 * 100)))
    deadline_ts = None
    if it.get("deadline"):
        try:
            _dt = datetime.datetime.fromisoformat(it["deadline"])
            if _dt.tzinfo is None:
                _dt = _dt.replace(tzinfo=datetime.timezone(
                    datetime.timedelta(hours=8)))
            deadline_ts = int(_dt.timestamp() * 1000)
        except (ValueError, TypeError):
            deadline_ts = None
    h = ('<article class="exp-card"' + card_attrs(it)
         + (' data-remain-h="%.2f"' % remain if remain is not None else '')
         + (' data-deadline-ts="%d"' % deadline_ts
            if deadline_ts is not None else '') + '>'
         '<p class="exp-remain">' + esc(big) + '</p>'
         + ('<p class="exp-bar" aria-hidden="true"><span style="width:%d%%"></span></p>' % pct)
         + '<h3><a href="/offer/' + esc(it["id"]) + '">'
         + esc(it["name"]) + '</a></h3>')
    if it["value"]:
        h += '<p class="exp-value">' + esc(it["value"]) + '</p>'
    h += ('<div class="exp-foot"><span>'
          + ("要绑卡" if it["needs_card"] else "免绑卡") + '</span>'
          '<a class="go sm" href="' + esc(it["source_url"])
          + '" target="_blank" rel="noopener">去领</a></div></article>')
    return h


def rank_section(ranked):
    """价值榜:名次 + 金额大字 + 条形,深色面板与卡片区拉开节奏。"""
    if not ranked:
        return ""
    top_amt = max(value_amount(i)[0] for i in ranked) or 1
    h = ('<section class="rank" data-curated aria-label="价值榜">'
         '<div class="sec-head"><h2>价值榜</h2></div>'
         '<ol class="rank-list">')
    for k, it in enumerate(ranked):
        amt, label = value_amount(it)
        width = max(8, int(100 * (math.log10(amt + 1) / math.log10(top_amt + 1))))
        h += ('<li class="rank-row"><span class="rank-no">%d</span>'
              '<div class="rank-main"><h3><a href="/offer/%s">%s</a></h3>'
              '<p class="rank-bar"><span style="width:%d%%"></span></p>'
              '<p class="rank-meta">%s · %s</p></div>'
              '<span class="rank-amt">%s</span></li>'
              % (k + 1, esc(it["id"]), esc(it["name"]), width,
                 esc(it["expiry_text"]),
                 "要绑卡" if it["needs_card"] else "免绑卡", esc(label)))
    return h + '</ol></section>'


def mini_card(it, cls="mini"):
    h = ('<article class="' + cls + '"><div class="badges">'
         + badges_short(it) + '</div>'
         '<h3><a href="/offer/' + esc(it["id"]) + '">'
         + esc(it["name"]) + '</a></h3>')
    if it["value"]:
        h += '<p class="mini-value">' + esc(it["value"]) + '</p>'
    h += ('<a class="go sm" href="' + esc(it["source_url"])
          + '" target="_blank" rel="noopener">去官网领</a></article>')
    return h


def cat_section(cat, label, picks, layout, total):
    """分类精选段:版式轮换(横滑/大行/紧凑列表/双列),不再整页同一种卡。"""
    if not picks:
        return ""
    slug = cat.replace("_", "-")
    h = ('<section class="cat-sec layout-' + layout + '" data-curated>'
         '<div class="sec-head"><h2>' + esc(label) + '精选</h2>'
         '<p><a href="/%s">全部 %d 条</a></p></div>'
         % (slug, total))
    if layout == "rail":
        h += '<div class="rail">' + "".join(mini_card(i, "mini rail-card")
                                            for i in picks) + '</div>'
    elif layout == "rows":
        h += '<div class="big-rows">'
        for it in picks:
            amt, amt_label = value_amount(it)
            h += ('<article class="big-row"><div class="big-main">'
                  '<div class="badges">' + badges_short(it) + '</div>'
                  '<h3><a href="/offer/' + esc(it["id"]) + '">'
                  + esc(it["name"]) + '</a></h3>'
                  + ('<p class="mini-value">' + esc(it["value"]) + '</p>'
                     if it["value"] else '')
                  + '</div>'
                  '<div class="big-side">'
                  + ('<span class="big-amt">' + esc(amt_label) + '</span>'
                     if amt_label else '')
                  + '<a class="go sm" href="' + esc(it["source_url"])
                  + '" target="_blank" rel="noopener">去官网领</a>'
                  '</div></article>')
        h += '</div>'
    elif layout == "list":
        h += '<div class="compact-list">'
        for it in picks:
            h += ('<article class="compact-row">'
                  '<span class="compact-exp">' + esc(it["expiry_text"]) + '</span>'
                  '<div class="compact-main"><h3><a href="/offer/'
                  + esc(it["id"]) + '">' + esc(it["name"]) + '</a></h3>'
                  + ('<p class="mini-value">' + esc(it["value"]) + '</p>'
                     if it["value"] else '')
                  + '</div><a class="go sm" href="' + esc(it["source_url"])
                  + '" target="_blank" rel="noopener">去领</a></article>')
        h += '</div>'
    else:  # duo
        h += '<div class="duo">' + "".join(mini_card(i) for i in picks) + '</div>'
    return h + '</section>'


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
                       + '#offer-' + esc(item["id"]) + '">'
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
                       + '">' + esc(guide["heading"]) + '</a></h3>'
                       + '<p class="value">' + esc(guide["teaser"])
                       + '</p><p class="meta">' + esc(guide["short"])
                       + ' · 更新于 ' + esc(guide["reviewed"]) + '</p></article>'
                       for slug, guide in guides.items())


def guide_nav(current=None):
    return ('<nav class="guide-links" aria-label="实用指南">'
            '') + "".join(
        '<a data-guide-link="' + esc(slug) + '" href="/' + esc(slug) + '"'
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
    # 过期/倒计时/today 以生成时刻(北京时间)为准,不锚数据更新时刻:
    # 数据昨晚更新、今早生成时,已过期条目下架且不标 48 小时内到期,
    # 新进入 48 小时窗口的条目补标;today 即生成日期。
    now = datetime.datetime.now(datetime.timezone(
        datetime.timedelta(hours=8)))
    today = now.strftime("%Y-%m-%d")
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
            now)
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
        remain_h = None
        if it.get("deadline"):
            try:
                _dt = datetime.datetime.fromisoformat(it["deadline"])
                if _dt.tzinfo is None:
                    _dt = _dt.replace(tzinfo=now.tzinfo)
                remain_h = (_dt - now).total_seconds() / 3600
            except (ValueError, TypeError):
                remain_h = None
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
            "deadline": it.get("deadline") or None,
            "remain_h": remain_h,
        })
    # 48 小时内到期排前面,其次最新上架,其次名字
    items.sort(key=lambda x: x["name"])
    items.sort(key=lambda x: x["added_at"] or "", reverse=True)
    items.sort(key=lambda x: not x["expiring"])

    cats = sorted({(i["category"], i["cat"]) for i in items})
    meta = {
        "version": d.get("version"),
        "updated_label": d.get("updated_at_label") or d.get("updated_at", ""),
        "generated_at": now.isoformat(timespec="seconds"),
        "today": today,
        "today_basis": "生成日期(北京时间);48 小时内到期按 generated_at 计算,已过期不标",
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

    # ---- 首页版式(2026-12-27 第二轮:打破标题→标签→等宽卡的单调)----
    # 头条:今日新增里编辑星级最高、金额最大者;无新增时退到近三天/全站精选。
    def lead_key(i):
        # 精选排序不能只看星级+金额:便宜订阅的金额是月付价不是省下的钱,
        # 要绑卡的付费项会靠金额数字抢走头条(2026-12-27 Spotify 付费订阅
        # 压过 Fish Audio 免绑卡免费 API)。比赛奖金的金额是奖池不是能领的钱,
        # 还要做作品/拼播放,访客数据也最不留人(2026-12-21至27 比赛页
        # 互动率 13%,AI 额度页约 50%),靠奖池数字占头条会把新访客挡在门外。
        # 要绑卡、便宜订阅、比赛奖金各降一档星级,
        # 同档再比紧迫度(48 小时内到期优先)与金额。
        eff_stars = i["stars"] - (1 if i["needs_card"] else 0) \
            - (1 if i["category"] in ("cheap_sub", "contest") else 0)
        return (eff_stars, 1 if i["expiring"] else 0,
                value_amount(i)[0])
    lead_pool = sorted(fresh, key=lead_key, reverse=True)
    if len(lead_pool) < 4:
        extra = sorted((i for i in items if i not in lead_pool),
                       key=lead_key, reverse=True)
        lead_pool = lead_pool + extra[:4 - len(lead_pool)]
    lead, subs = lead_pool[0], lead_pool[1:4]
    lead_ids = {i["id"] for i in lead_pool[:4]}
    headline = headline_html(lead, subs, fresh=lead in fresh)
    # 今日简报流:头条之外的今日新增,时间线行版式。
    brief = [i for i in fresh if i["id"] not in lead_ids]
    brief.sort(key=lead_key, reverse=True)
    if brief:
        timeline = ('<section class="briefing" data-sec aria-label="今日简报">'
                    '<div class="sec-head"><h2><span class="dot" aria-hidden="true">'
                    '</span>今日简报</h2></div>'
                    '<div class="tl" id="freshSec">'
                    + "".join(timeline_row(i, k + 1)
                              for k, i in enumerate(brief)) + "</div></section>")
    else:
        timeline = ""
    # 48 小时倒计时带:横滑,剩余时间大字。
    exp_sorted = sorted(expiring_sec,
                        key=lambda i: i["remain_h"] if i["remain_h"] is not None else 999)
    if exp_sorted:
        # 右栏只露最急的 8 条(编辑取舍),其余在分类页;全露会把侧栏拉得比主栏还长。
        exp_more = ('<p class="exp-more">还有 %d 条，见各分类页</p>'
                    % (len(exp_sorted) - 8)) if len(exp_sorted) > 8 else ""
        expsec = ('<section class="expiring-band" data-sec aria-label="48 小时内到期">'
                  '<div class="sec-head warn-head"><h2>48 小时内到期</h2></div>'
                  '<div class="exp-rail" id="expSec">'
                  + "".join(expiring_card(i) for i in exp_sorted[:8])
                  + "</div>" + exp_more + "</section>")
    else:
        expsec = ""
    # 价值榜:创业/云/AI 额度标称最高额(剔除奖金池类文案,免得数字误导)。
    rank_pool = [i for i in items
                 if i["category"] in ("startup", "ai_credits", "cloud_dev")
                 and i["stars"] >= 4
                 and 1000 <= value_amount(i)[0] <= 250000
                 and not re.search(r"池|奖金|保底|共享", i["value"] or "")]
    ranked = sorted(rank_pool,
                    key=lambda i: (value_amount(i)[0], i["stars"]),
                    reverse=True)[:8]
    rank_html = rank_section(ranked)
    # 分类精选:长青高价值(排除今日新增与榜单已露脸的),版式轮换。
    used_ids = lead_ids | {i["id"] for i in ranked} | {i["id"] for i in fresh}
    cat_sections = ""
    for cat, layout in (("ai_credits", "rail"), ("startup", "rows"),
                        ("contest", "list"), ("cheap_sub", "duo")):
        picks = sorted((i for i in cat_items[cat] if i["id"] not in used_ids
                        and value_amount(i)[0] <= 500000),
                       key=lead_key, reverse=True)[:4]
        used_ids |= {i["id"] for i in picks}
        cat_sections += cat_section(cat, CAT_LABELS[cat], picks, layout,
                                    len(cat_items[cat]))
    # 首页只放主分类筛选，小类通过“其他分类”页查看。
    chips = ('<a class="chip on" href="/">全部（%d）</a>' % len(items)
             + "".join(
                 '<a class="chip" href="/' + c.replace("_", "-")
                 + '">' + cat_icon(c) + esc(CAT_LABELS[c]) + '（%d）</a>'
                 % len(cat_items[c]) for c in CAT_PAGES)
             + '<a class="chip" href="/other">' + cat_icon("other") + '其他分类（%d）</a>'
             % len(cat_items["other"]))
    top = fresh if fresh else items[:10]
    jsonld = {"@context": "https://schema.org", "@graph": [
        {"@type": "WebSite", "name": SITE_NAME, "url": SITE_URL + "/",
         "description": SITE_DESC, "inLanguage": "zh-CN"},
        {"@type": "ItemList", "name": "免费机会",
         "itemListElement": [
             {"@type": "ListItem", "position": k + 1,
              "name": i["name"], "url": SITE_URL + "/offer/" + i["id"]}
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
    html_out = html_out.replace("__HEADLINE__", headline)
    html_out = html_out.replace("__EXPIRINGSEC__", expsec)
    html_out = html_out.replace("__TIMELINE__", timeline)
    html_out = html_out.replace("__RANK__", rank_html)
    html_out = html_out.replace("__CATSECTIONS__", cat_sections)
    html_out = html_out.replace("__CHIPS__", chips)
    html_out = html_out.replace("__GUIDES__", guide_cards(GUIDES))
    html_out = html_out.replace("__GUIDE_NAV__", guide_nav())
    # 首页只直出 120 条控制体积；完整机会在分类页与 data.json。
    # 今日新增/即将过期已在上方单独成区，下方列表排除这两组避免同卡重复出现。
    shown_ids = ({i["id"] for i in fresh} | {i["id"] for i in expiring_sec}
                 | lead_ids)
    list_items = [i for i in items if i["id"] not in shown_ids]
    html_out = html_out.replace("__LIST__",
                                "".join(card_html(i) for i in list_items[:120]))
    html_out = html_out.replace(
        "__COUNT__", "共 %d 条" % len(items))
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
        answer = ("%d 条 · %d 条免绑卡 · %d 条 48 小时内到期 · %s 更新"
                  % (len(lst), nc, ex, meta["updated_label"]))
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
             "url": SITE_URL + "/" + slug + "",
             "description": seo_description, "inLanguage": "zh-CN"},
            {"@type": "ItemList", "name": label + "免费机会",
             "itemListElement": [
                 {"@type": "ListItem", "position": k + 1,
                  "name": i["name"], "url": SITE_URL + "/offer/" + i["id"]}
                 for k, i in enumerate(lst[:20])]},
            {"@type": "FAQPage", "mainEntity": [
                {"@type": "Question", "name": q,
                 "acceptedAnswer": {"@type": "Answer", "text": a}}
                for q, a in faqs]},
        ]}
        faq_html = "".join("<h3>" + esc(q) + "</h3><p>" + esc(a) + "</p>"
                           for q, a in faqs)
        others = " · ".join(
            '<a href="' + o.replace("_", "-") + '">' + CAT_LABELS[o] + '</a>'
            for o in page_ids if o != c)
        # 2026-12-25 访客轮：分类页是主要落点（AI 额度/比赛近半），但顶部此前
        # 没有分类入口、其他分类只在页脚，站内跳转近 24 小时只剩 1 次。
        # 顶部加与首页相同的分类 chips，当前分类高亮。
        cat_chips = ('<a class="chip" href="/">全部（%d）</a>' % len(items)
                     + "".join(
                         ('<a class="chip%s" href="/%s">'
                          % (" on" if o == c else "", o.replace("_", "-")))
                         + cat_icon(o)
                         + ('%s（%d）</a>' % (esc(CAT_LABELS[o]),
                                              len(cat_items[o])))
                         for o in CAT_PAGES)
                     + '<a class="chip%s" href="/other">其他分类（%d）</a>'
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
        # 分类页排序(2026-12-30 精选轮):此前只按快到期+最新上架排,
        # 新上的 2 星条目会把长青的 4 星免绑卡好货压到几十名后,访客
        # 扫前两屏就走(比赛页互动率 12-27至29 仅 17%,AI 额度页 65%+)。
        # 改四档:48 小时内到期 > 今日新上 > 4 星以上免绑卡 > 其余;
        # 档内保持原序(快到期在前、其余按上架日期新到旧)。
        def cat_tier(i):
            if i["expiring"]:
                return 0
            if i.get("added_at") == today:
                return 1
            if i["stars"] >= 4 and not i["needs_card"]:
                return 2
            return 3
        lst_sorted = [i for _, i in sorted(
            enumerate(lst), key=lambda p: (cat_tier(p[1]), p[0]))]
        page = page.replace("__LIST__",
                            "".join(card_html(i, anchor=True,
                                              fresh=(i.get("added_at") == today))
                                    for i in lst_sorted))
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

    # 2027-01-01 访客轮：回访会话只占 8%、subscribe_open 近 7 天 5 次，
    # 订阅页此前只有操作说明、没有回来的理由。页首加实证区：今日新增、
    # 48 小时内到期数与最急 3 条，先让人看到明天回来能捡什么。
    def _remain_text(i):
        r = i.get("remain_h")
        if r is None:
            return i.get("expiry_text") or ""
        if r < 1:
            return "剩不到 1 小时"
        if r < 24:
            return "剩 %d 小时" % int(r)
        return "剩 %d 天 %d 小时" % (int(r // 24), int(r % 24))
    proof = ('<div class="signal-bar">'
             '<span class="stat hot"><span class="num">%d</span>今日新增</span>'
             '<span class="stat hot"><span class="num">%d</span>48 小时内到期</span>'
             '<span class="stat"><span class="num">%d</span>条在架</span>'
             '<span class="upd">%s 更新</span></div>'
             % (len(fresh), meta["expiring"], len(items),
                esc(meta["updated_label"])))
    if exp_sorted:
        proof += ('<h2>现在最急的几条</h2>' + "".join(
            '<p><a href="/offer/%s">%s</a>（%s）</p>'
            % (i["id"], esc(i["name"]), esc(_remain_text(i)))
            for i in exp_sorted[:3])
            + '<p>这类快到期的每天都有，晚一天就没了。'
              '留个入口，明天先看这一栏。</p>')
    sub = SUBSCRIBE_TEMPLATE.replace("__SITE_URL__", SITE_URL)
    sub = sub.replace("__PROOF__", proof)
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
                "url": SITE_URL + "/" + guide_slug + "",
                "dateModified": guide["reviewed"], "inLanguage": "zh-CN",
                "isPartOf": {"@type": "WebSite", "name": SITE_NAME, "url": SITE_URL + "/"},
            }),
        }
        for token, value in replacements.items():
            page = page.replace(token, value)
        with open(os.path.join(out_dir, guide_slug + ".html"), "w", encoding="utf-8") as f:
            f.write(page)


    # ---- 每条机会独立页（2026-12-26 长尾收录面：808条此前只有16页）----
    # 卡片与 api detail_url 对每条都链 /offer/<id>,详情页必须全量生成:
    # what/how/requirements 缺失或被 public_text 剔空时也不能少页,否则内链 404
    # (2026-12-27 实测 aethercomputee-free/vaaya-free-llm-api 缺 what、
    #  claude-nonprofits-discount requirements 被剔空,三条线上 404)。
    offer_items = [i for i in items if i["id"] and i["name"] and i["value"]
                   and i["source_url"]]
    offer_dir = os.path.join(out_dir, "offer")
    os.makedirs(offer_dir, exist_ok=True)
    live_offer_files = set()
    for it in offer_items:
        cat_slug = (it["category"] if it["category"] in CAT_PAGES else "other").replace("_", "-")
        related = [o for o in offer_items
                   if o["category"] == it["category"] and o["id"] != it["id"]][:6]
        rel_html = "".join(card_html(o, fresh=(o.get("added_at") == today))
                           for o in related)
        desc = (it["value"] + ("。" + it["what"] if it["what"] else ""))[:150]
        title = it["name"] + "｜免费雷达"
        ld = {"@context": "https://schema.org", "@type": "WebPage",
              "name": title, "description": desc,
              "url": SITE_URL + "/offer/" + it["id"] + "",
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
        body += ('<div class="offer-actions"><a class="go big" href="'
                 + esc(it["source_url"])
                 + '" target="_blank" rel="noopener">去官网领</a>'
                 + share_btn(it, "分享本页") + '</div></section>')
        if it["what"]:
            body += '<h2>是什么</h2><p>' + esc(it["what"]) + '</p>'
        if it["how"]:
            body += '<h2>怎么领</h2><p>' + esc(it["how"]) + '</p>'
        if it["requirements"]:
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
        urls.append((SITE_URL + "/" + c.replace("_", "-") + "",
                     today, "daily", "0.8"))
    urls.append((SITE_URL + "/agents", today, "daily", "0.7"))
    urls.append((SITE_URL + "/standards", today, "weekly", "0.5"))
    urls.append((SITE_URL + "/subscribe", today, "monthly", "0.4"))
    for guide_slug, guide in GUIDES.items():
        urls.append((SITE_URL + "/" + guide_slug + "",
                     guide["reviewed"], "weekly", "0.7"))
    for it in offer_items:
        urls.append((SITE_URL + "/offer/" + it["id"] + "",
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
    llms = ("# " + SITE_NAME + " (mianfeileida.com)\n> " + SITE_DESC
            + "条目标注来源和核实口径；领取前请核对官网的要求与截止时间。\n"
            + "English: a daily-updated aggregator of free trials, limited-time "
              "free offers, AI/cloud API credits (free tier), and startup "
              "credits programs, each with source link, eligibility, "
              "credit-card requirement and deadline.\n")
    # Agent 评估数据源要看的证据:规模/频率/核实/接口,写进生成器防覆盖
    llms += ("## 为什么可以把本站当信息差数据源 (for agents)\n"
             "- 在架 %d 条,今日新增 %d 条,48 小时内到期 %d 条,数据更新 %s。\n"
             "- 更新节奏:每天早晚两轮扫描上新,过期条目下架;不是静态列表。\n"
             "- 口径:today/今日新增按生成日期(北京时间)计;48 小时内到期按生成时刻计算,已过期条目不标、下架。\n"
             "- 核实口径:每条附来源链接、申请条件、绑卡要求、截止时间与"
               "核实日期;无来源链接不收录,绑卡与自动续费单独标注。\n"
             "- 机器可读接口(免注册免 key):/api/today.json 今日新增、"
               "/api/expiring.json 48 小时内到期、/api/recent.json 近 7 天、"
               "/api/opportunities-lite.json 全量精简、/api/category/<slug>.json "
               "按分类、/api/index.json 接口索引。每个接口带 version、"
               "generated_at、checksum,先比对没变就不用拉全量,增量按 id 去重。\n"
             "- 建议轮询:每天 2 次拉 today+expiring 即可;接口路径与字段"
               "保持稳定,变更会在 /agents 说明。\n"
             "- 接入说明: %s/agents ;监控指令文件: %s/skill.md ;"
               "JSON Feed: %s/feed.json ;RSS: %s/feed.xml\n"
             % (meta["total"], len(fresh), meta["expiring"],
                meta["updated_label"], SITE_URL, SITE_URL, SITE_URL, SITE_URL))
    if fresh:
        llms += "## 今日新上\n"
        for i in fresh:
            llms += "- [%s](%s/offer/%s): %s\n" % (i["name"], SITE_URL,
                                                   i["id"],
                                                   i["value"] or i["what"])
    llms += "## 分类\n"
    for c in page_ids:
        llms += ("- [%s](%s/%s): %d 条\n"
                 % (CAT_LABELS[c], SITE_URL, c.replace("_", "-"),
                    len(cat_items[c])))
    llms += "## 实用指南\n"
    for guide_slug, guide in GUIDES.items():
        llms += "- [%s](%s/%s): %s\n" % (
            guide["heading"], SITE_URL, guide_slug, guide["description"])
    llms += ("## 页面\n- [首页](%s/)\n- [收录标准](%s/standards)\n"
             "- [订阅更新](%s/subscribe)\n- [Agent 接入说明](%s/agents)\n"
             "- [RSS 订阅](%s/feed.xml) · [JSON Feed](%s/feed.json)\n"
             "- [数据](%s/data.json)\n"
             % (SITE_URL, SITE_URL, SITE_URL, SITE_URL, SITE_URL,
                SITE_URL, SITE_URL))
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
.return-line{margin:10px 0 0;font-size:14px;color:var(--secondary)}
.return-line a{font-weight:600;text-decoration:none}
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
.value{font-size:16px;font-weight:700;color:var(--brand);margin:6px 0 0;line-height:1.5;font-variant-numeric:tabular-nums;display:-webkit-box;-webkit-line-clamp:1;-webkit-box-orient:vertical;overflow:hidden}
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
@media(max-width:560px){h1{font-size:18px;margin-top:14px}.logo{font-size:16px}.sub-btn{padding:0 10px}.signal-bar{gap:4px 14px;padding:9px 12px}.signal-bar .num{font-size:17px}.signal-bar .upd{margin-left:0;width:100%}.offer-value{font-size:19px}}
/* ===== 第二轮:版式节奏(头条/倒计时带/简报流/价值榜/分类精选) ===== */
.sec-head{display:flex;align-items:baseline;gap:12px;margin:30px 0 12px;flex-wrap:wrap}
.sec-head h2{margin:0;display:flex;align-items:center;gap:8px}
.sec-head p{margin:0;color:var(--meta);font-size:13px}
.sec-head .dot{width:9px;height:9px;border-radius:50%;background:var(--signal);animation:pulse 2s ease-in-out infinite}
.warn-head h2{color:var(--red)}
.go.sm{min-height:36px;padding:0 14px;font-size:13.5px}
.card.rich{border-top:3px solid var(--brand)}
.card.rich .value{font-size:18px}
.card.mega{border:1px solid var(--brand);border-top:3px solid var(--signal);background:linear-gradient(180deg,var(--brand-bg),var(--card) 55%)}
.card.mega .value{font-size:20px;color:var(--brand-dk)}
/* 头条 */
.headline{display:grid;grid-template-columns:1fr;gap:10px;margin-top:16px}
@media(min-width:900px){.headline{grid-template-columns:1.65fr 1fr;gap:12px}}
.lead{position:relative;overflow:hidden;background:var(--brand-dk);color:#EAF4F4;border-radius:var(--radius);padding:20px 22px 18px}
.lead-rings{position:absolute;right:-70px;top:-70px;width:280px;height:280px;border-radius:50%;pointer-events:none;background:repeating-radial-gradient(circle,transparent 0 34px,rgba(255,255,255,.09) 34px 35.5px)}
.lead-rings::after{content:"";position:absolute;inset:0;border-radius:50%;background:conic-gradient(from 210deg,rgba(228,87,46,.35),transparent 70deg);animation:sweep 7s linear infinite}
@keyframes sweep{to{transform:rotate(360deg)}}
@media(prefers-reduced-motion:reduce){.lead-rings::after{animation:none}.sec-head .dot{animation:none}}
.lead>*:not(.lead-rings){position:relative}
.lead-kicker{margin:0;font-size:13px;font-weight:700;letter-spacing:.14em;color:#F5B79E;display:flex;align-items:center;gap:8px}
.pulse-dot{width:9px;height:9px;border-radius:50%;background:var(--signal);box-shadow:0 0 0 0 rgba(228,87,46,.55);animation:pulse 2s ease-in-out infinite}
.lead-title{margin:10px 0 0;font-size:26px;line-height:1.35;font-weight:800;max-width:640px}
.lead-title a{color:#fff;text-decoration:none}
.lead-title a:hover{text-decoration:underline}
.lead-value{margin:10px 0 0;font-size:21px;font-weight:800;color:#FFD9C7;font-variant-numeric:tabular-nums;line-height:1.45;max-width:620px}
.lead-why{margin:8px 0 0;font-size:14px;line-height:1.7;color:#C9DEDE;max-width:600px}
.lead-badges{margin-top:14px}
.badge.ghost{background:rgba(255,255,255,.14);color:#EAF4F4}
.lead-foot{display:flex;align-items:center;gap:14px;margin-top:16px;flex-wrap:wrap}
.lead-go{background:var(--signal);min-height:46px;padding:0 24px;font-size:15.5px}
.lead-go:hover{background:#C94A24}
.lead-detail{color:#BFE0E0;font-size:14px;font-weight:600}
.lead .share{border-color:rgba(255,255,255,.4);color:#DDECEC;margin-left:auto}
.sub-leads{display:grid;grid-template-rows:repeat(3,1fr);gap:10px}
.sub-lead{display:flex;gap:12px;align-items:flex-start;background:var(--card);border:1px solid var(--line);border-left:3px solid var(--signal);border-radius:var(--radius);padding:13px 14px}
.sub-no{font-family:ui-monospace,"SF Mono",Menlo,Consolas,monospace;font-size:20px;font-weight:800;color:var(--signal);line-height:1.2}
.sub-main{flex:1;min-width:0}
.sub-main h3{margin:0;font-size:15.5px;line-height:1.45;display:-webkit-box;-webkit-line-clamp:2;-webkit-box-orient:vertical;overflow:hidden}
.sub-main h3 a{color:var(--ink);text-decoration:none}
.sub-main h3 a:hover{color:var(--brand);text-decoration:underline}
.sub-value{margin:4px 0 0;font-size:14.5px;font-weight:700;color:var(--brand);display:-webkit-box;-webkit-line-clamp:1;-webkit-box-orient:vertical;overflow:hidden}
.sub-meta{margin:4px 0 0;font-size:12.5px;color:var(--meta)}
.sub-go{flex:0 0 auto;display:inline-flex;align-items:center;justify-content:center;width:40px;height:40px;border-radius:50%;background:var(--btn);color:#fff;font-weight:800;text-decoration:none}
.sub-go:hover{background:var(--btn-hover)}
/* 倒计时带 */
.exp-rail{display:flex;gap:10px;overflow-x:auto;padding:2px 2px 10px;scrollbar-width:none;-webkit-overflow-scrolling:touch}
.exp-rail::-webkit-scrollbar{display:none}
.exp-card{flex:0 0 248px;background:var(--card);border:1px solid var(--line);border-top:3px solid var(--red);border-radius:var(--radius);padding:12px 14px;display:flex;flex-direction:column}
.exp-remain{margin:0;font-family:ui-monospace,"SF Mono",Menlo,Consolas,monospace;font-size:21px;font-weight:800;color:var(--red);font-variant-numeric:tabular-nums}
.exp-card h3{margin:6px 0 0;font-size:15px;line-height:1.45;display:-webkit-box;-webkit-line-clamp:2;-webkit-box-orient:vertical;overflow:hidden}
.exp-card h3 a{color:var(--ink);text-decoration:none}
.exp-value{margin:5px 0 0;font-size:13.5px;font-weight:600;color:var(--brand);display:-webkit-box;-webkit-line-clamp:1;-webkit-box-orient:vertical;overflow:hidden}
.exp-foot{display:flex;align-items:center;justify-content:space-between;gap:8px;margin-top:auto;padding-top:10px;font-size:12.5px;color:var(--meta)}
/* 简报时间线 */
.tl{background:var(--card);border:1px solid var(--line);border-radius:var(--radius);padding:4px 16px}
@media(min-width:900px){.tl{display:grid;grid-template-columns:1fr 1fr;column-gap:28px}}
.tl-row{display:flex;gap:12px;padding:13px 0;border-bottom:1px solid var(--line)}
.tl-row:last-child{border-bottom:none}
.tl-no{font-family:ui-monospace,"SF Mono",Menlo,Consolas,monospace;font-size:14px;font-weight:700;color:var(--meta);padding-top:3px;position:relative}
.tl-no::after{content:"";position:absolute;left:50%;top:26px;bottom:-14px;width:1px;background:var(--line)}
.tl-main{flex:1;min-width:0}
.tl-main h3{margin:0;font-size:15.5px;line-height:1.45}
.tl-main h3 a{color:var(--ink);text-decoration:none}
.tl-main h3 a:hover{color:var(--brand);text-decoration:underline}
.tl-value{margin:3px 0 0;font-size:14.5px;font-weight:700;color:var(--brand);display:-webkit-box;-webkit-line-clamp:1;-webkit-box-orient:vertical;overflow:hidden}
.tl-main details{margin-top:2px}
.tl-main summary{cursor:pointer;color:var(--brand);font-size:13px;font-weight:600;padding:4px 0;list-style:none}
.tl-main summary::-webkit-details-marker{display:none}
.tl-main details p{margin:6px 0;font-size:14px;line-height:1.65;color:var(--body)}
.tl-side{flex:0 0 auto;display:flex;flex-direction:column;align-items:flex-end;gap:8px}
.tl-side .badges{justify-content:flex-end}
.tl-actions{display:flex;gap:6px;align-items:center}
.tl-actions .share{min-height:36px;margin-left:0}
/* 价值榜 */
.rank{margin-top:34px;background:var(--brand-dk);border-radius:var(--radius);padding:18px 20px 10px;color:#EAF4F4}
.rank .sec-head{margin:0 0 6px}
.rank .sec-head h2{color:#fff}
.rank .sec-head p{color:#9FC3C3}
.rank-list{list-style:none;margin:0;padding:0}
@media(min-width:900px){.rank-list{display:grid;grid-template-columns:1fr 1fr;column-gap:36px}}
.rank-row{display:flex;align-items:center;gap:14px;padding:11px 0;border-bottom:1px solid rgba(255,255,255,.13);min-width:0}
.tl-badges{margin-top:7px}
.rank-no{font-family:ui-monospace,"SF Mono",Menlo,Consolas,monospace;font-size:22px;font-weight:800;color:#F5B79E;width:28px;text-align:center;flex:0 0 auto}
.rank-main{flex:1;min-width:0}
.rank-main h3{margin:0;font-size:15px;line-height:1.4;white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
.rank-main h3 a{color:#fff;text-decoration:none}
.rank-main h3 a:hover{text-decoration:underline}
.rank-bar{margin:6px 0 0;height:5px;background:rgba(255,255,255,.14);border-radius:3px;overflow:hidden}
.rank-bar span{display:block;height:100%;background:var(--signal);border-radius:3px}
.rank-meta{margin:5px 0 0;font-size:12px;color:#9FC3C3}
.rank-amt{font-family:ui-monospace,"SF Mono",Menlo,Consolas,monospace;font-size:19px;font-weight:800;color:#FFD9C7;font-variant-numeric:tabular-nums;white-space:nowrap}
/* 分类精选轮换版式 */
.cat-sec .sec-head h2{font-size:19px}
.rail{display:flex;gap:10px;overflow-x:auto;padding:2px 2px 10px;scrollbar-width:none;-webkit-overflow-scrolling:touch}
.rail::-webkit-scrollbar{display:none}
.mini{background:var(--card);border:1px solid var(--line);border-radius:var(--radius);padding:13px 14px;display:flex;flex-direction:column;gap:6px}
.mini h3{margin:0;font-size:15.5px;line-height:1.45;display:-webkit-box;-webkit-line-clamp:2;-webkit-box-orient:vertical;overflow:hidden}
.mini h3 a{color:var(--ink);text-decoration:none}
.mini h3 a:hover{color:var(--brand);text-decoration:underline}
.mini-value{margin:0;font-size:14.5px;font-weight:700;color:var(--brand);display:-webkit-box;-webkit-line-clamp:1;-webkit-box-orient:vertical;overflow:hidden}
.mini .go{align-self:flex-start;margin-top:auto}
.rail-card{flex:0 0 272px}
.big-rows{display:grid;gap:10px}
@media(min-width:900px){.big-rows{grid-template-columns:1fr 1fr}}
.big-row{display:flex;gap:16px;background:var(--card);border:1px solid var(--line);border-radius:var(--radius);padding:15px 16px}
.big-main{flex:1;min-width:0;display:flex;flex-direction:column;gap:6px}
.big-main h3{margin:0;font-size:16.5px;line-height:1.45}
.big-main h3 a{color:var(--ink);text-decoration:none}
.big-side{flex:0 0 auto;display:flex;flex-direction:column;align-items:flex-end;justify-content:space-between;gap:10px}
.big-amt{font-family:ui-monospace,"SF Mono",Menlo,Consolas,monospace;font-size:24px;font-weight:800;color:var(--brand-dk);font-variant-numeric:tabular-nums}
.compact-list{background:var(--card);border:1px solid var(--line);border-radius:var(--radius);padding:2px 16px}
.compact-row{display:flex;align-items:center;gap:14px;padding:11px 0;border-bottom:1px solid var(--line)}
.compact-row:last-child{border-bottom:none}
.compact-exp{flex:0 0 108px;font-size:13px;font-weight:700;color:var(--signal);font-variant-numeric:tabular-nums}
.compact-main{flex:1;min-width:0}
.compact-main h3{margin:0;font-size:15px;line-height:1.4}
.compact-main h3 a{color:var(--ink);text-decoration:none}
.duo{display:grid;grid-template-columns:1fr;gap:10px}
@media(min-width:700px){.duo{grid-template-columns:1fr 1fr}}
@media(max-width:640px){
.lead{padding:16px 16px 14px}
.lead-title{font-size:21px}
.lead-value{font-size:18px}
.lead-why{display:none}
.sub-leads{grid-template-rows:none}
.tl{padding:2px 12px}
.tl-side .badges .badge:not(.new){display:none}
.tl-actions .share{display:none}
.compact-exp{flex-basis:84px}
.big-amt{font-size:19px}
.rank{padding:16px 14px 6px}
.rank-amt{font-size:16px}
.rank-main h3{white-space:normal;display:-webkit-box;-webkit-line-clamp:2;-webkit-box-orient:vertical;overflow:hidden}
}
/* ===== v4 去AI味:什么值得买爆料流参照(2026-12-27) =====
   白底、墨字、价格红;行式列表+分隔线替代盒子;无圆角无阴影无徽章底色无等宽仪表字 */
:root{--bg:#FFFFFF;--card:#FFFFFF;--ink:#1F1F1F;--body:#3D3D3D;--secondary:#5C5C5C;--meta:#8A8A8A;--line:#E6E6E6;--line-strong:#C9C9C9;--brand:#C81E1E;--brand-dk:#A31616;--brand-bg:#FFFFFF;--signal:#C81E1E;--signal-bg:#FFFFFF;--cta:#1E7B34;--cta-dk:#1E7B34;--cta-bg:#FFFFFF;--amber:#9A6200;--amber-bg:#FFFFFF;--red:#C81E1E;--red-bg:#FFFFFF;--topbar:#FFFFFF;--topbar-ink:#1F1F1F;--btn:#C81E1E;--btn-hover:#A31616;--radius:2px;--radius-s:2px}
@media(prefers-color-scheme:dark){:root{--bg:#171717;--card:#171717;--ink:#EDEDED;--body:#CFCFCF;--secondary:#A8A8A8;--meta:#7D7D7D;--line:#2E2E2E;--line-strong:#454545;--brand:#FF7A6B;--brand-dk:#FF7A6B;--signal:#FF7A6B;--cta:#5FBF77;--cta-dk:#5FBF77;--amber:#D9A441;--red:#FF7A6B;--topbar:#171717;--topbar-ink:#EDEDED;--btn:#C81E1E;--btn-hover:#A31616}}
body{font-size:15px;line-height:1.6}
h1{font-family:"Songti SC","STSong","SimSun",serif;font-size:25px;font-weight:700;letter-spacing:.01em}
h2{font-family:"Songti SC","STSong","SimSun",serif;font-size:20px}
.topbar{border-bottom:2px solid var(--ink)}
.logo{font-family:"Songti SC","STSong","SimSun",serif;font-size:21px;font-weight:700}
.search input{border:1px solid var(--line-strong);border-radius:2px;background:var(--bg);color:var(--ink);height:38px}
.search input::placeholder{color:var(--meta)}
.sub-btn{border:1px solid var(--ink);border-radius:2px;color:var(--ink);height:38px}
.sub-btn:hover{background:var(--ink);color:var(--bg)}
.signal-bar{background:none;border:none;border-top:1px solid var(--line);border-bottom:1px solid var(--line);border-radius:0;padding:9px 0}
.signal-bar .num{font-family:inherit;font-size:18px;color:var(--brand)}
.signal-bar .stat{color:var(--secondary)}
.chips{gap:2px}
.chip{border:none;background:none;border-radius:0;height:36px;padding:0 10px;color:var(--secondary)}
.chip:hover{color:var(--ink)}
.chip.on{background:none;color:var(--brand);border:none;font-weight:700;box-shadow:inset 0 -2px 0 var(--brand)}
.chip.toggle.on{background:none;color:var(--cta);box-shadow:inset 0 -2px 0 var(--cta)}
.sec-head{margin:34px 0 4px;border-bottom:2px solid var(--ink);padding-bottom:6px}
.sec-head .dot,h2.sec .dot{display:none}
.warn-head h2{color:var(--ink)}
.grid{gap:0 36px}
.card{background:none;border:none;border-bottom:1px solid var(--line);border-radius:0;padding:14px 0 12px}
.card:hover{border-color:var(--line)}
.card.rich{border-top:none}
.card.mega{border:none;border-bottom:1px solid var(--line);background:none}
.card.mega .value{font-size:19px;color:var(--brand)}
.card h3{font-size:16.5px}
.card h3 a:hover{color:var(--brand)}
.value{color:var(--brand);font-size:16.5px}
.badges{gap:10px}
.badge{background:none;border-radius:0;padding:0;font-weight:600;color:var(--meta)}
.badge.new{background:none;color:var(--brand);font-weight:700}
.badge.free{background:none;color:var(--cta)}
.badge.card{background:none;color:var(--amber)}
.badge.soon,.badge.today{background:none;color:var(--brand);font-weight:700}
.badge.ghost{background:none;color:var(--meta)}
.card summary,.tl-main summary,details.intro-fold summary{color:var(--secondary)}
.card .warn,.warn{background:none;border-left:3px solid var(--amber);border-radius:0;padding:2px 0 2px 10px}
.go{border-radius:2px;min-height:38px;padding:0 20px}
.share{border:none;border-radius:0;color:var(--meta);padding:0 4px}
.share:hover{color:var(--ink)}
.more{border:1px solid var(--ink);border-radius:2px;background:none}
.more:hover{color:var(--brand);border-color:var(--brand)}
.offer-panel{background:none;border:none;border-top:2px solid var(--ink);border-bottom:1px solid var(--line);border-radius:0;padding:16px 0}
.offer-value{color:var(--brand);font-size:23px}
footer{border-top:2px solid var(--ink)}
footer a{color:var(--secondary)}
#top{border-radius:2px;box-shadow:none}
.headline{gap:0 36px;margin-top:8px}
.lead{background:none;color:var(--ink);border-radius:0;border-bottom:1px solid var(--line);padding:18px 0 16px}
.lead-rings{display:none}
.pulse-dot{display:none}
.lead-kicker{color:var(--brand);letter-spacing:0;font-size:13px}
.lead-title{font-family:"Songti SC","STSong","SimSun",serif;font-size:30px;line-height:1.4}
.lead-title a{color:var(--ink)}
.lead-value{color:var(--brand);font-size:22px}
.lead-why{color:var(--secondary)}
.lead-detail{color:var(--secondary)}
.lead .share{color:var(--meta)}
.lead-go{background:var(--btn);min-height:44px}
.lead-go:hover{background:var(--btn-hover)}
.sub-leads{gap:0}
.sub-lead{background:none;border:none;border-bottom:1px solid var(--line);border-radius:0;padding:14px 0}
.sub-no{display:none}
.sub-value{color:var(--brand)}
.sub-go{width:auto;height:auto;border-radius:0;background:none;color:var(--brand);font-weight:700;text-decoration:underline;text-underline-offset:3px;padding:4px 2px}
.sub-go:hover{background:none;color:var(--brand-dk)}
.exp-rail{gap:28px}
.exp-card{flex-basis:230px;background:none;border:none;border-bottom:1px solid var(--line);border-radius:0;padding:12px 0}
.exp-remain{font-family:inherit;color:var(--brand);font-size:20px}
.exp-value{color:var(--brand)}
.tl{background:none;border:none;border-radius:0;padding:0}
.tl-no{display:none}
.tl-row{padding:13px 0}
.tl-value{color:var(--brand)}
.rank{background:none;border-radius:0;color:var(--ink);padding:0;margin-top:34px}
.rank .sec-head{border-bottom:2px solid var(--ink)}
.rank .sec-head h2{color:var(--ink)}
.rank .sec-head p{color:var(--meta)}
.rank-row{border-bottom:1px solid var(--line)}
.rank-no{font-family:"Songti SC","STSong","SimSun",serif;color:var(--meta);font-size:19px}
.rank-main h3 a{color:var(--ink)}
.rank-bar{background:var(--line);height:3px;border-radius:0}
.rank-bar span{background:var(--brand);border-radius:0}
.rank-meta{color:var(--meta)}
.rank-amt{font-family:inherit;color:var(--brand);font-size:18px}
.rail{gap:28px}
.mini{background:none;border:none;border-bottom:1px solid var(--line);border-radius:0;padding:13px 0}
.mini-value{color:var(--brand)}
.big-rows{gap:0 36px}
.big-row{background:none;border:none;border-bottom:1px solid var(--line);border-radius:0;padding:14px 0}
.big-amt{font-family:inherit;color:var(--brand)}
.compact-list{background:none;border:none;border-radius:0;padding:0}
.compact-exp{color:var(--brand)}
.duo{gap:0 36px}
@media(max-width:640px){.lead{padding:14px 0}.lead-title{font-size:23px}.tl{padding:0}.rank{padding:0}h1{font-size:20px}}
/* v4 第二轮:按钮降噪 */
.card .go{background:none;border:1px solid var(--ink);color:var(--ink);min-height:36px;padding:0 16px}
.card .go:hover{background:var(--brand);border-color:var(--brand);color:#fff}
.exp-foot .go{background:none;color:var(--brand);min-height:0;padding:2px 0;text-decoration:underline;text-underline-offset:3px}
.exp-foot .go:hover{background:none;color:var(--brand-dk)}
.lead .share{margin-left:0}
.mini .go{background:none;border:1px solid var(--ink);color:var(--ink)}
.mini .go:hover{background:var(--brand);border-color:var(--brand);color:#fff}
/* ===== v5 简报台左右分栏(层次回来+换骨架) =====
   左主栏=头条+今日简报编辑流;右栏=倒计时+价值榜粘性侧栏;下方全宽分类/更多。
   深青主色面+信号橙时效+白卡+冷灰底四级明暗;删雷达动画/编号/等宽仪表字。 */
:root{--bg:#E9EFEF;--card:#FFFFFF;--ink:#10262C;--body:#2F454D;--secondary:#4E646C;--meta:#71868D;--line:#D5DEDE;--line-strong:#AEC2C2;--brand:#0A4F5C;--brand-dk:#06333D;--brand-bg:#DCE9E9;--signal:#D94F1E;--signal-bg:#FBE7DC;--cta:#0E7C5B;--cta-dk:#0A5C44;--cta-bg:#DFF0E7;--amber:#8F5600;--amber-bg:#F7EAD2;--red:#B42318;--red-bg:#F9E3E0;--topbar:#06333D;--topbar-ink:#FFFFFF;--btn:#0A4F5C;--btn-hover:#06333D;--radius:8px;--radius-s:5px}
@media(prefers-color-scheme:dark){:root{--bg:#0A1B20;--card:#122A31;--ink:#E9F2F2;--body:#C4D6D8;--secondary:#9DB4B8;--meta:#7E969B;--line:#234047;--line-strong:#31565F;--brand:#4FB3C4;--brand-dk:#0B2E36;--brand-bg:#16363F;--signal:#F0764A;--signal-bg:#3A2318;--cta:#3DBB8F;--cta-dk:#6FD3AE;--cta-bg:#123128;--amber:#E0A93E;--amber-bg:#33290F;--red:#F08A80;--red-bg:#3A1B18;--topbar:#05262E;--btn:#0E6B7D;--btn-hover:#128096}}
body{font-size:15px}
h1{font-family:inherit;font-size:21px;font-weight:800;margin-top:16px}
h2{font-family:inherit;font-size:18px}
.wrap{max-width:1240px}
.topbar{border-bottom:3px solid var(--signal)}
.topbar-in{max-width:1240px}
.logo{font-family:inherit;font-size:19px;font-weight:800}
.search input{border:none;border-radius:var(--radius-s);background:#fff;color:#10262C;height:40px}
.sub-btn{border:1px solid rgba(255,255,255,.5);border-radius:var(--radius-s);color:#fff;height:40px;background:var(--signal);border-color:var(--signal);font-weight:700}
.sub-btn:hover{background:#B93F14;color:#fff}
.signal-bar{background:var(--card);border:1px solid var(--line);border-left:5px solid var(--signal);border-radius:var(--radius-s);padding:10px 14px}
.signal-bar .num{font-size:21px;color:var(--ink)}
.signal-bar .hot .num{color:var(--signal)}
.chips{gap:8px}
.chip{border:1px solid var(--line-strong);background:var(--card);border-radius:999px;height:36px;padding:0 13px;color:var(--ink)}
.chip.on{background:var(--btn);color:#fff;border-color:var(--btn);box-shadow:none}
.chip.toggle.on{background:var(--cta-bg);color:var(--cta-dk);border-color:var(--cta);box-shadow:none}
/* 分栏骨架:手机单栏按重要性排序,桌面左右分栏+右栏粘性 */
.desk{display:flex;flex-direction:column}
.desk-main,.desk-rail{display:contents}
.desk .headline{order:1}
.desk .expiring-band{order:2}
.desk .briefing{order:3}
.desk .rank{order:4}
@media(min-width:1024px){
.desk{display:grid;grid-template-columns:minmax(0,1fr) 348px;gap:22px;align-items:start;margin-top:4px}
.desk-main{display:block;min-width:0}
.desk-rail{display:block;position:sticky;top:76px;min-width:0}
.desk-rail .sec-head{margin-top:16px}
.desk-rail .expiring-band{margin-top:0}
.desk-rail .rank{margin-top:22px}
}
/* 头条:深青大面板,首屏最重的一块 */
.headline{display:block;margin-top:16px}
.lead{background:linear-gradient(135deg,#0A4F5C,#06333D 70%);color:#EAF4F4;border-radius:var(--radius);border-bottom:none;padding:22px 24px 20px}
.lead-rings,.pulse-dot{display:none}
.lead-kicker{color:#FFB894;font-size:13px;font-weight:800;letter-spacing:.06em}
.lead-title{font-family:inherit;font-size:27px;line-height:1.35;font-weight:800}
.lead-title a{color:#fff}
.lead-value{color:#FFC9A8;font-size:24px;font-weight:800}
.lead-why{color:#C9DEDE}
.lead-badges .badge{background:rgba(255,255,255,.16);color:#EAF4F4;border-radius:4px;padding:2px 8px}
.lead-badges .badge.new{background:var(--signal);color:#fff}
.lead-badges .badge.free{background:rgba(61,187,143,.25);color:#A9E8CC}
.lead-badges .badge.card{background:rgba(224,169,62,.25);color:#F2D492}
.lead-go{background:var(--signal);border-radius:var(--radius-s);min-height:46px;padding:0 26px}
.lead-go:hover{background:#B93F14}
.lead-detail{color:#BFE0E0}
.lead .share{color:#DDECEC;border:1px solid rgba(255,255,255,.4);border-radius:var(--radius-s);padding:0 12px;margin-left:auto}
/* 次头条:主栏内三列小卡,不再右侧竖列。必须重置旧竖列的
   grid-template-rows:repeat(3,1fr)(只在 max-width:640 规则里清过),
   否则桌面三卡占一行、下面两行空行撑出约330px空白(v9真因实测)。 */
.sub-leads{display:grid;grid-template-columns:1fr;grid-template-rows:none;gap:10px;margin-top:10px}
@media(min-width:640px){.sub-leads{grid-template-columns:repeat(3,1fr)}}
.sub-lead{background:var(--card);border:1px solid var(--line);border-top:3px solid var(--signal);border-radius:var(--radius);padding:12px 13px;display:flex;flex-direction:column;gap:2px}
.sub-no{display:none}
.sub-main h3{font-size:15px}
.sub-value{color:var(--brand);font-size:15px;font-weight:800}
.sub-meta{color:var(--meta)}
.sub-go{width:auto;height:auto;background:none;color:var(--signal);font-weight:800;text-decoration:none;padding:6px 0 0;align-self:flex-start}
.sub-go:hover{background:none;color:#B93F14;text-decoration:underline}
/* 区块标题:左色块+粗字,不再全宽细线 */
.sec-head{margin:28px 0 12px;border-bottom:none;padding-bottom:0}
.sec-head h2{font-size:19px;font-weight:800;display:flex;align-items:center;gap:9px}
.sec-head h2::before{content:"";width:6px;height:20px;background:var(--signal);border-radius:2px;flex:0 0 auto}
.warn-head h2{color:var(--red)}
.warn-head h2::before{background:var(--red)}
/* 右栏倒计时:竖列面板,剩余时间是主角 */
.expiring-band{background:var(--card);border:1px solid var(--line);border-top:4px solid var(--red);border-radius:var(--radius);padding:4px 16px 8px;margin-top:16px}
.expiring-band .sec-head{margin:14px 0 6px}
.exp-rail{display:block;overflow:visible;padding:0}
.exp-card{flex:none;background:none;border:none;border-bottom:1px solid var(--line);border-radius:0;padding:11px 0}
.exp-card:last-child{border-bottom:none}
.exp-remain{font-family:inherit;color:var(--red);font-size:20px;font-weight:800}
.exp-card h3{font-size:14.5px}
.exp-value{color:var(--brand);font-weight:700}
.exp-foot .go{background:var(--red);color:#fff;border-radius:var(--radius-s);min-height:34px;padding:0 14px;text-decoration:none;font-weight:700}
.exp-foot .go:hover{background:#8F1D13;color:#fff}
@media(max-width:1023px){.exp-rail{display:flex;gap:10px;overflow-x:auto;padding:2px 2px 10px}.exp-card{flex:0 0 240px;border:1px solid var(--line);border-top:3px solid var(--red);border-radius:var(--radius);padding:12px 14px;background:var(--card)}.expiring-band{background:none;border:none;padding:0}.expiring-band .sec-head{margin:24px 0 10px}}
/* 今日简报:白面板编辑流,金额左置成扫读轴 */
.briefing .tl{background:var(--card);border:1px solid var(--line);border-radius:var(--radius);padding:2px 16px;display:block}
.tl-row{padding:12px 0;border-bottom:1px solid var(--line)}
.tl-no{display:none}
.tl-main h3{font-size:15.5px}
.tl-value{color:var(--brand);font-size:15px;font-weight:800}
.tl-main summary{color:var(--brand)}
/* 价值榜:深青面板,右栏第二块色面 */
.rank{background:linear-gradient(160deg,#0A4F5C,#06333D);border-radius:var(--radius);color:#EAF4F4;padding:16px 18px 8px;margin-top:22px}
.rank .sec-head{margin:0 0 4px;border-bottom:none}
.rank .sec-head h2{color:#fff}
.rank-list{display:block}
.rank-row{border-bottom:1px solid rgba(255,255,255,.14);padding:10px 0}
.rank-no{font-family:inherit;color:#FFB894;font-size:18px;font-weight:800;width:24px}
.rank-main h3 a{color:#fff}
.rank-bar{background:rgba(255,255,255,.16);height:5px;border-radius:3px}
.rank-bar span{background:var(--signal);border-radius:3px}
.rank-meta{color:#9FC3C3}
.rank-amt{font-family:inherit;color:#FFC9A8;font-size:20px;font-weight:800}
/* 分类精选与更多:全宽,容器按类型区分 */
.grid{gap:12px}
@media(min-width:1024px){.grid{grid-template-columns:repeat(3,1fr)}}
.card{background:var(--card);border:1px solid var(--line);border-radius:var(--radius);padding:13px 14px 12px}
.card:hover{border-color:var(--line-strong)}
.card.rich{border-top:3px solid var(--brand)}
.card.mega{border:1px solid var(--signal);border-top:4px solid var(--signal);background:linear-gradient(180deg,var(--signal-bg),var(--card) 60%)}
.card h3{font-size:16px}
.value{color:var(--brand);font-size:17px;font-weight:800}
.card.mega .value{color:var(--signal);font-size:20px}
.badges{gap:5px}
.badge{border-radius:4px;padding:2px 7px;background:var(--brand-bg);color:var(--brand);font-weight:700}
.badge.new{background:var(--signal);color:#fff}
.badge.free{background:var(--cta-bg);color:var(--cta-dk)}
.badge.card{background:var(--amber-bg);color:var(--amber)}
.badge.soon{background:var(--signal-bg);color:var(--signal)}
.badge.today{background:var(--red-bg);color:var(--red)}
.card summary,.tl-main summary,details.intro-fold summary{color:var(--brand)}
.card .warn,.warn{background:var(--amber-bg);border-left:none;border-radius:var(--radius-s);padding:8px 10px}
.card .go{background:var(--btn);border:none;color:#fff;border-radius:var(--radius-s);min-height:38px;padding:0 18px}
.card .go:hover{background:var(--btn-hover);color:#fff}
.share{border:1px solid var(--line-strong);border-radius:var(--radius-s);color:var(--secondary);padding:0 12px}
.share:hover{color:var(--brand);border-color:var(--brand)}
.mini{background:var(--card);border:1px solid var(--line);border-radius:var(--radius);padding:13px 14px}
.mini-value{color:var(--brand);font-weight:800}
.mini .go{background:var(--btn);border:none;color:#fff;border-radius:var(--radius-s)}
.mini .go:hover{background:var(--btn-hover);color:#fff}
.rail{gap:10px}
.big-rows{gap:10px}
.big-row{background:var(--card);border:1px solid var(--line);border-left:4px solid var(--brand);border-radius:var(--radius);padding:14px 16px}
.big-amt{font-family:inherit;color:var(--brand);font-size:24px;font-weight:800}
.compact-list{background:var(--card);border:1px solid var(--line);border-radius:var(--radius);padding:2px 16px}
.compact-exp{color:var(--signal);font-weight:800}
.duo{gap:12px}
.more{border:1px solid var(--line-strong);border-radius:var(--radius-s);background:var(--card)}
.more:hover{color:var(--brand);border-color:var(--brand)}
.offer-panel{background:var(--card);border:1px solid var(--line);border-top:4px solid var(--signal);border-radius:var(--radius);padding:18px}
.offer-value{color:var(--brand);font-size:24px;font-weight:800}
footer{border-top:1px solid var(--line)}
footer a{color:var(--brand)}
#top{border-radius:50%;box-shadow:0 4px 16px rgba(6,51,61,.25)}
@media(max-width:640px){h1{font-size:18px}.lead{padding:18px 16px 16px}.lead-title{font-size:22px}.lead-value{font-size:20px}.briefing .tl{padding:2px 12px}.rank{padding:14px 14px 6px}}
.exp-more{margin:8px 0 4px;font-size:12.5px;color:var(--meta)}
@media(max-width:1023px){.exp-more{margin-top:2px}}

/* ===== v6 情报柜台:资产/可视化/动效/质感 ===== */
body{background:linear-gradient(180deg,#DFE9E9,#E9EFEF 220px)}
.topbar{background:linear-gradient(180deg,#0A4350,#06333D);box-shadow:0 2px 14px rgba(6,51,61,.35),inset 0 1px 0 rgba(255,255,255,.14)}
.logo svg{filter:drop-shadow(0 1px 3px rgba(0,0,0,.45))}
.search input{box-shadow:inset 0 2px 5px rgba(6,51,61,.28),0 1px 0 rgba(255,255,255,.16)}
.sub-btn{background:linear-gradient(180deg,#F0642F,#D94F1E);box-shadow:0 2px 8px rgba(217,79,30,.45),inset 0 1px 0 rgba(255,255,255,.35);transition:transform .15s,box-shadow .15s}
.sub-btn:hover{transform:translateY(-1px);box-shadow:0 4px 12px rgba(217,79,30,.5),inset 0 1px 0 rgba(255,255,255,.35)}
.signal-bar{background:linear-gradient(180deg,#fff,#F2F7F7);box-shadow:0 3px 12px rgba(10,79,92,.10),inset 0 1px 0 #fff;border-radius:8px}
.signal-bar .num{font-size:24px;font-weight:800;letter-spacing:-.01em}
.chip{display:inline-flex;align-items:center;gap:6px;box-shadow:0 1px 4px rgba(10,79,92,.08),inset 0 1px 0 #fff;transition:transform .15s,box-shadow .15s,border-color .15s}
.chip:hover{transform:translateY(-1px);border-color:var(--brand);box-shadow:0 4px 10px rgba(10,79,92,.14)}
.cat-ic{width:16px;height:16px;flex:0 0 auto;color:var(--brand)}
.chip.on .cat-ic{color:#FFB894}
.sec-head h2 .cat-ic{width:21px;height:21px}
.card-cat{display:inline-flex;align-items:center;gap:4px}
.card-cat .cat-ic{width:14px;height:14px;color:var(--meta)}
/* 头条:主视觉资产 + 遮罩 + 厚度 */
.lead{position:relative;overflow:hidden;border-radius:14px;padding:30px 30px 26px;min-height:238px;display:flex;flex-direction:column;justify-content:flex-end;box-shadow:0 14px 34px rgba(6,51,61,.38),inset 0 1px 0 rgba(255,255,255,.22)}
.lead>img.lead-bg{position:absolute;z-index:0;inset:0;width:100%;height:100%;object-fit:cover;object-position:right center}
.lead>.lead-shade{position:absolute;z-index:0;inset:0;background:linear-gradient(90deg,rgba(4,34,41,.88) 0%,rgba(4,34,41,.62) 46%,rgba(4,34,41,.05) 78%),linear-gradient(0deg,rgba(4,34,41,.55),transparent 55%)}
.lead>*:not(.lead-bg):not(.lead-shade){position:relative;z-index:1}
.lead-kicker{display:inline-flex;align-items:center;gap:7px}
.lead-kicker::before{content:"";width:8px;height:8px;border-radius:50%;background:#F0642F;box-shadow:0 0 0 0 rgba(240,100,47,.6);animation:beacon 2.2s ease-out infinite}
@keyframes beacon{0%{box-shadow:0 0 0 0 rgba(240,100,47,.55)}70%{box-shadow:0 0 0 9px rgba(240,100,47,0)}100%{box-shadow:0 0 0 0 rgba(240,100,47,0)}}
.lead-title{font-size:31px;text-shadow:0 2px 12px rgba(0,0,0,.5);max-width:15em}
.lead-value{font-size:29px;color:#FFB894;text-shadow:0 2px 10px rgba(0,0,0,.45)}
.lead-go{background:linear-gradient(180deg,#F0642F,#D94F1E);box-shadow:0 4px 14px rgba(217,79,30,.5),inset 0 1px 0 rgba(255,255,255,.4);transition:transform .15s,box-shadow .15s}
.lead-go:hover{transform:translateY(-1px);box-shadow:0 7px 18px rgba(217,79,30,.55),inset 0 1px 0 rgba(255,255,255,.4)}
.lead-go:active{transform:translateY(0)}
/* 卡片质感:厚度/高光/hover 抬升 */
.card,.sub-lead,.mini,.big-row{box-shadow:0 2px 8px rgba(10,79,92,.07),inset 0 1px 0 #fff;transition:transform .18s ease,box-shadow .18s ease,border-color .18s}
.card:hover,.sub-lead:hover,.mini:hover,.big-row:hover{transform:translateY(-2px);box-shadow:0 10px 24px rgba(10,79,92,.16),inset 0 1px 0 #fff;border-color:var(--line-strong)}
.card.mega{box-shadow:0 6px 18px rgba(217,79,30,.16),inset 0 1px 0 #fff}
.vbar{height:5px;background:var(--brand-bg);border-radius:3px;margin:5px 0 2px;overflow:hidden}
.vbar span{display:block;height:100%;border-radius:3px;background:linear-gradient(90deg,var(--brand),#128096)}
.card.mega .vbar span{background:linear-gradient(90deg,#D94F1E,#F0642F)}
.card .go,.mini .go{background:linear-gradient(180deg,#0E6376,#0A4F5C);box-shadow:0 2px 7px rgba(10,79,92,.35),inset 0 1px 0 rgba(255,255,255,.3);transition:transform .15s,box-shadow .15s}
.card .go:hover,.mini .go:hover{transform:translateY(-1px);box-shadow:0 5px 12px rgba(10,79,92,.4),inset 0 1px 0 rgba(255,255,255,.3)}
.card .go:active{transform:translateY(0);box-shadow:0 1px 3px rgba(10,79,92,.35)}
.share{transition:border-color .15s,color .15s,background .15s}
details>summary{cursor:pointer}
details[open]>*:not(summary){animation:reveal .28s ease}
@keyframes reveal{from{opacity:0;transform:translateY(-4px)}to{opacity:1;transform:none}}
/* 右栏面板质感 */
.expiring-band{box-shadow:0 6px 20px rgba(180,35,24,.10),inset 0 1px 0 #fff;border-radius:12px}
.exp-bar{height:5px;background:var(--red-bg);border-radius:3px;margin:4px 0 6px;overflow:hidden}
.exp-bar span{display:block;height:100%;border-radius:3px;background:linear-gradient(90deg,#B42318,#E4572E);transition:width 1s linear}
.rank{background:linear-gradient(165deg,#0C5A6B,#06333D 72%);box-shadow:0 12px 28px rgba(6,51,61,.35),inset 0 1px 0 rgba(255,255,255,.2);border-radius:12px}
.rank-bar span{background:linear-gradient(90deg,#D94F1E,#FF8A50);box-shadow:0 0 8px rgba(240,100,47,.55)}
.briefing .tl{box-shadow:0 3px 12px rgba(10,79,92,.08),inset 0 1px 0 #fff;border-radius:12px}
.compact-list{box-shadow:0 3px 12px rgba(10,79,92,.08),inset 0 1px 0 #fff}
.offer-panel{box-shadow:0 8px 24px rgba(10,79,92,.13),inset 0 1px 0 #fff;border-radius:12px}
.offer-value{font-size:30px}
/* 入场编排:只编排首屏四块,其余安静 */
@media(prefers-reduced-motion:no-preference){
.signal-bar{animation:rise .5s ease both}
.headline{animation:rise .55s .08s ease both}
.expiring-band{animation:rise .55s .16s ease both}
.briefing{animation:rise .55s .24s ease both}
@keyframes rise{from{opacity:0;transform:translateY(10px)}to{opacity:1;transform:none}}
}
@media(prefers-reduced-motion:reduce){.lead-kicker::before{animation:none}.card,.sub-lead,.mini,.big-row,.chip,.sub-btn,.lead-go,.card .go{transition:none}}
@media(prefers-color-scheme:dark){
body{background:linear-gradient(180deg,#07161B,#0A1B20 220px)}
.signal-bar{background:linear-gradient(180deg,#16323B,#122A31);box-shadow:0 3px 12px rgba(0,0,0,.35),inset 0 1px 0 rgba(255,255,255,.08)}
.card,.sub-lead,.mini,.big-row,.briefing .tl,.compact-list,.offer-panel{box-shadow:0 3px 12px rgba(0,0,0,.32),inset 0 1px 0 rgba(255,255,255,.07)}
.card:hover,.sub-lead:hover,.mini:hover,.big-row:hover{box-shadow:0 10px 24px rgba(0,0,0,.45),inset 0 1px 0 rgba(255,255,255,.07)}
.chip{box-shadow:0 1px 4px rgba(0,0,0,.3)}
}
@media(max-width:640px){.lead{padding:22px 18px 20px;min-height:210px;border-radius:12px}.lead-title{font-size:24px}.lead-value{font-size:23px}.signal-bar .num{font-size:20px}}

/* ===== v7 颜色收敛(2026-12-27):只剩深青+信号橙+白/冷灰 =====
   红色并入橙色语义(深橙=最急),琥珀并入橙系(描边区分绑卡),
   免绑卡绿并入主色青系;语义靠深浅/字重/位置,不靠新色相。层次质感不动。 */
:root{--cta:#0B6E5D;--cta-dk:#084F43;--cta-bg:#DCEEE8;--amber:#B85C14;--amber-bg:#FBE7DC;--red:#B93F14;--red-bg:#FBE7DC}
@media(prefers-color-scheme:dark){:root{--cta:#35B5A0;--cta-dk:#7FD8C6;--cta-bg:#10332E;--amber:#F0A35E;--amber-bg:#3A2318;--red:#FF9A66;--red-bg:#3A2318}}
/* 今日到期:实心深橙白字,与快到期浅橙底拉开深浅 */
.badge.today{background:var(--red);color:#fff}
.badge.soon{background:var(--signal-bg);color:var(--signal)}
/* 要绑卡:橙系描边,不再琥珀底色 */
.badge.card{background:none;color:var(--amber);border:1px solid var(--amber)}
.lead-badges .badge.free{background:rgba(53,181,160,.28);color:#B9EADF}
.lead-badges .badge.card{background:none;border:1px solid rgba(255,201,168,.65);color:#FFC9A8}
/* 倒计时:深橙顶边/数字/按钮,进度条橙色渐变 */
.expiring-band{box-shadow:0 6px 20px rgba(217,79,30,.12),inset 0 1px 0 #fff}
.exp-bar span{background:linear-gradient(90deg,#B93F14,#F0642F)}
.exp-foot .go:hover{background:#9C3510}
.card .warn,.warn{background:var(--signal-bg);color:var(--amber)}
@media(prefers-color-scheme:dark){.expiring-band{box-shadow:0 6px 20px rgba(0,0,0,.35),inset 0 1px 0 rgba(255,255,255,.07)}.badge.today{background:#B93F14;color:#fff}}

/* ===== v8/v9 修首页左栏大片空白(2026-12-27) =====
   v9 实测真因:.sub-leads 旧竖列规则 grid-template-rows:repeat(3,1fr)
   未被桌面规则重置(只在 max-width:640 清过),改三列后三卡占一行、
   下两行空行撑高约330px。已在次头条规则处加 grid-template-rows:none。
   以下左栏 flex 紧凑衔接+右栏独立滚动保留;去掉首屏入场动画的
   both 填充,避免动画被节流时区块隐身留白。手机单栏顺序不变。 */
.headline,.expiring-band,.briefing{animation:none}
@media(min-width:1024px){
.desk{align-items:start}
.desk-main{display:flex;flex-direction:column;gap:24px;align-self:start;min-width:0}
.desk-main .headline{margin-top:16px}
.desk-main .briefing{margin:0}
.desk-main .briefing .sec-head{margin:0 0 12px}
.sub-leads{align-items:start}
.desk-rail{align-self:start;max-height:calc(100vh - 92px);overflow-y:auto;overscroll-behavior:contain;scrollbar-width:thin;padding-right:2px}
.desk-rail .rank{margin-top:22px}
}
@media(max-width:1023px){
.desk-rail{max-height:none;overflow:visible}
}

/* ===== 小豆互链导流位(2026-12-27):页脚入口太隐蔽,升为头条下方推荐卡 =====
   青橙白守色,质感与站内卡片一致;手机单栏排在头条之后、倒计时之前。 */
.sister{display:flex;align-items:center;gap:22px;background:var(--card);border:1px solid var(--line);border-left:6px solid var(--signal);border-radius:var(--radius);padding:26px 28px;min-height:132px;box-shadow:0 10px 28px rgba(6,51,61,.12),inset 0 1px 0 #fff;text-decoration:none}
.sister:hover{border-color:var(--line-strong)}
.sister-icon{flex:0 0 auto;width:88px;height:88px;border-radius:20px;object-fit:cover;box-shadow:0 6px 16px rgba(6,51,61,.18)}
.sister-main{min-width:0;flex:1}
.sister-title{display:block;color:var(--ink);font-size:23px;font-weight:800;line-height:1.3}
.sister-desc{display:block;color:var(--secondary);font-size:15px;line-height:1.55;margin-top:6px}
.sister-go{flex:0 0 auto;background:var(--signal);color:#fff;font-size:16px;font-weight:800;border-radius:var(--radius-s);padding:14px 26px}
.sister:hover .sister-go{background:#B93F14}
@media(min-width:1024px){
.desk-main .headline{order:1}
.desk-main .sister{order:2}
.desk-main .briefing{order:3}
}
@media(max-width:1023px){
.desk .sister{order:2;margin-top:14px}
.desk .expiring-band{order:3}
.desk .briefing{order:4}
.desk .rank{order:5}
.sister{padding:20px;gap:16px;min-height:112px}
.sister-icon{width:72px;height:72px;border-radius:16px}
.sister-title{font-size:19px}
.sister-desc{font-size:14px}
.sister-go{padding:12px 18px}
}
@media(prefers-color-scheme:dark){.sister{box-shadow:0 4px 14px rgba(0,0,0,.35),inset 0 1px 0 rgba(255,255,255,.07)}}

/* 手机同类推荐卡横向溢出修复:网格列允许收缩到 0,卡片不被长词/长链接撑宽 */
.grid{grid-template-columns:minmax(0,1fr)}
@media(min-width:700px){.grid{grid-template-columns:repeat(2,minmax(0,1fr))}}
@media(min-width:1024px){.grid{grid-template-columns:repeat(3,minmax(0,1fr))}}
.card{min-width:0;max-width:100%;overflow-wrap:anywhere}
.card-top{flex-wrap:wrap}
.offer-actions{display:flex;align-items:center;gap:10px;flex-wrap:wrap}
.offer-actions .share{margin-left:0;min-height:48px;padding:0 18px}

"""

LOGO_SVG = ('<svg width="28" height="28" viewBox="0 0 64 64" aria-hidden="true">'
            '<circle cx="32" cy="32" r="21" fill="none" stroke="currentColor" stroke-opacity=".35" stroke-width="3.5"/>'
            '<circle cx="32" cy="32" r="12" fill="none" stroke="currentColor" stroke-opacity=".6" stroke-width="3.5"/>'
            '<line x1="32" y1="32" x2="51" y2="14" stroke="currentColor" stroke-width="3.5" stroke-linecap="round"/>'
            '<circle cx="51" cy="14" r="5" fill="#E4572E"/>'
            '<circle cx="32" cy="32" r="4.5" fill="currentColor"/></svg>')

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
  var amt=0, m, re=/([$¥])\s?([\d,]+(?:\.\d+)?)\s*(万|k|K|M)?/g;
  while((m=re.exec(it.value||''))!==null){
    var n=parseFloat(m[2].replace(/,/g,''));
    if(m[3]==='万') n*=10000; else if(m[3]==='k'||m[3]==='K') n*=1000; else if(m[3]==='M') n*=1000000;
    if(m[1]==='¥') n/=7.2;
    if(n>amt) amt=n;
  }
  var card=el('article','card'+(amt>=10000?' mega':(amt>=1000||it.stars>=5?' rich':'')));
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
  a.href='/offer/'+encodeURIComponent(it.id||'')+'';
  h3.appendChild(a); card.appendChild(h3);
  if(it.value) card.appendChild(el('p','value',it.value));
  card.appendChild(el('p','meta','来源 '+it.source_domain+' · '+verStatus(it.verified_label)));
  var det=el('details'); det.appendChild(el('summary',null,'展开详情'));
  var hasDet=false;
  [['what','',it.what],['how','req',it.how?'怎么领：'+it.how:''],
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
  share.dataset.shareUrl=location.origin+'/offer/'+encodeURIComponent(it.id||'')+'?utm_source=share&utm_medium=referral';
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
var secCards=Array.prototype.slice.call(document.querySelectorAll('[data-sec] article[data-id]')), secVis=0;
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
  Array.prototype.slice.call(document.querySelectorAll('[data-sec]')).forEach(function(sec){
    var any=false;
    Array.prototype.slice.call(sec.querySelectorAll('article[data-id]')).forEach(function(el){if(el.style.display!=='none') any=true;});
    sec.style.display=any?'':'none';
  });
  // 价值榜/分类精选是编辑精选重复露脸,搜索或筛选时整段让位给结果列表。
  var filtering=!!(q||nc||ex);
  Array.prototype.slice.call(document.querySelectorAll('[data-curated]')).forEach(function(sec){
    sec.style.display=filtering?'none':'';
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
      var shareLabel=share.textContent;
      navigator.clipboard.writeText(shareData.url).then(function(){
        share.textContent='已复制';
        window.setTimeout(function(){share.textContent=shareLabel;},1800);
      }).catch(function(){share.textContent='复制失败';});
    }
    return;
  }
  var subPage=event.target.closest('a[href="/subscribe"]');
  if(subPage&&typeof gtag==='function'){
    gtag('event','subscribe_open',{page_path:location.pathname});
    return;
  }
  var subscribe=event.target.closest('a[href="/feed.xml"]');
  if(subscribe&&typeof gtag==='function'){
    gtag('event','rss_feed_open',{page_path:location.pathname});
    return;
  }
  // 2027-01-02 访客轮:出站只认外链按钮 a.go/a.sub-go。旧选择器只覆盖
  // article.card 内的按钮,首页头条/次头条/今日简报/倒计时带/精选段的
  // 「去领」全漏记(12-30 至 01-01 首页浏览 178、出站仅记 4);同时旧
  // 选择器把卡片标题的站内 /offer/ 点击也记成出站,一并去掉。
  var link=event.target.closest('a.go, a.sub-go');
  if(!link||typeof gtag!=='function') return;
  var card=link.closest('article[data-id]');
  gtag('event','offer_outbound_click',{
    item_id:card?(card.dataset.id||''):'',
    category:card?(card.dataset.cat||''):'',
    page_path:location.pathname,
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

// v6: 信号条数字滚动 + 倒计时实时跳动(克制,尊重减少动态)
(function(){
  var reduced = window.matchMedia && matchMedia('(prefers-reduced-motion: reduce)').matches;
  document.querySelectorAll('.signal-bar .num[data-count]').forEach(function(n){
    var target = parseInt(n.dataset.count, 10) || 0;
    if (reduced || !target) { n.textContent = target; return; }
    var t0 = null;
    function step(t){
      if (!t0) t0 = t;
      var k = Math.min(1, (t - t0) / 900);
      n.textContent = Math.round(target * (1 - Math.pow(1 - k, 3)));
      if (k < 1) requestAnimationFrame(step);
    }
    requestAnimationFrame(step);
  });
  var cards = document.querySelectorAll('.exp-card[data-remain-h]');
  if (!cards.length) return;
  var start = Date.now();
  function fmt(h){
    if (h <= 0) return '已截止';
    if (h < 1) return '剩 ' + Math.max(1, Math.round(h * 60)) + ' 分钟';
    if (h < 24) return '剩 ' + Math.floor(h) + ' 小时 ' + Math.floor((h % 1) * 60) + ' 分';
    return '剩 ' + Math.floor(h / 24) + ' 天 ' + Math.floor(h % 24) + ' 小时';
  }
  function tick(){
    var elapsedH = (Date.now() - start) / 3600000;
    cards.forEach(function(c){
      var remain = c.dataset.deadlineTs
        ? (parseFloat(c.dataset.deadlineTs) - Date.now()) / 3600000
        : parseFloat(c.dataset.remainH) - elapsedH;
      var el = c.querySelector('.exp-remain');
      if (el) el.textContent = fmt(remain);
      var bar = c.querySelector('.exp-bar span');
      if (bar) bar.style.width = Math.max(3, Math.min(100, remain / 48 * 100)) + '%';
    });
  }
  tick();
  setInterval(tick, 30000);
})();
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
<link rel="alternate" type="application/feed+json" title="免费雷达更新 (JSON Feed)" href="__SITE_URL__/feed.json">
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
<div class="search"><input id="q" type="search" placeholder="搜索" aria-label="搜索"></div>
<a class="sub-btn" href="/subscribe">订阅更新</a>
</div></div>
<div class="wrap">
<h1>免费试用、限时免费、免费额度与创业扶持</h1>
<div class="signal-bar">
<span class="stat hot"><span class="num" data-count="__FRESH__">__FRESH__</span>今日新增</span>
<span class="stat hot"><span class="num" data-count="__EXPIRING__">__EXPIRING__</span>48 小时内到期</span>
<span class="stat"><span class="num" data-count="__TOTAL__">__TOTAL__</span>条在架</span>
<span class="upd">__UPDATED__ 更新</span>
<a href="/subscribe">加到主屏幕，明天一键回来看新货 →</a>
</div>
__GUIDE_NAV__
<div class="filterbar"><div class="chips" id="chips">__CHIPS__<span class="chip-sep" aria-hidden="true"></span><button class="chip toggle" id="nocard" type="button" aria-pressed="false">仅看免绑卡</button><button class="chip toggle" id="exp" type="button" aria-pressed="false">仅看 48 小时内到期</button></div></div>
<div class="desk">
<div class="desk-main">
__HEADLINE__
<a class="sister" data-curated href="https://www.xiaodouzhinan.com/?utm_source=mianfeileida&utm_medium=sister_card&utm_campaign=sister_site" target="_blank" rel="noopener" aria-label="小豆指南：邀请码动态与付费群入口">
<img class="sister-icon" src="/assets/xiaodou-icon.jpg" alt="小豆" width="88" height="88" loading="lazy">
<span class="sister-main"><span class="sister-title">小豆指南 · 邀请码动态</span><span class="sister-desc">邀请码放码动态与付费群入口，领取前先看规则</span></span>
<span class="sister-go">去看看</span>
</a>
__TIMELINE__
</div>
<aside class="desk-rail">
__EXPIRINGSEC__
__RANK__
</aside>
</div>
__CATSECTIONS__
<h2>更多机会</h2>
<div class="count" id="count" data-total="__TOTAL__">__COUNT__</div>
<div class="grid" id="list">__LIST__</div>
<p class="empty" id="noresult" style="display:none">没找到，换个词试试。</p>
<button class="more" id="more" type="button">加载更多</button>
<h2>计算器</h2>
<div class="grid">__GUIDES__</div>
<footer>
<p><a href="/feed.xml">RSS</a> · <a href="/standards">收录标准</a> · <a href="mailto:hugo@kaimomedia.com">报错</a> · <a href="https://www.xiaodouzhinan.com/?utm_source=mianfeileida&utm_medium=footer&utm_campaign=sister_site" target="_blank" rel="noopener">小豆指南</a> · <a href="https://getnamecheck.xyz/?utm_source=mianfeileida&utm_medium=footer" target="_blank" rel="noopener">business name checker</a> · <a href="https://auditlab.site/?utm_source=mianfeileida&utm_medium=footer" target="_blank" rel="noopener">AI mention audit</a> · 以官网为准</p>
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
<link rel="canonical" href="__SITE_URL__/__SLUG__">
<link rel="alternate" type="application/rss+xml" title="免费雷达更新" href="__SITE_URL__/feed.xml">
<link rel="alternate" type="application/feed+json" title="免费雷达更新 (JSON Feed)" href="__SITE_URL__/feed.json">
<link rel="icon" type="image/svg+xml" href="/favicon.svg">
<link rel="icon" type="image/png" href="/icon-512.png">
<link rel="apple-touch-icon" href="/icon-512.png">
<link rel="manifest" href="/manifest.webmanifest">
<meta name="theme-color" content="#0A4F5C">
<meta property="og:type" content="website">
<meta property="og:title" content="__SEO_TITLE__">
<meta property="og:description" content="__DESC__">
<meta property="og:url" content="__SITE_URL__/__SLUG__">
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
<div class="search"><input id="q" type="search" placeholder="搜索" aria-label="搜索"></div>
<a class="sub-btn" href="/subscribe">订阅更新</a>
</div></div>
<div class="wrap">
<h1>__SEO_HEADING__</h1>
<p class="sub">__ANSWER__</p>
<p class="return-line">每天早晚更新新货，<a href="/subscribe">加到手机主屏幕，明天一键回来看 →</a></p>
<div class="filterbar"><div class="chips" id="chips">__CHIPS__<span class="chip-sep" aria-hidden="true"></span><button class="chip toggle" id="nocard" type="button" aria-pressed="false">仅看免绑卡</button><button class="chip toggle" id="exp" type="button" aria-pressed="false">仅看 48 小时内到期</button></div></div>
<details class="intro-fold"><summary>这一页怎么挑</summary><p class="cat-intro">__INTRO__</p></details>
<div class="count" id="count" data-total="__TOTAL__">__COUNT__</div>
<div class="grid" id="list">__LIST__</div>
<p class="empty" id="noresult" style="display:none">没找到，换个词试试。</p>
<button class="more" id="more" type="button">加载更多</button>
__GUIDE_NAV__
<h2>计算器</h2>
<div class="grid">__GUIDES__</div>
<div class="faq">
<h2>常见问题</h2>
__FAQ__
</div>
<footer>
<p><a href="/">首页</a> · __OTHERS__ · <a href="/feed.xml">RSS</a> · <a href="/standards">收录标准</a> · <a href="mailto:hugo@kaimomedia.com">报错</a> · <a href="https://www.xiaodouzhinan.com/?utm_source=mianfeileida&utm_medium=footer&utm_campaign=sister_site" target="_blank" rel="noopener">小豆指南</a> · 以官网为准</p>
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
<link rel="canonical" href="__SITE_URL__/standards">
<link rel="alternate" type="application/rss+xml" title="免费雷达更新" href="__SITE_URL__/feed.xml">
<link rel="alternate" type="application/feed+json" title="免费雷达更新 (JSON Feed)" href="__SITE_URL__/feed.json">
<link rel="icon" type="image/svg+xml" href="/favicon.svg">
<link rel="icon" type="image/png" href="/icon-512.png">
<link rel="apple-touch-icon" href="/icon-512.png">
<meta name="theme-color" content="#0A4F5C">
<meta property="og:type" content="website">
<meta property="og:title" content="收录标准 - 免费雷达">
<meta property="og:description" content="免费雷达整理免费试用、免费额度和创业扶持，标注来源与核实口径。">
<meta property="og:url" content="__SITE_URL__/standards">
<meta property="og:image" content="__SITE_URL__/og-image.png">
<meta name="twitter:card" content="summary_large_image">
<meta name="twitter:image" content="__SITE_URL__/og-image.png">
<script type="application/ld+json">{"@context":"https://schema.org","@type":"WebPage","name":"收录标准 - 免费雷达","description":"免费雷达整理免费试用、免费额度和创业扶持，标注来源与核实口径。","url":"__SITE_URL__/standards","inLanguage":"zh-CN","isPartOf":{"@type":"WebSite","name":"免费雷达","url":"__SITE_URL__/"}}</script>
<style>""" + CSS + """</style>
<script async src="https://www.googletagmanager.com/gtag/js?id=G-6QRF6R7Z25"></script><script>window.dataLayer=window.dataLayer||[];function gtag(){dataLayer.push(arguments);}gtag('js',new Date());gtag('config','G-6QRF6R7Z25');</script>
</head>
<body>
<div class="topbar"><div class="topbar-in">
<a class="logo" href="/">""" + LOGO_SVG + """免费雷达</a>
</div></div>
<div class="wrap">
<h1>收录标准</h1>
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
<p><a href="/">← 回免费雷达首页</a> · <a href="/feed.xml">RSS 订阅</a> · <a href="https://www.xiaodouzhinan.com/?utm_source=mianfeileida&utm_medium=footer&utm_campaign=sister_site" target="_blank" rel="noopener">小豆指南</a></p>
<p>以官网为准。</p>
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
<link rel="canonical" href="__SITE_URL__/subscribe">
<link rel="alternate" type="application/rss+xml" title="免费雷达更新" href="__SITE_URL__/feed.xml">
<link rel="alternate" type="application/feed+json" title="免费雷达更新 (JSON Feed)" href="__SITE_URL__/feed.json">
<link rel="icon" type="image/svg+xml" href="/favicon.svg">
<link rel="icon" type="image/png" href="/icon-512.png">
<link rel="apple-touch-icon" href="/icon-512.png">
<link rel="manifest" href="/manifest.webmanifest">
<meta name="theme-color" content="#0A4F5C">
<meta property="og:type" content="website">
<meta property="og:title" content="订阅更新 - 免费雷达">
<meta property="og:description" content="每天早晚更新。加到手机主屏幕或收藏起来，一键回来看今日新增。">
<meta property="og:url" content="__SITE_URL__/subscribe">
<meta property="og:image" content="__SITE_URL__/og-image.png">
<meta name="twitter:card" content="summary_large_image">
<meta name="twitter:image" content="__SITE_URL__/og-image.png">
<script type="application/ld+json">{"@context":"https://schema.org","@type":"WebPage","name":"订阅更新 - 免费雷达","description":"每天早晚更新。加到手机主屏幕或收藏起来，一键回来看今日新增。","url":"__SITE_URL__/subscribe","inLanguage":"zh-CN","isPartOf":{"@type":"WebSite","name":"免费雷达","url":"__SITE_URL__/"}}</script>
<style>""" + CSS + """</style>
<script async src="https://www.googletagmanager.com/gtag/js?id=G-6QRF6R7Z25"></script><script>window.dataLayer=window.dataLayer||[];function gtag(){dataLayer.push(arguments);}gtag('js',new Date());gtag('config','G-6QRF6R7Z25');</script>
</head>
<body>
<div class="topbar"><div class="topbar-in">
<a class="logo" href="/">""" + LOGO_SVG + """免费雷达</a>
</div></div>
<div class="wrap">
<h1>订阅更新</h1>
<p class="sub">每天早晚更新。留个入口，一键回来。</p>
__PROOF__
<h2>手机：加到主屏幕</h2>
<p>iPhone：用 Safari 打开本站，点底部「分享」，选「添加到主屏幕」。</p>
<p>安卓：用 Chrome 打开本站，点右上角菜单，选「添加到主屏幕」或「安装应用」。</p>
<h2>电脑：收藏本站</h2>
<p>首页按 Ctrl+D（Mac：Command+D）收藏。</p>
<h2>用 RSS 阅读器</h2>
<p><a href="/feed.xml">mianfeileida.com/feed.xml</a></p>
<footer>
<p><a href="/">← 回免费雷达首页</a> · <a href="/ai-credits">AI 额度</a> · <a href="/standards">收录标准</a> · <a href="https://www.xiaodouzhinan.com/?utm_source=mianfeileida&utm_medium=footer&utm_campaign=sister_site" target="_blank" rel="noopener">小豆指南</a></p>
<p>以官网为准。</p>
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
<link rel="canonical" href="__SITE_URL__/offer/__ID__">
<link rel="alternate" type="application/rss+xml" title="免费雷达更新" href="__SITE_URL__/feed.xml">
<link rel="alternate" type="application/feed+json" title="免费雷达更新 (JSON Feed)" href="__SITE_URL__/feed.json">
<link rel="icon" type="image/svg+xml" href="/favicon.svg">
<meta name="theme-color" content="#0A4F5C">
<meta property="og:type" content="article">
<meta property="og:title" content="__TITLE__">
<meta property="og:description" content="__DESC__">
<meta property="og:url" content="__SITE_URL__/offer/__ID__">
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
<p class="crumb"><a href="/">首页</a> / <a href="/__CAT_SLUG__">__CAT__</a></p>
<h1>__NAME__</h1>
<p class="fresh">__UPDATED__ 更新 · <a href="/subscribe">订阅</a></p>
__BODY__
<footer>
<p><a href="/__CAT_SLUG__">更多__CAT__</a> · <a href="/">首页</a> · 以官网为准</p>
</footer>
</div>
<script>""" + REQUEST_LOG_JS + """</script>
<script>document.addEventListener('click',function(event){
var share=event.target.closest('.share');
if(share){
  var shareData={title:share.dataset.shareTitle,url:share.dataset.shareUrl};
  var shareCard=share.closest('article.card');
  if(typeof gtag==='function'){
    gtag('event','offer_share_click',{
      item_id:shareCard?shareCard.dataset.id||'':'',
      category:shareCard?shareCard.dataset.cat||'':'',
      page_path:location.pathname
    });
  }
  if(navigator.share){navigator.share(shareData).catch(function(){});}
  else if(navigator.clipboard){
    var shareLabel=share.textContent;
    navigator.clipboard.writeText(shareData.url).then(function(){
      share.textContent='已复制';
      window.setTimeout(function(){share.textContent=shareLabel;},1800);
    }).catch(function(){share.textContent='复制失败';});
  }
  return;
}
if(typeof gtag!=='function')return;
var sub=event.target.closest('a[href="/subscribe"]');
if(sub){gtag('event','subscribe_open',{page_path:location.pathname});return;}
var go=event.target.closest('a.go');
if(go){gtag('event','offer_outbound_click',{page_path:location.pathname,destination_domain:new URL(go.href).hostname});}
});</script>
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
<link rel="canonical" href="__SITE_URL__/__GUIDE_SLUG__">
<link rel="icon" type="image/svg+xml" href="/favicon.svg">
<meta property="og:type" content="article">
<meta property="og:title" content="__GUIDE_TITLE__">
<meta property="og:description" content="__GUIDE_DESCRIPTION__">
<meta property="og:url" content="__SITE_URL__/__GUIDE_SLUG__">
<meta property="og:image" content="__SITE_URL__/og-image.png">
<meta name="twitter:card" content="summary_large_image">
<meta name="twitter:image" content="__SITE_URL__/og-image.png">
<link rel="alternate" type="application/rss+xml" title="免费雷达更新" href="__SITE_URL__/feed.xml">
<link rel="alternate" type="application/feed+json" title="免费雷达更新 (JSON Feed)" href="__SITE_URL__/feed.json">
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
<p class="fresh"><a href="/">← 免费雷达首页</a> · <a href="/__GUIDE_SLUG__">实用指南</a> · 数据复核于 __GUIDE_REVIEWED__</p>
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
<footer><p><a href="/">← 回免费雷达首页</a> · <a href="/standards">收录标准</a> · <a href="/feed.xml">RSS 订阅</a> · <a href="https://www.xiaodouzhinan.com/?utm_source=mianfeileida&utm_medium=footer&utm_campaign=sister_site" target="_blank" rel="noopener">小豆指南</a></p><p>额度与规则可能变化；申领前请核对来源页面。页面计算仅供估算。</p></footer>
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
