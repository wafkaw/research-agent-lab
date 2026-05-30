#!/usr/bin/env python3
"""
manage-state.py - 研究状态管理工具
Usage: python manage-state.py <command> [args]

Commands:
  status <slug>              查看研究状态
  advance <slug> [phase]     推进到下一阶段（或指定阶段）
  stats <slug>               更新/查看统计数据
  log <slug> <message>       添加研究日志
  init <slug> <topic>        初始化新研究
"""

import json
import sys
import os
from datetime import datetime, timezone

RESEARCH_DIR = "research"

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
if hasattr(sys.stderr, "reconfigure"):
    sys.stderr.reconfigure(encoding="utf-8", errors="replace")


def get_state_path(slug):
    return os.path.join(RESEARCH_DIR, slug, "state.json")


def load_state(slug):
    path = get_state_path(slug)
    if not os.path.exists(path):
        print(f"❌ 研究项目 '{slug}' 不存在")
        sys.exit(1)
    with open(path, "r", encoding="utf-8") as f:
        return json.load(f)


def save_state(slug, state):
    path = get_state_path(slug)
    with open(path, "w", encoding="utf-8") as f:
        json.dump(state, f, ensure_ascii=False, indent=2)


def cmd_status(slug):
    state = load_state(slug)
    phases = state["phases"]
    current = state["current_phase"]

    print(f"\n📚 研究项目: {state['topic']}")
    print(f"📅 创建时间: {state['created_at']}")
    print(f"📍 当前阶段: Phase {current}")
    print(f"\n📊 统计数据:")
    stats = state["stats"]
    print(f"  搜索次数: {stats['search_count']}")
    print(f"  收集来源: {stats['sources_collected']}")
    print(f"  精读文献: {stats['sources_read']}")
    print(f"  总字数: {stats['total_words']}")
    print(f"  引用条数: {stats['citations_count']}")
    print(f"\n🔄 阶段进度:")
    for i in range(1, 9):
        p = phases[str(i)]
        status_icon = {"pending": "⏳", "in_progress": "🔄", "completed": "✅"}.get(p["status"], "❓")
        phase_names = {
            1: "选题定义", 2: "文献检索", 3: "深度阅读",
            4: "综合归纳", 5: "大纲构建", 6: "逐章撰写",
            7: "修订润色", 8: "最终输出"
        }
        print(f"  {status_icon} Phase {i}: {phase_names[i]} - {p['status']}")


def cmd_advance(slug, target_phase=None):
    state = load_state(slug)
    current = state["current_phase"]

    if target_phase is not None:
        next_phase = int(target_phase)
    else:
        next_phase = current + 1

    if next_phase < 1 or next_phase > 8:
        print(f"❌ 无效阶段: {next_phase}")
        sys.exit(1)

    now = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")

    # 完成当前阶段
    if str(current) in state["phases"]:
        state["phases"][str(current)]["status"] = "completed"
        state["phases"][str(current)]["completed_at"] = now

    # 检查是否可以跳到目标阶段（所有前置阶段标记完成）
    for i in range(1, next_phase):
        if state["phases"][str(i)]["status"] != "completed":
            print(f"⚠️ 警告: Phase {i} 尚未完成，强制推进")

    # 设置目标阶段
    state["phases"][str(next_phase)]["status"] = "in_progress"
    state["phases"][str(next_phase)]["started_at"] = now
    state["current_phase"] = next_phase

    save_state(slug, state)

    phase_names = {
        1: "选题定义", 2: "文献检索", 3: "深度阅读",
        4: "综合归纳", 5: "大纲构建", 6: "逐章撰写",
        7: "修订润色", 8: "最终输出"
    }
    print(f"✅ 已推进到 Phase {next_phase}: {phase_names[next_phase]}")
    print(f"📖 查看指令: phases/{next_phase:02d}-{phase_names[next_phase].lower().replace(' ', '-')}.md")


def cmd_stats(slug, **kwargs):
    state = load_state(slug)
    for key, value in kwargs.items():
        if key in state["stats"]:
            try:
                state["stats"][key] = int(value)
            except ValueError:
                try:
                    state["stats"][key] = float(value)
                except ValueError:
                    state["stats"][key] = value
    save_state(slug, state)
    print(f"📊 统计已更新: {state['stats']}")


def cmd_log(slug, message):
    state = load_state(slug)
    log_path = os.path.join(RESEARCH_DIR, slug, "research-log.md")

    timestamp = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC")
    entry = f"\n## [{timestamp}] Phase {state['current_phase']}\n{message}\n"

    with open(log_path, "a", encoding="utf-8") as f:
        f.write(entry)

    print(f"📝 日志已添加")


def cmd_init(slug, topic, force=False):
    state_path = get_state_path(slug)
    if os.path.exists(state_path) and not force:
        print(f"❌ 研究项目 '{slug}' 已存在。使用 --force 才能覆盖 state.json")
        sys.exit(1)

    os.makedirs(os.path.join(RESEARCH_DIR, slug, "sources"), exist_ok=True)
    os.makedirs(os.path.join(RESEARCH_DIR, slug, "notes"), exist_ok=True)
    os.makedirs(os.path.join(RESEARCH_DIR, slug, "drafts"), exist_ok=True)
    os.makedirs(os.path.join(RESEARCH_DIR, slug, "output"), exist_ok=True)

    now = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    state = {
        "topic": topic,
        "slug": slug,
        "created_at": now,
        "current_phase": 1,
        "phases": {},
        "stats": {
            "search_count": 0,
            "sources_collected": 0,
            "sources_read": 0,
            "total_words": 0,
            "citations_count": 0,
        },
    }
    for i in range(1, 9):
        state["phases"][str(i)] = {
            "status": "in_progress" if i == 1 else "pending",
            "started_at": now if i == 1 else None,
            "completed_at": None,
        }

    save_state(slug, state)
    print(f"✅ 研究项目 '{slug}' 已初始化")
    print(f"📁 目录: {RESEARCH_DIR}/{slug}/")


if __name__ == "__main__":
    if len(sys.argv) < 2:
        print(__doc__)
        sys.exit(1)

    command = sys.argv[1]

    if command == "status":
        if len(sys.argv) < 3:
            print("Usage: python manage-state.py status <slug>")
            sys.exit(1)
        cmd_status(sys.argv[2])

    elif command == "advance":
        if len(sys.argv) < 3:
            print("Usage: python manage-state.py advance <slug> [phase]")
            sys.exit(1)
        slug = sys.argv[2]
        target = sys.argv[3] if len(sys.argv) > 3 else None
        cmd_advance(slug, target)

    elif command == "stats":
        if len(sys.argv) < 3:
            print("Usage: python manage-state.py stats <slug> [key=value ...]")
            sys.exit(1)
        kwargs = {}
        for arg in sys.argv[3:]:
            if "=" in arg:
                k, v = arg.split("=", 1)
                kwargs[k] = v
        cmd_stats(sys.argv[2], **kwargs)

    elif command == "log":
        if len(sys.argv) < 4:
            print("Usage: python manage-state.py log <slug> <message>")
            sys.exit(1)
        cmd_log(sys.argv[2], sys.argv[3])

    elif command == "init":
        if len(sys.argv) < 4:
            print("Usage: python manage-state.py init <slug> <topic> [--force]")
            sys.exit(1)
        cmd_init(sys.argv[2], sys.argv[3], force="--force" in sys.argv[4:])

    else:
        print(f"❌ 未知命令: {command}")
        print(__doc__)
        sys.exit(1)
