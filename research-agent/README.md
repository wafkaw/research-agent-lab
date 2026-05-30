# Research Agent - 研究生级学术研究系统

一个多阶段、有状态、可迭代的 AI 学术研究 Agent。对任意概念或话题进行持续深入研究，最终产出达到研究生论文水准的学术文章。

## 设计理念

- **深度优先**：不满足于表面信息，持续挖掘深层学术内涵
- **轻松好读**：深度 ≠ 晦涩。最好的研究像项飚、Pinker 那样——复杂思想讲得清晰入耳
- **多源交叉验证**：综合学术论文、书籍、报告等多种来源
- **迭代精炼**：每个阶段可回溯、修正、深化
- **结构化输出**：从笔记到综合到大纲到论文，层层递进

## 研究流程（8个阶段）

```
Phase 1: 选题定义   → 明确研究问题、范围、方法
Phase 2: 文献检索   → 系统搜索相关学术来源
Phase 3: 深度阅读   → 精读、批注、提取关键论证
Phase 4: 综合归纳   → 连接观点、识别空白、形成论点
Phase 5: 大纲构建   → 结构化论文框架
Phase 6: 逐章撰写   → 按大纲写作各章节
Phase 7: 修订润色   → 审查逻辑、语言、引用
Phase 8: 最终输出   → 生成完整学术论文
```

## 使用方法

### 启动新研究

```
请用 research-agent 研究以下话题：[你的研究问题]
```

### 从特定阶段继续

```
继续 research-agent 的研究，从 Phase 3 开始
```

### 查看研究状态

```
查看 research-agent 的研究状态
```

## 目录结构

```
research-agent/
├── README.md              # 本文件
├── phases/                # 各阶段指令
│   ├── 01-topic-definition.md
│   ├── 02-literature-search.md
│   ├── 03-deep-reading.md
│   ├── 04-synthesis.md
│   ├── 05-outline.md
│   ├── 06-drafting.md
│   ├── 07-revision.md
│   └── 08-final-output.md
├── prompts/               # 角色提示词
│   ├── researcher-system.md
│   ├── search-strategist.md
│   ├── critical-reader.md
│   ├── synthesizer.md
│   └── academic-writer.md
├── tools/                 # 辅助工具
│   ├── init-research.sh
│   └── manage-state.py
└── research/              # 当前研究会话（运行时生成）
    └── {topic-slug}/
        ├── state.json
        ├── plan.md
        ├── sources/
        ├── notes/
        ├── drafts/
        └── output/
```

## 质量标准

每阶段完成需满足以下质量标准：

| 阶段 | 质量要求 |
|------|---------|
| 选题定义 | 研究问题明确、范围适中、有学术价值 |
| 文献检索 | 覆盖经典+前沿、多学科视角、≥15个高质量来源 |
| 深度阅读 | 每个来源有结构化笔记、关键引用摘录 |
| 综合归纳 | 识别学术脉络、研究空白、形成原创论点 |
| 大纲构建 | 逻辑清晰、层次分明、论点递进 |
| 逐章撰写 | 论证严密、引用充分、语言学术化 |
| 修订润色 | 逻辑一致、格式规范、无冗余 |
| 最终输出 | 达到可投稿水准 |

## 依赖

- **AnySearch**：Tier 3 深度搜索、网页/PDF/报告/GitHub 检索和全文提取（建议配置 `ANYSEARCH_API_KEY`）
- **dokobot**：备用网页读取路径（需要 Chrome 浏览器 + dokobot 扩展）
