# Phase 7: 修订润色 (Revision and Polish)

**目标**：从整体到细节，多轮修订，将初稿打磨为高质量学术论文。

**执行模式**：顺序代理调度 — 每轮派发一个 revise-agent。各轮必须顺序执行（每轮依赖前一轮的输出）。编排器负责逐轮派发和每轮后质量验证。

## 修订轮次

### Round 1: 结构修订 (宏观)
检查全文结构：
- [ ] 论点流是否连贯？每章是否推进论证？
- [ ] 是否有逻辑跳跃或断链？
- [ ] 各章篇幅是否均衡？
- [ ] 引言的路线图是否与实际结构一致？
- [ ] 结论是否充分回应了引言中的研究问题？

修订方法：
- 重读全文，不修改字句，只标注结构问题
- 可能需要重新排列章节、合并或拆分小节
- 确保"引言提出的问题 → 结论给出了回答"形成闭环

派发代理：
```
Agent(agents/revise-agent.md, run_in_background=true):
  round: 1
  focus: "structure"
  slug: "<slug>"
  drafts_dir: "research/<slug>/drafts/"
  outline_path: "research/<slug>/outline.md"
  synthesis_path: "research/<slug>/synthesis.md"
```

### Round 2: 论证修订 (中观)
检查每章内部的论证：
- [ ] 每章有清晰的中心论点吗？
- [ ] 每段的主题句是否准确？
- [ ] 每个主张是否有证据支撑？
- [ ] 引述是否有效支撑论证（不是堆砌）？
- [ ] 是否考虑了反方观点？
- [ ] 有没有逻辑跳跃或 weak inference？

修订方法：
- 逐章检查论证链条
- 增强弱论证，删除冗余论证
- 确保引述被充分解释（不"裸引"——每条引述后必须跟解释）

派发代理：
```
Agent(agents/revise-agent.md, run_in_background=true):
  round: 2
  focus: "argument"
  ...
```

### Round 3: 语言 & 可读性修订（微观）★ 最关键的一轮

**可读性检查（先做这个）：**
- [ ] **"我妈能看懂"测试**：挑一段最复杂的，找个非专业视角读一遍——能懂吗？
- [ ] 术语是不是太多了？每个术语出现时都解释了吗？
- [ ] 有抽象概念没跟例子的吗？→ 补上
- [ ] 有那种"学术八股"句式吗？（"在...的视域下""基于...的框架"）→ 改写成人话
- [ ] 每段第一句话连起来读，能构成一个逻辑链吗？

**语言精炼：**
- [ ] 学术术语使用是否准确、一致？
- [ ] 句子是否简洁有力？一句话能说清的不说两句
- [ ] 段落间的过渡是否自然？
- [ ] 是否有重复表述？
- [ ] 长句短句节奏好吗？复杂段落后有一个简单总结吗？

修订方法：
- 大声朗读（或默读），听到生硬的地方就改
- 把"it should be noted that"类废话全删掉
- 一句话超过3行就拆分
- 每个章节最后加一句"一句话总结"

派发代理：
```
Agent(agents/revise-agent.md, run_in_background=true):
  round: 3
  focus: "language"
  ...
```

### Round 4: 格式修订
检查格式细节：
- [ ] 引用格式是否一致？所有引用使用 (Author, Year) 格式
- [ ] 参考文献列表是否完整、格式统一？
- [ ] 标题层级是否正确？
- [ ] 图表编号是否连续？（如有）
- [ ] 页眉页脚等格式（如需要）

派发代理：
```
Agent(agents/revise-agent.md, run_in_background=true):
  round: 4
  focus: "format"
  ...
```

### Round 5: 完整性检查
- [ ] 参考文献中每条都有文内引用吗？
- [ ] 文内引用的每条都在参考文献中吗？
- [ ] 所有数据/事实都有来源吗？
- [ ] 有没有未完成的句子或段落？
- [ ] 摘要是否准确反映全文内容？
- [ ] 论文是否达到了最初设定的研究目标？
- [ ] 有没有任何事实错误？有没有来源被曲解？
- [ ] 有没有遗漏的重要文献？

派发代理：
```
Agent(agents/revise-agent.md, run_in_background=true):
  round: 5
  focus: "completeness"
  ...
```

### Round 6: 证据链审计（Audit）
派发 `agents/audit-agent.md`，目标为 `drafts`：
- 找 unsupported claims
- 找 citation mismatch
- 找 missing canonical sources
- 找 overreach / 过度推断
- 找反方观点是否被弱化

输出 `research/<slug>/audit-drafts.md`。若 verdict 为 `fail`，回到 Round 2 或 Round 5 修正。

派发代理：
```
Agent(agents/audit-agent.md, run_in_background=true):
  target: "drafts"
  slug: "<slug>"
  claims_path: "research/<slug>/claims.json"
  evidence_path: "research/<slug>/evidence.json"
  drafts_dir: "research/<slug>/drafts/"
  ...
```

### 每轮后检查
编排器确认 `research/<slug>/revision-round-<N>.md` 存在，包含：
- 该轮发现的问题
- 实际做出的修改
- 需要用户决策的遗留问题（如有）

## 输出格式

生成修订报告和最终草稿：

```markdown
# 修订报告

## Round 1: 结构修订
- 发现的问题: ...
- 做出的修改: ...

## Round 2: 论证修订
...

## Round 3: 语言修订
...

## Round 4: 格式修订
...

## Round 5: 完整性检查
...
```

修订后的每章更新到 `drafts/` 中。

### 更新状态
```bash
python tools/manage-state.py log <slug> "Phase 7: 5轮修订完成"
```

## 质量标准
- [ ] 完成全部5轮修订
- [ ] 所有结构和论证问题已解决
- [ ] 语言达到学术发表水准
- [ ] 引用格式一致、完整
- [ ] 全文逻辑自洽，形成闭环

## 进入下一阶段的条件
所有修订完成后，先运行：
```bash
python tools/quality-gate.py check <slug> 7
```
通过且用户确认后，推进到 Phase 8。
