#!/usr/bin/env python3
"""生成本站并推送到 GitHub (KEithwy1030/baipiao-site, main).

用法: python3 scripts/publish.py
经保险库 GitHub 直调通道 (gh.py),不走明文 token. 只推本站文件,不碰雷达数据.
"""
import base64
import json
import os
import subprocess
import sys

from guides import GUIDES

sys.path.insert(0, "/home/hatch/workspace/custom-connectors/custom.legacy-github-pat/bin")
from gh import call

REPO = "KEithwy1030/baipiao-site"
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
FILES = ["README.md", "index.html", "data.json", "feed.xml",
         "robots.txt", "sitemap.xml", "llms.txt", "CNAME",
         ".nojekyll",
         "BingSiteAuth.xml", "google2ab7b5c1e083b8f5.html",
         "ai-credits.html", "startup.html", "contest.html",
         "cloud-dev.html", "media.html", "standards.html",
         "creator.html", "saas.html", "subsidy.html", "student.html", "cheap-sub.html",
         "other.html",
         "favicon.svg", "og-image.png", "icon-512.png",
         "dd81e904110b06ad64c3e685e72aa835.txt",
         "scripts/generate.py", "scripts/guides.py", "scripts/publish.py"]
FILES.extend(slug + ".html" for slug in GUIDES)


def main():
    subprocess.run([sys.executable, os.path.join(ROOT, "scripts", "generate.py")],
                   check=True)
    for rel in FILES:
        path = os.path.join(ROOT, rel)
        with open(path, "rb") as f:
            content = base64.b64encode(f.read()).decode()
        try:
            cur = call("GET", "/repos/%s/contents/%s" % (REPO, rel))
            sha = cur.get("sha")
        except SystemExit:
            sha = None
        payload = {"message": "更新免费雷达站: %s" % rel, "content": content}
        if sha:
            payload["sha"] = sha
        r = call("PUT", "/repos/%s/contents/%s" % (REPO, rel), payload)
        c = r.get("content") or {}
        print("%s sha=%s size=%s" % (rel, (c.get("sha") or "")[:12], c.get("size")))
    print("pushed to https://github.com/%s" % REPO)


if __name__ == "__main__":
    main()
