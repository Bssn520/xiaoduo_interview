from enum import Enum

from pydantic import BaseModel, Field


# ── Enums ──────────────────────────────────────────────

class Channel(str, Enum):
    ONLINE = "在线"
    PHONE = "电话"


class IssueCategory(str, Enum):
    PRODUCT_QUALITY = "商品质量问题"
    LOGISTICS = "物流配送问题"
    REFUND_RETURN = "退款退货问题"
    ACCOUNT_SECURITY = "账号安全问题"
    COUPON_PROMOTION = "优惠券促销问题"
    PRODUCT_INQUIRY = "商品咨询"
    COMPLAINT_SUGGESTION = "投诉建议"
    SIZE_EXCHANGE = "尺码换货"
    ORDER_CANCEL = "订单取消修改"
    RESTOCK_INQUIRY = "补货查询"
    NO_CLEAR_INTENT = "无明确诉求"


class ResolutionType(str, Enum):
    RESOLVED = "resolved"
    PARTIALLY_RESOLVED = "partially_resolved"
    UNRESOLVED = "unresolved"
    NO_ACTION_NEEDED = "no_action_needed"
    ESCALATED = "escalated"


class Sentiment(str, Enum):
    POSITIVE = "positive"
    NEGATIVE = "negative"
    NEUTRAL = "neutral"
    MIXED = "mixed"


# ── Sub-models ─────────────────────────────────────────

class Issue(BaseModel):
    """单个用户诉求"""
    summary: str = Field(description="问题简述")
    category: IssueCategory = Field(description="问题分类")
    is_resolved: bool = Field(description="此问题是否得到解决")
    resolution: str | None = Field(default=None, description="处理方式简述")


# ── Top-level model ────────────────────────────────────

class ConversationExtract(BaseModel):
    """单条对话的完整提取结果"""
    conversation_id: str = Field(description="对话ID")
    channel: Channel = Field(description="沟通渠道")
    agent: str = Field(description="客服名称")
    turn_count: int = Field(description="对话轮次（一条消息为一轮）")

    # 诉求相关
    user_issues: list[Issue] = Field(description="用户诉求列表，支持多诉求")
    primary_category: IssueCategory = Field(description="主要问题分类（按优先级取第一个）")

    # 解决相关
    resolution_summary: str | None = Field(default=None, description="整体解决/处理结果简述")
    is_resolved: bool = Field(description="核心问题是否已解决")
    resolution_type: ResolutionType = Field(description="解决类型")

    # 情绪相关
    user_sentiment: Sentiment = Field(description="综合用户情绪")
    sentiment_start: Sentiment = Field(description="对话起始时的用户情绪")
    sentiment_end: Sentiment = Field(description="对话结束时的用户情绪")

    # 特殊标记
    has_complaint: bool = Field(description="是否包含用户投诉")
    has_escalation: bool = Field(description="是否转人工/升级处理")

    # 补偿 & 跟进
    compensation_offered: str | None = Field(default=None, description="客服提供的补偿措施")
    requires_follow_up: bool = Field(description="是否需要后续跟进")
    follow_up_detail: str | None = Field(default=None, description="跟进说明")
