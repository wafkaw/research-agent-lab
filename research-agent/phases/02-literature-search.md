# Phase 2: 文献检索 (Literature Search)

**目标**：系统性地收集和筛选高质量的学术来源，建立研究文献库。

## 步骤

### 2.1 加载数据源注册表
读取 `sources.json`，了解可用来源及其能力边界。搜索前先确定：每个子问题适合用哪些源？

### 2.2 搜索策略设计
基于研究问题和子问题，设计搜索矩阵：

**对每个子问题，做源路由决策：**
1. 确定需求类型（查论文？查书？查中文？查前沿？）
2. 按 `sources.json` routing_rules 选择对应来源
3. Tier 1 API 优先 → Tier 2 补充 → Tier 3 兜底

**查询准备：**
- 学术术语英文搜索 → Semantic Scholar / OpenAlex
- 学术术语中文搜索 → OpenAlex (language:zh) / CNKI via dokobot
- 学者/机构定向搜索 → Semantic Scholar (author:) / CrossRef
- 引用追踪搜索 → Semantic Scholar (citations/references)
- 前沿预印本 → arXiv
- 生物医学 → PubMed
- 书籍章节 → OpenAlex / Google Books

### 2.3 执行系统搜索

使用 `tools/search.py` 统一搜索，建议每个子问题执行 2-4 次搜索，跨越 ≥2 个数据源。

**Tier 1 — 学术 API（首选）：**
```bash
# Semantic Scholar: 英文论文 + 引用数据，按被引降序
python tools/search.py search semantic-scholar "machine learning interpretability" --limit 10 --year-from 2020

# OpenAlex: 跨学科 + 多语言（含中文）
python tools/search.py search openalex "机器学习 可解释性" --lang zh --limit 10
python tools/search.py search openalex "climate change migration" --limit 10 --year-from 2019

# arXiv: 前沿预印本（CS/AI/物理/数学）
python tools/search.py search arxiv "transformer architecture survey" --limit 5

# PubMed: 生物医学（如适用）
# PubMed 返回 XML，暂用 WebFetch 手动处理，或 Wikipedia (WebSearch) 替代
```

**引用追踪（高影响力文献找到后）：**
```bash
# 前向引用：谁引了这篇
python tools/search.py cite semantic-scholar <paper_id> --direction forward

# 后向引用：这篇引了谁
python tools/search.py cite openalex <paper_id> --direction backward
```

**Tier 2 — 专用源（补充盲区）：**
```bash
# Google Books
WebFetch "https://www.googleapis.com/books/v1/volumes?q=..."
# 中文文献（无 API → dokobot 读取知网/万方）
dokobot search "关键词 site:cnki.net"
```

**Tier 3 — 通用搜索（兜底 + 交叉验证）：**
```bash
WebSearch → 快速补充搜索、灰色文献
dokobot read → 获取全文、验证关键文献
```

**每次搜索后记录：** 来源、查询、结果数量、相关度判断。用 `manage-state.py log` 写入研究日志。

### 2.4 写入 Obsidian Vault

将搜索结果存入 Obsidian，自动建立双向链接：

```bash
# 搜索结果 pipe 到 obsidian.py
python tools/search.py search openalex "machine learning" --limit 10 \
  | python tools/obsidian.py save research/SLUG/vault SLUG

# 手动创建来源间的引用关联
python tools/obsidian.py link research/SLUG/vault SLUG <from_id> <to_id>
```

Vault 内生成的双向链接：
- `sources/*.md` → `[[authors/作者名]]` → 按作者聚合
- `sources/*.md` → `[[venues/期刊名]]` → 按期刊聚合
- `sources/*.md` ↔ `sources/*.md` → 引用关系
- 每篇文献有 YAML frontmatter，Obsidian Properties 可直接读取

### 2.5 来源筛选
对每个搜索结果，判断纳入/排除：
- **纳入标准**：学术期刊/会议论文、学术专著、权威综述、高引用工作
- **排除标准**：非学术博客、未经验证的声称、明显偏倚的来源
- 记录排除原因

### 2.6 来源分类
将来源按以下维度分类：
- 经典奠基文献 vs. 前沿研究
- 理论性 vs. 实证性
- 支持性 vs. 批判性
- 一手文献 vs. 二手综述

### 2.7 创建文献库
为每个纳入的来源创建条目。

## 输出格式

创建 `research/TOPIC_SLUG/sources/` 目录，每个来源一个文件：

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

## 质量标准
- [ ] 至少找到 15+ 个高质量学术来源
- [ ] 覆盖经典文献和前沿研究
- [ ] 包含中英文来源
- [ ] 来源多样性（期刊、书籍、综述等）
- [ ] 每个子问题有足够文献覆盖 (≥3个来源)

## 进入下一阶段的条件
文献库达到质量标准后，更新 `state.json`，进入 Phase 3。
