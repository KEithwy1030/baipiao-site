#!/usr/bin/env python3
"""生成本站并推送到 GitHub (KEithwy1030/baipiao-site, main).

用法: python3 scripts/publish.py
经保险库 GitHub 直调通道 (gh.py),不走明文 token. 只推本站文件,不碰雷达数据.
2026-12-26: 每条机会独立页 offer/ 共 792 页,逐文件 Contents API 要 800+ 次提交,
改走 Git Trees API:与远端 tree 比对 blob sha,只把变化文件放进一个新 tree,
一次提交上线;远端 offer/ 里本地已没有的页一并删除.
"""
import base64
import hashlib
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
         "subscribe.html", "manifest.webmanifest",
         "agents.html", "skill.md", "feed.json",
         "assets/hero-radar.webp", "assets/hero-radar-sm.webp",
         "assets/xiaodou-icon.jpg",
         "other.html",
         "favicon.svg", "og-image.png", "icon-512.png",
         "dd81e904110b06ad64c3e685e72aa835.txt",
         "scripts/generate.py", "scripts/guides.py", "scripts/publish.py",
         "scripts/agent_api.py"]
FILES.extend(slug + ".html" for slug in GUIDES)


def blob_sha(data):
    return hashlib.sha1(b"blob %d\0" % len(data) + data).hexdigest()


def local_files():
    rels = list(FILES)
    offer_dir = os.path.join(ROOT, "offer")
    if os.path.isdir(offer_dir):
        rels.extend("offer/" + name for name in sorted(os.listdir(offer_dir))
                    if name.endswith(".html"))
    api_dir = os.path.join(ROOT, "api")
    if os.path.isdir(api_dir):
        for dirpath, _dirs, names in os.walk(api_dir):
            for name in sorted(names):
                if name.endswith(".json"):
                    rels.append(os.path.relpath(
                        os.path.join(dirpath, name), ROOT))
    out = {}
    for rel in rels:
        with open(os.path.join(ROOT, rel), "rb") as f:
            out[rel] = f.read()
    return out


def main():
    subprocess.run([sys.executable, os.path.join(ROOT, "scripts", "generate.py")],
                   check=True)
    subprocess.run([sys.executable, os.path.join(ROOT, "scripts", "agent_api.py")],
                   check=True)
    files = local_files()
    ref = call("GET", "/repos/%s/git/ref/heads/main" % REPO)
    head_sha = ref["object"]["sha"]
    commit = call("GET", "/repos/%s/git/commits/%s" % (REPO, head_sha))
    base_tree = commit["tree"]["sha"]
    remote = call("GET", "/repos/%s/git/trees/%s?recursive=1" % (REPO, base_tree))
    remote_sha = {e["path"]: e["sha"] for e in remote.get("tree", [])
                  if e.get("type") == "blob"}

    entries = []
    for rel, data in sorted(files.items()):
        if remote_sha.get(rel) == blob_sha(data):
            continue
        try:
            text = data.decode("utf-8")
            entries.append({"path": rel, "mode": "100644", "type": "blob",
                            "content": text})
        except UnicodeDecodeError:
            blob = call("POST", "/repos/%s/git/blobs" % REPO,
                        {"content": base64.b64encode(data).decode(),
                         "encoding": "base64"})
            entries.append({"path": rel, "mode": "100644", "type": "blob",
                            "sha": blob["sha"]})
    for rel in sorted(remote_sha):
        if rel.startswith("offer/") and rel not in files:
            entries.append({"path": rel, "mode": "100644", "type": "blob",
                            "sha": None})
    if not entries:
        print("no changes, %d files already live" % len(files))
        return
    # tree 条目分批提交,避免单请求过大;每批基于上一批 tree
    tree_sha = base_tree
    for i in range(0, len(entries), 200):
        tree = call("POST", "/repos/%s/git/trees" % REPO,
                    {"base_tree": tree_sha, "tree": entries[i:i + 200]})
        tree_sha = tree["sha"]
    new_commit = call("POST", "/repos/%s/git/commits" % REPO,
                      {"message": "更新免费雷达站: %d 个文件" % len(entries),
                       "tree": tree_sha, "parents": [head_sha]})
    call("PATCH", "/repos/%s/git/refs/heads/main" % REPO,
         {"sha": new_commit["sha"]})
    print("pushed %d changed files (of %d) commit=%s -> https://github.com/%s"
          % (len(entries), len(files), new_commit["sha"][:12], REPO))


if __name__ == "__main__":
    main()
