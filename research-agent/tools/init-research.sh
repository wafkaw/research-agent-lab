#!/bin/bash
# init-research.sh - 初始化一个新的研究项目
# Usage: bash init-research.sh "研究题目" "topic-slug"
# Delegates state.json creation to manage-state.py for consistency.
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "$0")" && pwd)"
PROJECT_DIR="$(dirname "$SCRIPT_DIR")"
TOPIC="$1"
SLUG="$2"
FORCE="${3:-}"

if [ -z "$TOPIC" ] || [ -z "$SLUG" ]; then
    echo "Usage: bash init-research.sh \"研究题目\" \"topic-slug\""
    exit 1
fi

RESEARCH_DIR="$PROJECT_DIR/research/$SLUG"
PLAN_PATH="$RESEARCH_DIR/plan.md"

if [ -e "$PLAN_PATH" ] && [ "$FORCE" != "--force" ]; then
    echo "Research project '$SLUG' already has plan.md. Use --force to overwrite."
    exit 1
fi

# Delegate directory creation and state.json to manage-state.py
# Resolve python command (Windows compatibility: try python3, py, python)
PYTHON=""
for cmd in python3 py python; do
    if command -v "$cmd" >/dev/null 2>&1; then
        PYTHON="$cmd"
        break
    fi
done
if [ -z "$PYTHON" ]; then
    echo "Python not found. Please install Python and add it to PATH."
    exit 1
fi
if [ "$FORCE" = "--force" ]; then
    (cd "$PROJECT_DIR" && "$PYTHON" tools/manage-state.py init "$SLUG" "$TOPIC" --force)
else
    (cd "$PROJECT_DIR" && "$PYTHON" tools/manage-state.py init "$SLUG" "$TOPIC")
fi
(cd "$PROJECT_DIR" && "$PYTHON" tools/quality-gate.py init "$SLUG")

# Create plan.md template
cat > "$PLAN_PATH" << PLAN
# 研究计划书

## 研究题目
$TOPIC

## 研究问题
### 主问题
[待定义]

### 子问题
1. [待定义]
2. [待定义]
3. [待定义]

## 研究范围
- **时间范围**: 
- **地域范围**: 
- **学科视角**: 
- **概念界定**: 

## 研究意义
[待填写]

## 初步假设
[待填写]

## 方法论
[待填写]
PLAN

echo "✅ 研究项目已初始化: $RESEARCH_DIR"
echo ""
echo "📋 目录结构:"
find "$RESEARCH_DIR" -type f -o -type d | sort
echo ""
echo "🚀 下一步: 从 Phase 1 开始研究"
echo "   查看 phases/01-topic-definition.md"
