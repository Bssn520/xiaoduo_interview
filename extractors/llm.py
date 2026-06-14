"""LLM 提取器 —— 通过 langchain-openai 调用 LLM API 进行结构化提取"""

from langchain_openai import ChatOpenAI

from config import config
from extractors.base import BaseExtractor
from schemas import ConversationExtract

# ── Prompt 模板 ──────────────────────────────────────────

SYSTEM_PROMPT = """你是一个客服对话分析专家。你的任务是从客服对话中提取结构化信息，供客服主管做周报使用。

## 提取规则

### 字段说明
- conversation_id: 对话ID
- channel: 沟通渠道，从 ["在线", "电话"] 中选择
- agent: 客服名称
- turn_count: 对话轮次（每条消息算一轮）
- user_issues: 用户诉求列表，每条包含：
  - summary: 问题简述（15字以内）
  - category: 问题分类，严格从以下枚举中选择：
    商品质量问题 / 物流配送问题 / 退款退货问题 / 账号安全问题 / 优惠券促销问题 / 商品咨询 / 投诉建议 / 尺码换货 / 订单取消修改 / 补货查询 / 无明确诉求
  - is_resolved: 此诉求是否解决
  - resolution: 处理方式简述，未解决时为 null
- primary_category: 主要分类（取第一个诉求的分类）
- resolution_summary: 整体解决/处理结果简述，未解决时为 null
- is_resolved: 核心问题是否已解决
- resolution_type: 解决类型，从以下枚举中选择：
  resolved / partially_resolved / unresolved / no_action_needed / escalated
- user_sentiment: 综合用户情绪，从以下枚举中选择：
  positive / negative / neutral / mixed
- sentiment_start: 对话起始时的用户情绪（第一条用户消息），从以下枚举中选择：
  positive / negative / neutral / mixed
- sentiment_end: 对话结束时的用户情绪（最后一条用户消息），从以下枚举中选择：
  positive / negative / neutral / mixed
- has_complaint: 是否包含用户投诉
- has_escalation: 是否转人工或升级处理
- compensation_offered: 客服提供的补偿措施，没有时为 null
- requires_follow_up: 是否需要后续跟进
- follow_up_detail: 跟进说明，不需要时为 null

### 边界情况处理
1. 多诉求对话：一个对话可能有多个诉求（如同时问退货和快递），user_issues 应包含所有诉求
2. 转人工：检测到"转人工客服""转接"等，has_escalation=true，resolution_type=escalated
3. 信息缺失：用户未表达明确诉求（如只说了"你好"），category 为 "无明确诉求"，resolution_type 为 no_action_needed
4. 情绪激烈：注意感叹号、粗俗用语、投诉语气
5. 用户放弃：用户说"算了""不用了"等，视为未解决
6. 历史问题：用户提到"上次""之前"的问题，注意与前序问题的关联
"""

USER_MESSAGE_TEMPLATE = """请分析以下客服对话并提取结构化信息：

对话ID: {conversation_id}
渠道: {channel}
客服: {agent}

对话内容:
{dialogue}

请严格按照 JSON Schema 输出提取结果。"""


# ── LLM 提取器 ──────────────────────────────────────────

class LLMExtractor(BaseExtractor):
    """通过 LLM API 进行结构化提取"""

    def __init__(self, model_id: str | None = None, base_url: str | None = None, api_key: str | None = None):
        self.model_id = model_id or config.OPENAI_MODEL_ID
        self.base_url = base_url or config.OPENAI_BASE_URL
        self.api_key = api_key or config.OPENAI_API_KEY

        if not self.api_key:
            raise ValueError("OPENAI_API_KEY 未配置，请设置 .env 文件或环境变量")

        self.llm = ChatOpenAI(
            model=self.model_id,
            base_url=self.base_url,
            api_key=self.api_key,
            temperature=0.1,  # 低温度以获得稳定输出
            extra_body={"thinking": {"type": "disabled"}}
        )

        # 使用结构化输出
        self.structured_llm = self.llm.with_structured_output(ConversationExtract, method="function_calling")

    def extract(self, conversation: dict) -> ConversationExtract:
        dialogue_lines: list[str] = []
        for turn in conversation["turns"]:
            role_label = "用户" if turn["role"] == "user" else f"客服({conversation['agent']})"
            dialogue_lines.append(f"{role_label}: {turn['content']}")

        dialogue = "\n".join(dialogue_lines)

        user_message = USER_MESSAGE_TEMPLATE.format(
            conversation_id=conversation["id"],
            channel=conversation["channel"],
            agent=conversation["agent"],
            dialogue=dialogue,
        )

        result: ConversationExtract = self.structured_llm.invoke([
            {"role": "system", "content": SYSTEM_PROMPT},
            {"role": "user", "content": user_message},
        ])

        # 确保 conversation_id、channel、agent、turn_count 与输入一致
        result.conversation_id = conversation["id"]
        result.channel = conversation["channel"]  # type: ignore[assignment]
        result.agent = conversation["agent"]
        result.turn_count = len(conversation["turns"])

        return result
