#!/usr/bin/env python3
"""
obsidian.py — 将搜索结果写入 Obsidian vault，建立双向链接

Usage:
  python tools/obsidian.py save [vault] <slug>             # stdin JSON → vault (默认 ~/Desktop/ob_local)
  python tools/obsidian.py link [vault] <slug> <from> <to> # 创建双向链接

Vault 结构:
  vault/slug/
  ├── sources/       # 文献笔记
  ├── authors/       # 作者索引（自动聚合）
  ├── venues/        # 期刊/会议索引
  └── topics/        # 主题标签索引

双向链接:
  - [[作者名]]      — Source ↔ Author
  - [[期刊名]]      — Source ↔ Venue
  - [[source-id]]   — Source ↔ Source (引用关系)
  - #tag            — 主题标签
"""

import json
import os
import sys
import re
import argparse
from datetime import datetime, timezone

DEFAULT_VAULT = os.path.expanduser("~/Desktop/ob_local")

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
if hasattr(sys.stderr, "reconfigure"):
    sys.stderr.reconfigure(encoding="utf-8", errors="replace")


def slugify(text):
    """文件名安全化"""
    text = re.sub(r'[\\/*?:"<>|]', '', text)
    text = re.sub(r'\s+', ' ', text).strip()
    return text[:120]


def frontmatter(data):
    """生成 YAML frontmatter"""
    lines = ["---"]
    for k, v in data.items():
        if v is None:
            continue
        if isinstance(v, list):
            lines.append(f"{k}:")
            for item in v:
                lines.append(f'  - "{item}"')
        elif isinstance(v, str) and ('"' in v or ':' in v or '\n' in v):
            escaped = v.replace('"', '\\"')
            lines.append(f'{k}: "{escaped}"')
        else:
            lines.append(f'{k}: {v}')
    lines.append("---\n")
    return "\n".join(lines)


def ensure_dir(path):
    os.makedirs(path, exist_ok=True)


def write_note(path, content):
    """写入笔记，不覆盖已有内容"""
    ensure_dir(os.path.dirname(path))
    if os.path.exists(path):
        return False  # 已存在，不覆盖
    with open(path, "w", encoding="utf-8") as f:
        f.write(content)
    return True


def append_to_note(path, content):
    """追加内容到已有笔记"""
    ensure_dir(os.path.dirname(path))
    with open(path, "a", encoding="utf-8") as f:
        f.write(content)


def source_to_frontmatter(entry):
    """SourceEntry → Obsidian frontmatter"""
    return {
        "id": entry.get("id", ""),
        "title": entry.get("title", ""),
        "authors": [a["name"] for a in entry.get("authors", []) if a.get("name")],
        "year": entry.get("year"),
        "citation_count": entry.get("citation_count"),
        "source_type": entry.get("source_type", ""),
        "venue": entry.get("venue", ""),
        "doi": entry.get("external_ids", {}).get("doi", ""),
        "arxiv": entry.get("external_ids", {}).get("arxiv", ""),
        "source_api": entry.get("source", ""),
        "url": entry.get("url", ""),
        "tags": [],
    }


def build_source_body(entry, vault_slug_dir):
    """构建来源笔记正文，含 [[wikilinks]]"""
    title = entry.get("title", "Untitled")
    authors = entry.get("authors", [])
    year = entry.get("year", "")
    venue = entry.get("venue", "")
    abstract = entry.get("abstract", "")
    citation_count = entry.get("citation_count")
    source_type = entry.get("source_type", "")
    url = entry.get("url", "")
    doi = entry.get("external_ids", {}).get("doi", "")
    arxiv_id = entry.get("external_ids", {}).get("arxiv", "")

    lines = [f"# {title}\n"]

    # 作者链接
    author_links = []
    for a in authors:
        name = a.get("name", "")
        if name:
            author_links.append(f"[[authors/{slugify(name)}|{name}]]")
    lines.append(f"**Authors:** {', '.join(author_links)}")
    lines.append(f"**Year:** {year}")
    if venue:
        lines.append(f"**Venue:** [[venues/{slugify(venue)}|{venue}]]")
    if source_type:
        lines.append(f"**Type:** {source_type}")
    if citation_count is not None:
        lines.append(f"**Citations:** {citation_count}")
    lines.append("")

    # 外部链接
    if url:
        lines.append(f"**URL:** [{url}]({url})")
    if doi:
        lines.append(f"**DOI:** [{doi}](https://doi.org/{doi})")
    if arxiv_id:
        lines.append(f"**arXiv:** [{arxiv_id}](https://arxiv.org/abs/{arxiv_id})")
    lines.append("")

    # 摘要
    if abstract:
        lines.append("## Abstract")
        lines.append(abstract)
        lines.append("")

    # 引用关系占位
    lines.append("## Citations")
    lines.append("- **Cites:** (add `[[source-id]]` links)")
    lines.append("- **Cited by:** (auto-populated when citation tracking runs)")
    lines.append("")

    # 笔记区
    lines.append("## Notes")
    lines.append("*Phase 3 reading notes will be added here.*")
    lines.append("")

    return "\n".join(lines)


def update_author_note(vault_slug_dir, author_name, source_title, source_id):
    """更新或创建作者索引笔记"""
    author_slug = slugify(author_name)
    author_path = os.path.join(vault_slug_dir, "authors", f"{author_slug}.md")

    if not os.path.exists(author_path):
        content = f"---\ntype: author\nname: \"{author_name}\"\n---\n\n# {author_name}\n\n## Publications\n\n"
        write_note(author_path, content)

    link_line = f"- [[sources/{slugify(source_title)}|{source_title}]]\n"
    append_to_note(author_path, link_line)


def update_venue_note(vault_slug_dir, venue_name, source_title):
    """更新或创建期刊/会议索引笔记"""
    if not venue_name:
        return
    venue_slug = slugify(venue_name)
    venue_path = os.path.join(vault_slug_dir, "venues", f"{venue_slug}.md")

    if not os.path.exists(venue_path):
        content = f"---\ntype: venue\nname: \"{venue_name}\"\n---\n\n# {venue_name}\n\n## Papers\n\n"
        write_note(venue_path, content)

    link_line = f"- [[sources/{slugify(source_title)}|{source_title}]]\n"
    append_to_note(venue_path, link_line)


def cmd_save(vault, slug):
    """从 stdin 读取 SourceEntry JSON，写入 Obsidian vault"""
    data = json.load(sys.stdin)
    if not isinstance(data, list):
        data = [data]

    vault_slug_dir = os.path.join(vault, slug)
    created = 0
    skipped = 0

    for entry in data:
        title = entry.get("title", "Untitled")
        if not title:
            continue

        source_slug = slugify(title)
        source_path = os.path.join(vault_slug_dir, "sources", f"{source_slug}.md")

        # 写入来源笔记
        fm = source_to_frontmatter(entry)
        body = build_source_body(entry, vault_slug_dir)
        content = frontmatter(fm) + body

        if write_note(source_path, content):
            created += 1
        else:
            skipped += 1

        # 更新作者索引
        for a in entry.get("authors", []):
            name = a.get("name", "")
            if name:
                update_author_note(vault_slug_dir, name, title, entry.get("id", ""))

        # 更新期刊索引
        venue = entry.get("venue", "")
        if venue:
            update_venue_note(vault_slug_dir, venue, title)

    print(json.dumps({
        "ok": True,
        "vault": vault_slug_dir,
        "created": created,
        "skipped": skipped,
        "total": len(data),
    }, ensure_ascii=False))


def cmd_link(vault, slug, from_id, to_id):
    """在两个笔记间创建双向链接"""
    vault_slug_dir = os.path.join(vault, slug)
    sources_dir = os.path.join(vault_slug_dir, "sources")

    if not os.path.exists(sources_dir):
        print(json.dumps({"error": f"Vault 目录不存在: {sources_dir}"}, ensure_ascii=False))
        sys.exit(1)

    # 查找匹配的笔记文件
    from_file = find_source_file(sources_dir, from_id)
    to_file = find_source_file(sources_dir, to_id)

    if not from_file:
        print(json.dumps({"error": f"未找到来源: {from_id}"}, ensure_ascii=False))
        sys.exit(1)
    if not to_file:
        print(json.dumps({"error": f"未找到来源: {to_id}"}, ensure_ascii=False))
        sys.exit(1)

    # 在 from 的 "Cites" 区加链接
    to_title = extract_title(to_file)
    to_name = os.path.basename(to_file).replace(".md", "")
    link_text = f"- [[{to_name}|{to_title}]]\n"

    with open(from_file, "r", encoding="utf-8") as f:
        content = f.read()

    if "## Citations" in content:
        content = content.replace(
            "## Citations\n",
            f"## Citations\n{link_text}",
        )
    else:
        content += f"\n## Citations\n{link_text}"

    with open(from_file, "w", encoding="utf-8") as f:
        f.write(content)

    # 在 to 的 "Cited by" 区加反向链接
    from_title = extract_title(from_file)
    from_name = os.path.basename(from_file).replace(".md", "")
    back_link = f"- [[{from_name}|{from_title}]]\n"

    with open(to_file, "r", encoding="utf-8") as f:
        content = f.read()

    cited_section = "- **Cited by:** (auto-populated when citation tracking runs)"
    if cited_section in content:
        content = content.replace(cited_section, f"- **Cited by:**\n{back_link}")
    else:
        content += f"\n{back_link}"

    with open(to_file, "w", encoding="utf-8") as f:
        f.write(content)

    print(json.dumps({"ok": True, "from": from_id, "to": to_id}, ensure_ascii=False))


def find_source_file(sources_dir, source_id):
    """按 source ID 搜索笔记文件"""
    for fname in os.listdir(sources_dir):
        if not fname.endswith(".md"):
            continue
        fpath = os.path.join(sources_dir, fname)
        with open(fpath, "r", encoding="utf-8") as f:
            for line in f:
                if line.startswith("id:") and source_id in line:
                    return fpath
                if line.startswith("---") and line.strip() == "---":
                    continue
    return None


def extract_title(filepath):
    """从笔记文件提取标题"""
    with open(filepath, "r", encoding="utf-8") as f:
        for line in f:
            if line.startswith("# ") and not line.startswith("## "):
                return line[2:].strip()
    return os.path.basename(filepath).replace(".md", "")


def main():
    parser = argparse.ArgumentParser(description="Obsidian vault 写入工具")
    subparsers = parser.add_subparsers(dest="command", required=True)

    sp = subparsers.add_parser("save", help="从 stdin 读取 JSON 写入 vault")
    sp.add_argument("vault", nargs="?", default=DEFAULT_VAULT, help=f"Obsidian vault 路径 (默认: {DEFAULT_VAULT})")
    sp.add_argument("slug", help="研究项目 slug")

    lp = subparsers.add_parser("link", help="创建两个笔记间的双向链接")
    lp.add_argument("vault", nargs="?", default=DEFAULT_VAULT, help=f"Obsidian vault 路径 (默认: {DEFAULT_VAULT})")
    lp.add_argument("slug", help="研究项目 slug")
    lp.add_argument("from_id", help="来源 ID (格式: source:paper_id)")
    lp.add_argument("to_id", help="目标 ID")

    args = parser.parse_args()

    if args.command == "save":
        cmd_save(args.vault, args.slug)
    elif args.command == "link":
        cmd_link(args.vault, args.slug, args.from_id, args.to_id)


if __name__ == "__main__":
    main()
