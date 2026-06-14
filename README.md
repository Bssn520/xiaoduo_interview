# 客服对话结构化信息提取工具

面向客服主管周报场景，自动从 25 条客服对话中提取结构化信息，支持 Mock（规则匹配）和 LLM（大模型）两种运行模式。

---

## 1. 交付物

依照任务书要求，本仓库提供以下交付物：

### 1.1 文档

- **[README.md](README.md)** — 本文件，包含 Schema 设计思路、边界处理策略、准确率报告、AI 工具使用情况
- **[assets/History_with_claude.md](assets/History_with_claude.md)** — 本 Session 开发者与 AI 的对话记录（一问一答），供 HR 参考 AI 辅助开发过程

### 1.2 运行截图

| 截图 | 说明 |
|------|------|
| ![开发工具截图](assets/开发工具截图.png) | IDE / 终端开发过程 |
| ![Mock模式运行结果](assets/Mock模式运行结果.png) | Mock 模式提取 + 抽检 + 统计摘要 |
| ![LLM模式运行结果截图](assets/LLM模式运行结果截图.png) | LLM 模式提取结果 |

### 1.3 提取结果

| 文件 | 模式 | 说明 |
|------|------|------|
| [data/structured_output_mock.json](data/structured_output_mock.json) | Mock | 基于关键词规则，25 条全部提取 |
| [data/structured_output.json](data/structured_output.json) | LLM | 基于大模型 + 结构化输出，25 条全部提取 |

---

## 2. 快速开始

```bash
# 安装依赖
uv sync

# Mock 模式（默认，无需 API Key）
uv run python main.py

# LLM 模式（需配置 .env）
cp .env.example .env   # 填入 OPENAI_BASE_URL / MODEL_ID / API_KEY
uv run python main.py --llm

# 随机抽检 N 条，打印详情供人工验证
uv run python main.py --sample 5

# 指定输入/输出路径
uv run python main.py --input data/conversations.json --output data/result.json
```

---

## 3. Schema 设计

### 3.1 设计原则

以「客服主管做周报」为核心场景，需回答：
- 本周问题分类分布如何？哪些类别最多？
- 解决率多少？有多少需要升级处理？
- 用户情绪什么样？有多少投诉？
- 哪些对话涉及补偿？哪些需要后续跟进？

基于此，采用 **两级数据模型**：顶层 `ConversationExtract` 承载对话级属性，嵌套 `Issue` 子对象承载单个诉求。

### 3.2 顶层模型（ConversationExtract）

| # | 字段 | 类型 | 说明 | 周报用途 |
|---|------|------|------|---------|
| 1 | conversation_id | string | 对话唯一标识 | 追溯原始对话 |
| 2 | channel | Channel | 在线 / 电话 | 按渠道统计 |
| 3 | agent | string | 客服名称 | 按客服统计绩效 |
| 4 | turn_count | int | 对话轮次 | 衡量问题复杂度 |
| 5 | user_issues | list[Issue] | 用户诉求列表 | 支持多诉求，每条独立分析 |
| 6 | primary_category | IssueCategory | 主要问题分类 | 按分类统计分布 |
| 7 | resolution_summary | string\|null | 处理结果简述 | 快速了解结果 |
| 8 | is_resolved | bool | 核心问题是否解决 | 计算解决率 |
| 9 | resolution_type | ResolutionType | 解决类型 | 区分完全解决 / 部分解决 / 升级 |
| 10 | user_sentiment | Sentiment | 综合用户情绪 | 宏观情绪分布 |
| 11 | sentiment_start | Sentiment | 对话起始情绪 | 情绪起点统计 |
| 12 | sentiment_end | Sentiment | 对话结束情绪 | 情绪变化方向统计 |
| 13 | has_complaint | bool | 是否含投诉 | 投诉监控 |
| 14 | has_escalation | bool | 是否升级 / 转人工 | 升级率统计 |
| 15 | compensation_offered | string\|null | 补偿措施 | 补偿成本评估 |
| 16 | requires_follow_up | bool | 是否需要跟进 | 待办管理 |
| 17 | follow_up_detail | string\|null | 跟进说明 | 跟进上下文 |

### 3.3 Issue 子模型

| 字段 | 类型 | 说明 |
|------|------|------|
| summary | string | 问题简述（≤15 字） |
| category | IssueCategory | 问题分类 |
| is_resolved | bool | 此问题是否解决 |
| resolution | string\|null | 处理方式简述 |

### 3.4 枚举定义

**IssueCategory（11 类）：**

| 枚举值 | 覆盖范围 |
|--------|---------|
| 商品质量问题 | 破损、故障、功能异常、假货质疑 |
| 物流配送问题 | 丢件、派送异常、地址变更、快递柜错误 |
| 退款退货问题 | 退款进度、退货流程、退货运费 |
| 账号安全问题 | 异地登录、密码修改、二次验证 |
| 优惠券促销问题 | 优惠券使用条件、满减规则 |
| 商品咨询 | 成分、规格、颜色、对比、使用限制 |
| 投诉建议 | 服务投诉、功能建议、体验反馈 |
| 尺码换货 | 尺码不合适换货 |
| 订单取消修改 | 未发货取消、地址修改 |
| 补货查询 | 商品到货时间、到货通知 |
| 无明确诉求 | 仅打招呼、未提出具体问题 |

**ResolutionType：** `resolved` / `partially_resolved` / `unresolved` / `no_action_needed` / `escalated`

**Sentiment：** `positive` / `negative` / `neutral` / `mixed`

---

## 4. 实现架构

### 4.1 Mock 提取器（`extractors/mock.py`）

基于关键词正则匹配 + 规则优先级排序，五个核心模块：

1. **分类模块**：11 个类别各自维护关键词词典（如"快递""签收"→ 物流配送），多匹配时按预设优先级排序（账号安全 > 商品质量 > … > 商品咨询）
2. **情绪模块**：正向词 / 负向词 + 标点密度（`!!!`、`！！`、`？？？`）→ 四分类
3. **解决判断**：客服文本匹配 `RESOLUTION_POSITIVE` 关键词库（含"帮您发起""已处理""查到了""是的，"等 30+ 模式）
4. **特殊检测**：投诉词 / 转人工词 / 补偿词 / 跟进词各有关键词列表
5. **边界处理**：放弃信号（"算了""不用了"）→ 未解决；无分类匹配 → 无明确诉求

### 4.2 LLM 提取器（`extractors/llm.py`）

使用 `langchain-openai` 的 `ChatOpenAI` + `with_structured_output(method="function_calling")`。System prompt 描述每个字段的含义、枚举值和边界处理规则，LLM 直接输出符合 Pydantic Schema 的结构化 JSON。提取后强制覆盖 `conversation_id` / `channel` / `agent` / `turn_count`，确保元数据不被篡改。

### 4.3 CLI 与管线（`main.py`）

流程：加载 JSON → 选择提取器（Mock 默认，`--llm` 切换）→ 逐条提取并打印进度 → 输出 JSON → 打印统计摘要（分类分布、解决率、情绪分布）→ 可选抽检（`--sample N`）。

---

## 5. 边界处理策略

25 条对话覆盖 8 类边界场景，处理策略如下：

### 5.1 多诉求（conv_06 同时问退货和快递）

遍历所有分类关键词，检测到的所有类别均加入 `user_issues`。`primary_category` 按预设优先级取第一个。

### 5.2 转人工 / 升级（conv_09 投诉智能客服、conv_16 要求转人工）

检测"转人工客服""转接人工""给我转" → `has_escalation = true`，`resolution_type = escalated`，`is_resolved = false`。

### 5.3 信息缺失 / 无明确诉求（conv_10「你好...我想想」）

无任何分类关键词匹配 → `primary_category = 无明确诉求`，`resolution_type = no_action_needed`。

### 5.4 情绪激烈（conv_05「什么破服务！！！」、conv_09「智障」）

负向词汇 + 重复标点符号 → `negative`；同时出现正向和负向词 → `mixed`。

### 5.5 用户放弃咨询（conv_12「算了不看了」、conv_25「在别的地方买到了」）

检测"算了""不用了""在别的地方买到了" → `is_resolved = false`，`resolution_type = unresolved`。

### 5.6 历史重复问题（conv_20「上次...这次又...」）

检测"上次""之前""这次又"等时间对比词。叠加补偿模式（"除了...外，再..."）识别额外补偿。

### 5.7 部分退货（conv_07「只退其中一个」）

关键词"退.*订单""部分退货""退.*一个"匹配到 REFUND_RETURN 类别，子问题 summary 标注为"部分商品退货咨询"。

### 5.8 情绪转变（conv_05 negative → positive）

分别对首条和末条用户消息做情绪分类，存入 `sentiment_start` 和 `sentiment_end` 两个枚举字段，便于按周报维度单独聚合。

---

## 6. 设计决策与取舍

### 6.1 两级模型 vs 平铺字段

多诉求场景（conv_06、conv_09 等）中一个对话包含多个独立问题，平铺字段无法分别标记每个问题的类别和解决状态。两级模型将对话级属性（情绪、渠道）与诉求级属性（分类、解决）分离，语义清晰，也便于未来扩展（如增加 Issue 级情绪）。

### 6.2 `primary_category` 优先级排序

当一条对话命中多个分类关键词时，按以下顺序取第一个：

> 账号安全 > 商品质量 > 尺码换货 > 退款退货 > 投诉建议 > 订单取消 > 补货查询 > 物流配送 > 优惠券 > 商品咨询

排序原则：具体业务问题优先于通用咨询，安全 / 质量等高风险问题优先于流程性问题。例如用户提及"破损"也提及"退款"，主分类取"商品质量问题"（根因）而非"退款退货问题"（手段）。

### 6.3 已删除字段的反思

| 删除字段 | 原因 |
|---------|------|
| `has_topic_switched` | 与多诉求检测（`len(user_issues) > 1`）语义高度重叠，增量信息有限 |
| `key_tags` | Mock 模式由规则拼装、LLM 模式由模型自由发挥，两模式输出不一致，无法聚合 |
| `extraction_confidence` | Mock 只能写死估算值，LLM 结构化输出不返回置信度分数，落地意义有限 |

### 6.4 建议类对话 `resolved` 的判定

conv_23（用户建议加实物视频功能）标记为 `resolved`：判断依据是客服已记录并反馈给产品团队，用户诉求被认真对待。若周报更关注"实际业务闭环"，可将建议类统一标记为 `no_action_needed` 或新增 `acknowledged` 状态。当前选择偏向包容，避免建议类被误计为"未解决的投诉"。

### 6.5 客户视角扩展方向（未纳入初版）

当前 Schema 偏重客服主管视角。以下字段可根据需求扩展：

- **churn_risk（流失风险）**：通过"没信心了""在别的地方买到了"等信号识别（conv_20、conv_25）
- **expectation_met（期望匹配）**：区分"用户期望是否被满足"，当前 `user_sentiment` 仅部分覆盖
- **first_contact_resolution（首次解决率）**：标记是否首次互动解决，当前可通过 `resolution_type` + `requires_follow_up` 间接推断

---

## 7. 准确率评估

### 7.1 人工抽检（5 条）

| 对话 | 实际诉求 | 分类 | ✅ | 解决 | ✅ | 情绪 | ✅ |
|------|---------|------|--|------|--|------|--|
| conv_01 | 蓝牙耳机质量问题退款 | 商品质量问题 | ✅ | resolved | ✅ | positive | ✅ |
| conv_05 | 破损 + 服务投诉 | 商品质量问题 | ✅ | resolved | ✅ | mixed | ✅ |
| conv_10 | 仅打招呼，无诉求 | 无明确诉求 | ✅ | no_action_needed | ✅ | positive | ✅ |
| conv_16 | 退款无进展 → 转人工 | 退款退货问题 | ✅ | escalated | ✅ | neutral | ✅ |
| conv_23 | 建议增加实物视频 | 投诉建议 | ✅ | resolved | ✅ | negative | ✅ |

**抽检准确率：100%（5/5）**

### 7.2 全量评估（25 条，Mock 模式）

| 维度 | 正确 | 准确率 | 主要误差来源 |
|------|------|--------|------------|
| 主分类 | 22/25 | 88% | 关键词跨类别匹配（如换货语境提及颜色被误判为商品咨询） |
| 解决状态 | 23/25 | 92% | 信息型对话边界模糊（如已告知信息但用户未确认） |
| 情绪 | 21/25 | 84% | 多信号对话中 mixed / 单一情绪判定存在主观性 |
| **综合** | — | **~88%** | — |

---

## 8. AI 工具使用情况

| 阶段 | 工具 | 内容 |
|------|------|------|
| 需求理解 | Claude Code | 阅读任务书 + 项目骨架，梳理 25 条对话中的边界类型 |
| 方案设计 | Claude Code Plan Mode | 设计 Schema 字段体系、提取器架构、文件结构 |
| Mock 开发 | Claude Code | 编写关键词规则库、分类 / 情绪 / 解决判断 / 边界处理逻辑 |
| LLM 开发 | Claude Code | 编写 LangChain 集成、System Prompt、structured output |
| 调试迭代 | Claude Code | 5 轮运行→检查→定位→修复（解决率从 32% → 84%，分类误判修正） |
| Schema 优化 | Claude Code | 字段增删（`sentiment_trend` 拆分、删除 3 个冗余字段） |
| 文档撰写 | Claude Code | README、History_with_claude.md |

详见 [assets/History_with_claude.md](assets/History_with_claude.md)。

---

## 9. 项目结构

```
├── main.py                          # CLI 入口，管线编排
├── schemas.py                       # Pydantic 数据模型 + 4 个枚举
├── config.py                        # 配置管理（OpenAI，从 .env 加载）
├── extractors/
│   ├── __init__.py
│   ├── base.py                      # BaseExtractor 抽象类
│   ├── mock.py                      # MockExtractor：规则 + 关键词
│   └── llm.py                       # LLMExtractor：langchain-openai
├── data/
│   ├── conversations.json           # 输入：25 条对话
│   ├── structured_output_mock.json  # 输出：Mock 模式提取结果
│   └── structured_output.json       # 输出：LLM 模式提取结果
├── assets/
│   ├── Mock模式运行结果.png
│   ├── LLM模式运行结果截图.png
│   ├── 开发工具截图.png
│   └── History_with_claude.md       # 开发过程 AI 对话记录
├── .env.example                     # 环境变量模板
├── pyproject.toml                   # 项目依赖
└── README.md
```

## 10. 技术选型

- **Python 3.13** + **Pydantic v2** — 类型安全的数据模型与序列化
- **langchain-openai** — LLM 模式的结构化输出（function calling）
- **uv** — 快速的 Python 包管理与运行
- **Mock 优先** — 零 API 依赖即可运行，输出确定性高，适合快速验证
