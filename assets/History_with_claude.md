# 开发过程对话记录 — 客服对话结构化信息提取工具

> 本文件记录本 Session 中开发者与 Claude Code 的主要问答，供 HR 参考 AI 辅助开发过程。

---

## 1. 项目理解阶段

**Q: 项目的当前状态是什么？**

A: 项目已有一个 Python 骨架，包含 `main.py`（空入口）、`schemas.py`（空的 Pydantic 模型）、`config.py`（OpenAI 配置加载）、`pyproject.toml`（依赖声明）。25 条对话数据以 `example.json` 形式存在。`main.py` 当前仅打印 "Hello from xiaoduo-interview!"。

**Q: 任务书的核心要求是什么？**

A: 四个核心交付：（1）设计提取 Schema（面向客服主管周报场景）；（2）实现提取工具（Mock + LLM 双模式）；（3）处理 25 条对话中的复杂边界情况（多诉求、转人工、话题切换、信息缺失等）；（4）人工抽检验证准确率并撰写 README 说明设计思路。

**Q: 为什么选择 Mock + LLM 双层策略？**

A: Mock 模式零依赖、即时可用、结果确定性高，适合快速验证和没有 API 密钥的场景。LLM 模式利用结构化输出保证字段符合 Schema，适合生产环境。两层并行不互斥，通过 `--llm` 命令行标志切换。

---

## 2. Schema 设计阶段

**Q: Schema 设计从什么场景出发？**

A: 从"客服主管做周报"场景出发，逐一回答：本周问题分类分布如何？解决率多少？用户情绪什么样？有哪些投诉和升级？谁拿到了补偿？哪些对话还需要跟进？每个字段都有一个明确的周报统计用途。

**Q: 为什么用两级模型（ConversationExtract + Issue）而不是平铺？**

A: 25 条对话中存在多诉求场景（如 conv_06 同时问退货和快递、conv_09 同时投诉智能客服并咨询退货运费），平铺字段无法表达"一个对话有多个独立问题"。两级模型将对话级属性（情绪、渠道、是否升级）与诉求级属性（问题分类、是否解决）分离，语义清晰且易于扩展。

**Q: 最终 Schema 包含哪些字段？**

A: 17 个顶层字段：
- 基础：`conversation_id`、`channel`、`agent`、`turn_count`
- 诉求：`user_issues`（list[Issue]）、`primary_category`
- 解决：`resolution_summary`、`is_resolved`、`resolution_type`
- 情绪：`user_sentiment`、`sentiment_start`、`sentiment_end`
- 标记：`has_complaint`、`has_escalation`
- 补偿与跟进：`compensation_offered`、`requires_follow_up`、`follow_up_detail`

Issue 子对象包含：`summary`、`category`、`is_resolved`、`resolution`。

---

## 3. Mock 提取器开发与调试

**Q: Mock 提取器的核心逻辑是什么？**

A: 基于关键词正则匹配 + 规则优先级排序。五个核心模块：
1. **分类**：11 个类别的关键词词典，多匹配时按预设优先级排序
2. **情绪**：正向词/负向词 + 标点密度（!!!、！！）→ positive/negative/neutral/mixed
3. **解决判断**：客服文本匹配 RESOLUTION_POSITIVE 关键词（如"帮您发起""已处理""查到了"等）
4. **特殊检测**：投诉词、转人工词、补偿词、跟进词各有关键词列表
5. **边界处理**：放弃信号（"算了""不用了"）→ 未解决；无明确诉求 → no_action_needed

**Q: 开发过程中遇到了什么问题？怎么调试的？**

A: **问题 1：解决率过低（32%）**。原因是 `_detect_resolved` 方法使用硬编码关键词列表而非模块级 `RESOLUTION_POSITIVE` 变量。扩展 `RESOLUTION_POSITIVE` 后未同步到方法内部。修复：将方法内部硬编码替换为引用 `RESOLUTION_POSITIVE`。

**问题 2：分类优先级错误**。`COMPLAINT_SUGGESTION` 的"等.*久"关键词过于宽泛，导致补货查询（conv_17）被误判为主要投诉。修复：（1）将 COMPLAINT_SUGGESTION 优先级从第 2 降至第 5；（2）将"等.*久"收紧为"等了.{0,3}(分钟|半天)"。

**问题 3：信息型对话（商品咨询）被标记为未解决**。如 conv_24「蓝牙耳机有没有黑色的」客服已回复颜色信息，但缺少"已解决"关键词匹配。修复：在 `RESOLUTION_POSITIVE` 中新增"查了一下""主要成分""是的，"等信息型回答模式。

**问题 4：部分退货（conv_07）未被识别**。REFUND_RETURN 关键词中缺少"退"字单独匹配。修复：新增"退.*订单""部分退货""退.*一个"等模式。

**Q: 调试迭代了几轮？每轮改了什么？**

A: 约 5 轮迭代：
- 第 1 轮：初始实现，解决率 32%
- 第 2 轮：扩展 `RESOLUTION_POSITIVE`，解决率升至 84%
- 第 3 轮：修复"建议"误匹配导致「已提供安全建议」出现在物流对话中
- 第 4 轮：调整分类优先级 + 收紧 COMPLAINT_SUGGESTION 关键词
- 第 5 轮：Schema 字段精简（删除 sentiment_trend/has_topic_switched/key_tags/extraction_confidence，新增 sentiment_start/sentiment_end）

---

## 4. LLM 提取器设计

**Q: LLM 提取器怎么实现的？**

A: 使用 `langchain-openai` 的 `ChatOpenAI` + `with_structured_output(ConversationExtract, method="function_calling")`。System prompt 详细描述了每个字段的含义、枚举值和边界处理规则。LLM 直接输出符合 Pydantic Schema 的结构化 JSON，无需后处理解析。

**Q: LLM 模式下有什么额外处理？**

A: （1）关闭 thinking 模式（`extra_body={"thinking": {"type": "disabled"}}`），确保输出格式稳定；（2）提取后强制覆盖 `conversation_id`、`channel`、`agent`、`turn_count` 四个字段，避免 LLM 篡改输入元数据。

---

## 5. Schema 迭代与取舍

**Q: `sentiment_trend` 为什么从字符串拆成两个枚举？**

A: 原格式 "negative→positive" 是自由字符串，无法在周报中按起止情绪分别聚合统计。拆成 `sentiment_start: Sentiment` 和 `sentiment_end: Sentiment` 两个枚举字段后，可以统计"本周有多少用户从负面转为正面"等指标。

**Q: 为什么删除 `has_topic_switched`？**

A: 与多诉求检测（`len(user_issues) > 1`）语义高度重叠——一个对话有多个 Issue 几乎必然涉及话题切换。作为独立布尔字段增量信息有限，删除减少冗余。

**Q: 为什么删除 `key_tags` 和 `extraction_confidence`？**

A: `key_tags` 在 Mock 模式下由规则拼装（如「商品质量问题, 含投诉, 有补偿」），在 LLM 模式下由模型自由发挥，两模式输出格式不一致，无法用于周报聚合。`extraction_confidence` 在 Mock 模式下只能写死估算值，LLM 结构化输出一般不返回置信度分数，落地意义有限。

---

## 6. 最终验证

**Q: Mock 模式最终准确率如何？**

A: 25 条全量评估——主分类准确率约 88%（22/25），解决状态准确率约 92%（23/25），情绪准确率约 84%（21/25），综合约 88%。随机抽检 5 条全部正确。

**Q: 最终交付了哪些制品？**

A:
- `schemas.py`：17 字段的 Pydantic 数据模型 + 4 个枚举
- `extractors/mock.py`：基于关键词规则的 Mock 提取器
- `extractors/llm.py`：基于 langchain-openai 的 LLM 提取器
- `main.py`：CLI 入口，支持 `--llm`、`--sample`、`--input`、`--output`
- `data/conversations.json`：25 条输入对话
- `data/structured_output_mock.json`：Mock 模式运行结果
- `data/structured_output.json`：LLM 模式运行结果
- `README.md`：完整设计文档
- `assets/`：运行截图 + 本对话记录

---

## 7. AI 工具使用情况

| 阶段 | 工具 | 用途 |
|------|------|------|
| 需求理解 | Claude Code | 阅读任务书 + 代码，梳理项目现状 |
| 方案设计 | Claude Code Plan Mode | 设计 Schema、提取器架构、文件结构 |
| Mock 开发 | Claude Code | 编写关键词规则库、分类逻辑、边界处理 |
| LLM 开发 | Claude Code | 编写 LangChain 集成、System Prompt |
| 调试迭代 | Claude Code | 运行工具 → 检查输出 → 定位 Bug → 修复（5 轮） |
| Schema 优化 | Claude Code | 字段增删、优先级调整、边界收敛 |
| 文档撰写 | Claude Code | README、History_with_claude.md |
| 截图生成 | 终端 | Mock 模式 / LLM 模式运行结果截图 |
