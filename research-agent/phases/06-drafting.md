# Phase 6: 逐章撰写 (Chapter-by-Chapter Writing)

**目标**：按照大纲逐章撰写论文初稿。

**执行模式**：并行子代理调度 — 每章派发一个独立的 write-agent，最多 5 个并发。编排器负责提取章节规格、派发代理、跨章一致性检查。

## 步骤

### 6.1 撰写顺序
推荐的写作顺序（可根据习惯调整）：
1. **文献综述**（第2章）→ 建立学术基础，熟悉文献
2. **方法论**（如有）→ 确定研究框架
3. **主体论证**（第3-4章）→ 核心贡献
4. **引言**（第1章）→ 在写完主体后，才能更好介绍全文
5. **讨论与结论**（第5-6章）→ 最后总结提炼
6. **摘要** → 全文写完后提炼

先写主体章节再写引言——写完主体才知道引言该承诺什么。先写文献综述再写论证章节——先熟悉文献再展开自己的论点。

### 6.2 提取章节规格
读取 `research/<slug>/outline.md`，提取每章规格：
- 章节编号和标题
- 章节目的（在整体论证中的作用）
- 子章节列表
- 分配的主要来源 ID

将章节规格写入 `research/<slug>/chapter-specs.json`。

### 6.3 派发并行写作代理
为每章派发一个 write-agent（后台并行，最多 5 个并发）：

```
Agent(agents/write-agent.md, run_in_background=true):
  加载 agents/write-agent.md 获取完整指令。
  
  任务参数：
  - chapter_number: <N>
  - chapter_title: "<标题>"
  - chapter_purpose: "<本章要论证什么，在全文中的位置>"
  - subsections: ["<子节1>", "<子节2>"]
  - assigned_source_ids: ["<id1>", "<id2>"]
  - slug: "<slug>"
  - outline_path: "research/<slug>/outline.md"
  - synthesis_path: "research/<slug>/synthesis.md"
  - notes_dir: "research/<slug>/notes/"
  - prev_chapter_path: "research/<slug>/drafts/<prev-chapter>.md" (或 null)
  - next_chapter_spec: "<下一章目的>" (或 null)
  
  输入文件：prompts/academic-writer.md, outline.md, synthesis.md, notes/*.md
  输出文件：research/<slug>/drafts/_inbox/<chapter>.md
```

如果章节超过 5 章，分批处理。

### 6.4 写作标准（每章，代理内部执行）

**深度标准：**
- 开篇有目的声明（本章要论证什么）
- 每段有主题句
- 每个主张有来源支撑（Author, Year）
- 段落间有过渡
- 结尾有小结和下章预告

**可读性标准（同等重要）：**
- **"聪明朋友测试"**：一个非专业读者看完这章能复述大意吗？
- 术语出现时当场用大白话解释——术语是工具，不是装饰
- 每小节按节奏写：Hook → Claim → Explain → Evidence → But... → So what
- 抽象概念后面跟具体例子或类比
- 删掉所有可有可无的句子和修饰词
- 有观点有态度——读者应该能感觉到"这是一个真人在表达他相信的东西"

**语言标准：**
- 学术语言：精确但不晦涩
- 长句短句有节奏感——复杂段落后跟一个简单总结
- 把"it should be noted that"类废话全删掉
- 一句话超过3行就拆分

### 6.5 引用规范
使用一致的引用格式：
- 文中引用: (Author, Year) 或 Author (Year)
- 直接引用加页码: (Author, Year, p.X)
- 同一个观点的多个来源: (Author1, Year; Author2, Year)
- 区分自己的观点和他人的观点
- 不伪造来源——每条引用都必须来自实际读过的文献

### 6.6 等待完成
等待所有 write-agent 完成后，将草稿从 `drafts/_inbox/` 提升到 `drafts/`。

### 6.7 章节间一致性检查
编排器检查跨章连贯性（只读每章首段和末段，不入完整内容）：
- [ ] 每章的末段是否为下一章做了铺垫
- [ ] 各章论证是否合起来支撑核心论点
- [ ] 引言的路线图是否与实际章节结构一致
- [ ] 结论是否充分回应了引言中的研究问题
- [ ] 有没有章节间的矛盾或重复

### 6.8 分章保存
每章为独立文件，便于后续修订：

```
drafts/
├── 01-introduction.md
├── 02-literature-review.md
├── 03-methodology.md (如适用)
├── 04-argument-chapter-1.md
├── 05-argument-chapter-2.md
├── 06-discussion.md
├── 07-conclusion.md
└── references.bib
```

每章格式：
```markdown
# [章节编号]. [章节标题]

## 本章目的
[本章要论证的核心内容，以及它在全文论证中的位置]

---

[正文内容，按照大纲中的小节展开]

---

## 本章小结
[回顾本章论证要点]
[预告：下一章将讨论...]
```

### 6.9 向用户汇报
展示各章完成状态表（章标题、字数、引用来源数）。

### 6.10 更新状态
```bash
python tools/manage-state.py stats <slug> total_words=<N>
python tools/manage-state.py log <slug> "Phase 6: 逐章撰写完成，共 N 章"
```

## 质量标准（每章）
- [ ] 有明确的目的声明
- [ ] 每个主张有来源支撑
- [ ] 段落有主题句，论证逻辑完整
- [ ] 直接引用和转述标注清晰
- [ ] 引用格式一致
- [ ] 与前后章节有衔接
- [ ] 通过"聪明朋友测试"（非专业读者能看懂大意）
- [ ] 草稿中可追溯到所有结构化 claim id

## 进入下一阶段的条件
所有章节初稿完成后，先运行：
```bash
python tools/quality-gate.py check <slug> 6
```
通过且用户确认后，推进到 Phase 7。
