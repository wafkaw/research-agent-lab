# Phase 2: 文献检索 (Literature Search)

**目标**：系统性地收集和筛选高质量的学术来源，建立研究文献库。

**执行模式**：并行子代理调度 — 每个子问题派发一个独立的 search-agent。编排器负责设计搜索矩阵、派发代理、全局去重合并、质量验证。

## 步骤

### 2.1 加载数据源注册表
读取 `sources.json`，了解可用来源及其能力边界。搜索前先确定：每个子问题适合用哪些源？

### 2.2 搜索策略设计
基于研究问题和子问题，设计搜索矩阵：

**对每个子问题，做源路由决策：**
1. 确定需求类型（查论文？查书？查中文？查前沿？）
2. 按 `sources.json` routing_rules 选择对应来源
3. Tier 1 API 优先 → Tier 2 补充 → Tier 3 兜底
4. 确保每个子问题跨越 ≥2 个数据源
5. 每个子问题至少执行一次 AnySearch 深度补充搜索；AnySearch 结果必须经过人工/agent 筛选，关键论文尽量回到 Tier 1 校验元数据

**⚠️ 奠基文献搜索（强制 — 2026-05 从遗漏 "Attention Is All You Need" 中吸取的教训）：**

不晚于第一个搜索批次，MUST 执行至少一次**无年份过滤器的专题搜索**以捕获奠基文献：
- 查询术语 = 领域核心概念 + "seminal" / "foundational" / "original"
- **不加 `--year-from` 过滤器**
- 目标: 找到 ≥2 篇被引 >1000 的奠基论文
- 适用于所有搜索源（Semantic Scholar, OpenAlex, arXiv）

**防遗漏检查清单（搜索前执行）：**
- [ ] 至少有一个搜索查询无年份限制？
- [ ] 已确认该领域的 1-2 篇"必引"奠基文献？
- [ ] 如果搜索 Agent 使用 year-from 过滤，是否通知了它这个约束？

**查询准备（编排器设计，告知 search-agent）：**
- 奠基文献搜索（不加年份过滤）→ Semantic Scholar / OpenAlex
- 学术术语英文搜索 → Semantic Scholar / OpenAlex
- 学术术语中文搜索 → OpenAlex (language:zh) / CNKI via AnySearch/dokobot
- 学者/机构定向搜索 → Semantic Scholar (author:) / CrossRef
- 引用追踪搜索 → Semantic Scholar (citations/references)
- 前沿预印本 → arXiv
- 生物医学 → PubMed
- 书籍章节 → OpenAlex / Google Books
- 深度补充搜索 → AnySearch (web/doc/academic/code)

**来源类型多样性目标：**
- 学术论文（期刊、会议）: ~50% → Tier 1 APIs
- 学术书籍/专著: ~15% → OpenAlex + Google Books
- 综述文章: ~15% → Semantic Scholar + PubMed
- 预印本/工作论文: ~10% → arXiv
- 权威报告/白皮书: ~10% → WebSearch + OpenAlex

### 2.3 派发并行搜索代理
为每个子问题派发一个 search-agent（后台并行运行，最多 5 个并发）。

将搜索矩阵写入 `research/<slug>/search-matrix.json`，每个代理读取自己的搜索配置：

```
Agent(agents/search-agent.md, run_in_background=true):
  加载 agents/search-agent.md 获取完整指令。
  
  任务参数：
  - sub_question: "<子问题文本>"
  - sub_question_id: "sq1"
  - slug: "<slug>"
  - sources: [("semantic-scholar", "high"), ("openalex", "medium")]
  - search_params: --limit 10 --year-from 2020
  
  输入文件：sources.json, prompts/search-strategist.md
  输出文件：research/<slug>/sources/_inbox/sq1.json
```

代理执行的具体搜索命令（在代理内部执行）：
```bash
# Tier 1 — 学术 API（首选）
python tools/search.py search semantic-scholar "machine learning interpretability" --limit 10 --year-from 2020
python tools/search.py search openalex "机器学习 可解释性" --lang zh --limit 10
python tools/search.py search openalex "climate change migration" --limit 10 --year-from 2019
python tools/search.py search arxiv "transformer architecture survey" --limit 5

# 引用追踪（高影响力文献找到后）
python tools/search.py cite semantic-scholar <paper_id> --direction forward
python tools/search.py cite openalex <paper_id> --direction backward

# Tier 2 — 专用源（补充盲区）
WebFetch "https://www.googleapis.com/books/v1/volumes?q=..."
python tools/search.py search anysearch "关键词 site:cnki.net" --limit 10 --content-types web,doc,academic

# Tier 3 — 通用搜索（兜底 + 交叉验证）
python tools/search.py search anysearch "specific paper/system/project query" --limit 10 --content-types web,doc,academic,code
python tools/search.py search anysearch "recent topic query" --limit 10 --freshness year
python tools/search.py extract anysearch "https://example.com/paper-or-report"
WebSearch/dokobot → AnySearch 不足时的备用读取路径
```

每个代理独立执行：查询改写、搜索执行、相关性筛选、结果写入。

### 2.4 等待完成并收集结果
等待所有 search-agent 完成。读取 `research/<slug>/sources/_inbox/*.json` 收集各代理结果。

### 2.5 来源筛选
编排器合并后进行全局筛选。对每个搜索结果判断纳入/排除：

**纳入标准**：学术期刊/会议论文、学术专著、权威综述、高引用工作（citation_count > 10 优先）、与子问题明确相关

**排除标准**：非学术博客、未经验证的声称、明显偏倚的来源、与所有子问题无关、已被撤稿

记录排除原因。

### 2.6 全局去重与合并
- DOI 精确匹配（最可靠）
- 标题精确匹配（忽略大小写和标点）
- 作者+年份+标题模糊匹配（>0.9 Jaccard 相似度）
- 合并同一文献的多个来源元数据，优先保留数据更完整的来源
- 关键文献必须在 ≥2 个来源中交叉确认元数据（用 CrossRef 校验 DOI）

### 2.7 来源分类
将来源按以下维度分类：
- 经典奠基文献 vs. 前沿研究（近 3-5 年）
- 理论性 vs. 实证性
- 支持性 vs. 批判性
- 一手文献 vs. 二手综述

### 2.8 写入最终来源文件
为每个纳入的来源创建 `research/<slug>/sources/<source-id>.md`：

```markdown
# [来源标题]

## 元数据
- **作者**: 
- **年份**: 
- **期刊/出版社**: 
- **类型**: [期刊论文/会议/书籍/综述/预印本/报告]
- **DOI/URL**: 
- **被引次数**: (如可获取)

## 摘要
[从搜索结果或页面中提取的摘要]

## 初步评估
- **相关度**: [高/中/低]
- **与子问题的关联**: [子问题1/2/3]
- **阅读优先级**: [高/中/低]
- **初步印象**: [1-2句话]

## 获取状态
- [ ] 已获取全文
- [ ] 待阅读
```

### 2.9 写入 Obsidian Vault
```bash
# 搜索结果 pipe 到 obsidian.py，自动建立双向链接
cat research/<slug>/sources/_inbox/*.json | python tools/obsidian.py save <slug>

# 手动创建来源间的引用关联
python tools/obsidian.py link <slug> <from_id> <to_id>
```

Vault 内生成的双向链接：
- `sources/*.md` → `[[authors/作者名]]` → 按作者聚合
- `sources/*.md` → `[[venues/期刊名]]` → 按期刊聚合
- `sources/*.md` ↔ `sources/*.md` → 引用关系
- 每篇文献有 YAML frontmatter，Obsidian Properties 可直接读取

### 2.10 覆盖度检查
- 总计 ≥15 个高质量学术来源
- 每个子问题 ≥3 个来源
- 包含中英文来源
- 来源类型多样性达标（论文 ~50%、书籍 ~15%、综述 ~15%、预印本 ~10%、报告 ~10%）
- **时间跨度覆盖经典（任意年份）到前沿（近 3 年）—— 至少 1 篇预-2020 奠基文献已入库**
- **⛔ 奠基文献检查（强制）**: 搜索"必引"奠基文献是否已入库（如 Attention Is All You Need, BERT, GPT-3 等）—— 如仅被"synthesis 引用"但无 source 文件，视为遗漏

如果覆盖度不足，派发补充搜索代理（不同查询词、追加 Tier 2/3 来源、调整年份范围）。

### 2.11 更新状态
```bash
python tools/manage-state.py stats <slug> search_count=N sources_collected=N
python tools/manage-state.py log <slug> "Phase 2: 文献检索完成，收集 N 个来源"
```

## 各来源质量信号

| 来源 | 可用质量信号 |
|------|------------|
| Semantic Scholar | 被引次数、影响力引用、发表场所 |
| OpenAlex | 被引次数、开放获取、资助信息 |
| arXiv | 版本历史、领域分类 |
| PubMed | MeSH词条、出版物类型（综述/临床试验） |
| CrossRef | DOI注册、同行评审标识、撤稿状态 |
| Google Books | 出版社、版本 |
| CNKI/万方 | 核心期刊标识、被引/下载量 |
| AnySearch | URL、摘要片段、全文可提取性、代码/网页/报告覆盖 — 需人工判断 |
| dokobot/WebSearch | 无 — 需人工判断 |

## 质量标准
- [ ] 至少找到 15+ 个高质量学术来源
- [ ] 覆盖经典文献和前沿研究
- [ ] 包含中英文来源
- [ ] 来源多样性（期刊、书籍、综述等）
- [ ] 每个子问题有足够文献覆盖 (≥3个来源)
- [ ] 关键文献在 ≥2 个来源中交叉确认
- [ ] `source-scores.json` 已记录纳入来源的相关性和可信度评分

## 进入下一阶段的条件
文献库达到质量标准后，**强制运行**（必须执行，不可跳过）：
```bash
python tools/quality-gate.py check <slug> 2
```
**⛔ 如果 quality-gate 报 FAIL，MUST 修复所有问题后才能推进。禁止手动跳过。** 通过且用户确认后，推进到 Phase 3。
