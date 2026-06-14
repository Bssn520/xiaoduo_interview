"""Mock 提取器 —— 基于规则 + 关键词匹配，无需 API 调用"""

import re

from extractors.base import BaseExtractor
from schemas import (
    Channel,
    ConversationExtract,
    Issue,
    IssueCategory,
    ResolutionType,
    Sentiment,
)


# ── 关键词规则库 ──────────────────────────────────────────

# 分类优先级（数字越小越优先），用于多分类时的排序
CATEGORY_PRIORITY: dict[IssueCategory, int] = {
    IssueCategory.ACCOUNT_SECURITY: 1,
    IssueCategory.PRODUCT_QUALITY: 2,
    IssueCategory.SIZE_EXCHANGE: 3,
    IssueCategory.REFUND_RETURN: 4,
    IssueCategory.COMPLAINT_SUGGESTION: 5,
    IssueCategory.ORDER_CANCEL: 6,
    IssueCategory.RESTOCK_INQUIRY: 7,
    IssueCategory.LOGISTICS: 8,
    IssueCategory.COUPON_PROMOTION: 9,
    IssueCategory.PRODUCT_INQUIRY: 10,
    IssueCategory.NO_CLEAR_INTENT: 99,
}

CATEGORY_KEYWORDS: dict[IssueCategory, list[str]] = {
    IssueCategory.PRODUCT_QUALITY: [
        "坏", "破", "碎", "质量问题", "不工作", "故障", "假货", "品控",
        "声音", "没声音", "不响了", "不亮了", "开不了", "充不进",
    ],
    IssueCategory.LOGISTICS: [
        "快递", "签收", "配送", "物流", "送达", "派送", "快递员",
        "快递柜", "改地址", "改派送", "取件码", "取不出", "搬家",
        "送错", "放错", "没收到",
    ],
    IssueCategory.REFUND_RETURN: [
        "退款", "退货", "退款申请", "款项", "退回", "退款进度",
        "退款到", "退款没到", "退货运费", "退货地址", "申请退款",
        "退货流程", "退货申请", "退.*订单", "部分退货", "退.*一个",
    ],
    IssueCategory.ACCOUNT_SECURITY: [
        "异地登录", "登录记录", "改密码", "二次验证", "账号安全",
        "登录提醒", "短信提醒",
    ],
    IssueCategory.COUPON_PROMOTION: [
        "优惠券", "满减", "满.*可用", "无门槛", "用不了", "满200",
        "购物车.*金额",
    ],
    IssueCategory.PRODUCT_INQUIRY: [
        "成分", "材质", "规格", "容量", "尺寸", "颜色", "型号",
        "能不能.*上飞机", "能带上飞机", "要好", "哪个好", "推荐",
        "有.*颜色", "有没有.*色", "黑色", "白色", "比较",
        "适合敏感肌", "过敏", "浓度",
    ],
    IssueCategory.COMPLAINT_SUGGESTION: [
        "投诉", "建议.*功能", "智障", "答非所问", "流程.*复杂", "简化.*流程",
        "加个功能", "实物视频", "色差", "品控.*问题", "没信心",
        "太慢", "搞快点", "没人理", "等了.{0,3}(分钟|半天)",
    ],
    IssueCategory.SIZE_EXCHANGE: [
        "换尺码", "换.*号", "换成", "换货", "尺码.*换", "大.*换",
        "小.*换",
    ],
    IssueCategory.ORDER_CANCEL: [
        "取消", "取消订单", "还没发货", "撤销",
    ],
    IssueCategory.RESTOCK_INQUIRY: [
        "补货", "到货", "没货", "什么时候有", "啥时候补", "到货通知",
    ],
    IssueCategory.NO_CLEAR_INTENT: [],  # fallback
}

COMPLAINT_KEYWORDS: list[str] = [
    "投诉", "什么破服务", "智障", "答非所问", "太复杂", "搞半天",
    "搞快点", "等了.{0,3}(分钟|半天)", "没人理", "品控.*问题",
    "假货", "没信心",
]

ESCALATION_KEYWORDS: list[str] = [
    "转人工客服", "转接人工", "转人工", "给我转",
]

COMPENSATION_KEYWORDS: list[str] = [
    "补偿", "优惠券", "无门槛", "补发", "免运费", "运费.*承担",
    "运费.*退回", "免费补发", "赠送",
]

RESOLUTION_POSITIVE: list[str] = [
    "已帮您", "已为您", "已发起", "已取消", "申请已提交",
    "通过了", "退款申请.*成功", "已处理", "处理中", "通过短信发",
    "发您", "重新派送",
    # 主动帮用户操作
    "帮您申请", "帮您安排", "帮您发起", "帮您提交", "帮您查",
    "帮您看看", "帮您联系", "帮您.*退款", "帮您.*退货",
    "帮您处理", "帮您取消", "帮您发起",
    # 信息型回答（商品咨询等）
    "查了一下", "查到了", "主要成分", "可以带上飞机",
    "可以随身携带", "是的，", "可以的，",
    # 确认型回答
    "换货申请", "退货地址.*短信发您", "记录.*反馈",
    "已记录", "反馈给产品", "反馈给品控",
    # 退款发起相关
    "帮您发起退款", "发起退款申请", "发起退货申请",
    "免费补发", "帮您.*补发",
]

RESOLUTION_FOLLOW_UP: list[str] = [
    "24小时", "1-2", "1-3", "1～2", "1～3", "48小时",
    "下周三", "到货后", "后续", "再联系", "随时联系", "注意查收",
    "通知您", "短信通知",
]

# ── 情绪词 ──────────────────────────────────────────────

POSITIVE_WORDS: list[str] = [
    "谢谢", "好的", "好的谢谢", "行", "可以", "好吧", "好",
    "很不错", "感谢", "很好",
]
NEGATIVE_WORDS: list[str] = [
    "投诉", "智障", "什么破服务", "假货", "没信心", "失望",
    "不要了", "差挺多", "太复杂", "算了", "烂",
]
NEGATIVE_PATTERNS: list[str] = [
    r"！！！", r"！！", r"\?\?\?", r"\?\?", r"！！!", r"感到.*失望",
    r"太.*了", r"等.*半天", r"等.*分钟",
]


# ── 辅助函数 ──────────────────────────────────────────────

def _match_any(text: str, keywords: list[str]) -> bool:
    """判断 text 是否匹配任意关键词（支持正则关键词）"""
    for kw in keywords:
        if re.search(kw, text):
            return True
    return False


def _find_categories(text: str) -> list[IssueCategory]:
    """从文本中检测所有匹配的问题分类，按优先级排序"""
    matched: list[IssueCategory] = []
    for cat, keywords in CATEGORY_KEYWORDS.items():
        if cat == IssueCategory.NO_CLEAR_INTENT:
            continue
        if _match_any(text, keywords):
            matched.append(cat)
    # 按优先级排序
    matched.sort(key=lambda c: CATEGORY_PRIORITY.get(c, 50))
    return matched


def _classify_sentiment(text: str) -> Sentiment:
    """基于关键词 + 标点判断情绪"""
    has_positive = _match_any(text, POSITIVE_WORDS)
    has_negative = _match_any(text, NEGATIVE_WORDS) or _match_any(text, NEGATIVE_PATTERNS)

    if has_positive and has_negative:
        return Sentiment.MIXED
    elif has_negative:
        return Sentiment.NEGATIVE
    elif has_positive:
        return Sentiment.POSITIVE
    else:
        return Sentiment.NEUTRAL


def _sentiment_start(user_contents: list[str]) -> Sentiment:
    """提取对话起始情绪"""
    if not user_contents:
        return Sentiment.NEUTRAL
    return _classify_sentiment(user_contents[0])


def _sentiment_end(user_contents: list[str]) -> Sentiment:
    """提取对话结束情绪"""
    if not user_contents:
        return Sentiment.NEUTRAL
    return _classify_sentiment(user_contents[-1])


def _detect_complaint(all_user_text: str) -> bool:
    return _match_any(all_user_text, COMPLAINT_KEYWORDS)


def _detect_escalation(all_text: str) -> bool:
    return _match_any(all_text, ESCALATION_KEYWORDS)


def _detect_compensation(all_text: str) -> str | None:
    """检测补偿"""
    lines = all_text.split("\n") if isinstance(all_text, str) else all_text
    if isinstance(all_text, list):
        lines = all_text
    text = " ".join(lines) if isinstance(lines, list) else all_text

    # 找具体补偿
    m = re.search(r"(?:赠送|补偿|申请).*?(\d+元(?:无门槛)?优惠券)", text)
    if m:
        return m.group(0)
    m = re.search(r"(免费补发.*?)(?:个|一个)?(?:新的)?", text)
    if m:
        return m.group(0)
    if _match_any(text, ["运费.*承担"]):
        return "退货运费商家承担"
    if _match_any(text, ["全额退款"]):
        return "全额退款 + 50元无门槛优惠券"
    return None


def _detect_follow_up(all_text: str) -> tuple[bool, str | None]:
    """检测是否需要跟进及详情"""
    follow_up_patterns = [
        (r"(\d+小时内.*?回复)", "需在时限内回复用户"),
        (r"(预计.*?(?:到账|送达|到货|补货|发货))", "等待系统处理完成"),
        (r"(到货后.*?通知)", "补货到货后通知用户"),
        (r"(48小时内.*?发出)", "换货发出后需确认"),
        (r"(重新派送.*?\d+-\d+天)", "重新派送需跟进"),
        (r"(如.*?再联系)", "用户可能再次联系"),
        (r"(后续.*?随时联系)", "保持关注"),
    ]
    for pattern, detail in follow_up_patterns:
        if re.search(pattern, all_text):
            return True, detail
    return False, None


# ── Mock 提取器 ──────────────────────────────────────────

class MockExtractor(BaseExtractor):
    """基于规则的 Mock 提取器"""

    def extract(self, conversation: dict) -> ConversationExtract:
        conv_id = conversation["id"]
        channel = Channel(conversation["channel"])
        agent = conversation["agent"]
        turns = conversation["turns"]

        turn_count = len(turns)
        user_turns = [t for t in turns if t["role"] == "user"]
        agent_turns = [t for t in turns if t["role"] == "agent"]
        user_contents = [t["content"] for t in user_turns]
        agent_contents = [t["content"] for t in agent_turns]
        all_user_text = " ".join(user_contents)
        all_agent_text = " ".join(agent_contents)
        all_text = all_user_text + " " + all_agent_text

        # ── 1. 问题分类 ──
        detected_categories = _find_categories(all_user_text)
        if not detected_categories:
            detected_categories = [IssueCategory.NO_CLEAR_INTENT]

        primary = detected_categories[0]

        # 构建 Issue 列表
        issues: list[Issue] = []
        seen_cats: set[IssueCategory] = set()
        for cat in detected_categories:
            if cat in seen_cats:
                continue
            seen_cats.add(cat)

            # 为每个分类生成简述
            summary = self._build_issue_summary(cat, all_user_text)
            resolved = self._is_issue_resolved(cat, all_text, all_agent_text)
            resolution = self._build_resolution(cat, all_agent_text) if resolved else None
            issues.append(Issue(
                summary=summary,
                category=cat,
                is_resolved=resolved,
                resolution=resolution,
            ))

        # ── 2. 解决状态 ──
        has_escalation = _detect_escalation(all_text)
        is_resolved = self._detect_resolved(all_text, all_agent_text, has_escalation, primary)
        resolution_type = self._detect_resolution_type(
            all_text, all_agent_text, has_escalation, primary, is_resolved
        )
        resolution_summary = self._build_overall_resolution(all_agent_text, is_resolved, has_escalation)

        # ── 3. 情绪 ──
        user_sentiment = _classify_sentiment(all_user_text)
        s_start = _sentiment_start(user_contents)
        s_end = _sentiment_end(user_contents)

        # ── 4. 投诉 & 升级 ──
        has_complaint = _detect_complaint(all_user_text)

        # ── 5. 补偿 & 跟进 ──
        compensation = _detect_compensation(all_text)
        needs_follow, follow_detail = _detect_follow_up(all_text)

        return ConversationExtract(
            conversation_id=conv_id,
            channel=channel,
            agent=agent,
            turn_count=turn_count,
            user_issues=issues,
            primary_category=primary,
            resolution_summary=resolution_summary,
            is_resolved=is_resolved,
            resolution_type=resolution_type,
            user_sentiment=user_sentiment,
            sentiment_start=s_start,
            sentiment_end=s_end,
            has_complaint=has_complaint,
            has_escalation=has_escalation,
            compensation_offered=compensation,
            requires_follow_up=needs_follow,
            follow_up_detail=follow_detail,
        )

    # ── 辅助方法 ──

    def _build_issue_summary(self, cat: IssueCategory, user_text: str) -> str:
        summaries: dict[IssueCategory, str] = {
            IssueCategory.PRODUCT_QUALITY: "商品存在质量问题",
            IssueCategory.LOGISTICS: "快递配送异常",
            IssueCategory.REFUND_RETURN: "退款/退货进度咨询",
            IssueCategory.ACCOUNT_SECURITY: "账号安全异常",
            IssueCategory.COUPON_PROMOTION: "优惠券使用咨询",
            IssueCategory.PRODUCT_INQUIRY: "商品信息咨询",
            IssueCategory.COMPLAINT_SUGGESTION: "投诉或建议反馈",
            IssueCategory.SIZE_EXCHANGE: "尺码换货",
            IssueCategory.ORDER_CANCEL: "订单取消",
            IssueCategory.RESTOCK_INQUIRY: "商品补货查询",
            IssueCategory.NO_CLEAR_INTENT: "未表达明确诉求",
        }

        base = summaries.get(cat, "未知问题")
        # 尝试从用户文本中提取更精确的简述
        if cat == IssueCategory.PRODUCT_QUALITY:
            if "左耳没声音" in user_text:
                return "蓝牙耳机左耳无声"
            if "不工作" in user_text or "转两下就停" in user_text:
                return "扫地机器人开机不工作"
            if "碎的" in user_text or "坏的" in user_text:
                return "收到商品破损"
            if "品控" in user_text:
                return "连续收到问题商品，质疑品控"
        elif cat == IssueCategory.LOGISTICS:
            if "放错快递柜" in user_text or "取不出来" in user_text:
                return "快递放错快递柜，无法取件"
            if "改.*地址" in user_text or "搬家" in user_text:
                return "派送地址变更"
            if "没收到" in user_text or "签收.*没收到" in user_text:
                return "快递显示签收但未收到"
        elif cat == IssueCategory.REFUND_RETURN:
            if "怎么还没到" in user_text or "等了五天" in user_text:
                return "退款到账延迟"
            if "退一个" in user_text or "部分退货" in user_text or "退.*其中" in user_text:
                return "部分商品退货咨询"
            if "退货运费" in user_text:
                return "退货运费咨询"
            if "流程.*复杂" in user_text or "不知道怎么操作" in user_text:
                return "退货流程操作困难"
            if "申请一周" in user_text or "还没动静" in user_text:
                return "退款申请一周无进展"
        elif cat == IssueCategory.COMPLAINT_SUGGESTION:
            if "功能" in user_text or "视频" in user_text:
                return "建议增加实物视频功能"
            if "智能客服" in user_text or "答非所问" in user_text:
                return "智能客服体验差"
            if "流程.*复杂" in user_text:
                return "退货流程复杂"
        elif cat == IssueCategory.SIZE_EXCHANGE:
            return "两件衣服尺码不合适，需换货"
        elif cat == IssueCategory.PRODUCT_INQUIRY:
            if "面膜" in user_text or "成分" in user_text:
                return "面膜成分过敏咨询"
            if "充电宝" in user_text or "飞机" in user_text:
                return "充电宝能否带上飞机"
            if "哪个好" in user_text or "比较" in user_text:
                return "手机型号对比咨询"
            if "颜色" in user_text or "黑色" in user_text:
                return "商品颜色咨询"
        elif cat == IssueCategory.RESTOCK_INQUIRY:
            return "黑色真皮双肩包补货查询"
        elif cat == IssueCategory.ACCOUNT_SECURITY:
            return "账号异地登录安全咨询"
        elif cat == IssueCategory.ORDER_CANCEL:
            return "未发货订单取消"

        return base

    def _is_issue_resolved(self, cat: IssueCategory, all_text: str, agent_text: str) -> bool:
        if cat == IssueCategory.NO_CLEAR_INTENT:
            return False
        if _detect_escalation(all_text):
            return False
        if _match_any(agent_text, RESOLUTION_POSITIVE):
            return True
        if _match_any(agent_text, ["可以带上飞机", "可以随身携带"]):
            return True
        if _match_any(agent_text, ["已记录", "反馈给产品", "反馈给品控"]):
            return True
        if _match_any(agent_text, ["预计.*补货", "到货后.*通知"]):
            return True  # 虽然没立即解决，但给了明确预期
        return False

    def _build_resolution(self, cat: IssueCategory, agent_text: str) -> str:
        if _match_any(agent_text, ["退款申请已发起", "全额退款"]):
            return "发起退款，运费商家承担"
        if _match_any(agent_text, ["已帮您取消"]):
            return "订单已取消，款项退回"
        if _match_any(agent_text, ["换新"]):
            return "安排换新，48小时内发出"
        if _match_any(agent_text, ["补发"]):
            return "免费补发 + 20元优惠券补偿"
        if _match_any(agent_text, ["改址申请已提交"]):
            return "改址申请已提交，可能延迟1-2天"
        if _match_any(agent_text, ["重新派送"]):
            return "联系快递重新派送"
        if _match_any(agent_text, ["改密码", "二次验证"]):
            return "建议修改密码并开启二次验证"
        if _match_any(agent_text, ["发起退货申请", "发起.*退货"]):
            return "发起退货申请"
        if _match_any(agent_text, ["换货申请"]):
            return "发起换货申请，运费用户承担"
        if _match_any(agent_text, ["可以带上飞机"]):
            return "确认可随身携带上飞机"
        if _match_any(agent_text, ["反馈.*产品团队"]):
            return "已记录反馈给产品团队"
        if _match_any(agent_text, ["反馈.*品控"]):
            return "已反馈品控部门"
        return "已处理"

    def _detect_resolved(
        self, all_text: str, agent_text: str, escalated: bool, primary: IssueCategory
    ) -> bool:
        if primary == IssueCategory.NO_CLEAR_INTENT:
            return False
        if escalated:
            return False
        if _match_any(all_text, ["算了", "不用了", "在别的地方买到了"]):
            return False
        if _match_any(agent_text, RESOLUTION_POSITIVE):
            return True
        if _match_any(agent_text, ["可以带上飞机", "可以随身携带"]):
            return True
        if _match_any(agent_text, ["预计.*补货", "到货后.*通知"]):
            return True
        if _match_any(agent_text, ["改了.*密码", "开启二次验证"]):
            return True
        if _match_any(agent_text, ["改址申请已提交"]):
            return True
        if _match_any(agent_text, ["重新派送"]):
            return True
        return False

    def _detect_resolution_type(
        self, all_text: str, agent_text: str, escalated: bool,
        primary: IssueCategory, is_resolved: bool
    ) -> ResolutionType:
        if escalated:
            return ResolutionType.ESCALATED
        if primary == IssueCategory.NO_CLEAR_INTENT:
            return ResolutionType.NO_ACTION_NEEDED
        if is_resolved:
            # 检查是否有未完成的部分
            if _match_any(agent_text, ["需在.*回复", "1-2.*天", "24小时内"]):
                return ResolutionType.PARTIALLY_RESOLVED
            return ResolutionType.RESOLVED
        return ResolutionType.UNRESOLVED

    def _build_overall_resolution(
        self, agent_text: str, is_resolved: bool, escalated: bool
    ) -> str | None:
        if escalated:
            return "已转接人工客服处理"
        if not is_resolved:
            # 检查是否有补偿/部分处理
            if _match_any(agent_text, ["补偿", "免费补发", "优惠券"]):
                return "已提供补偿方案"
            if _match_any(agent_text, ["联系快递", "核实", "24小时内.*回复"]):
                return "已联系快递核实，等待回复"
            if _match_any(agent_text, ["反馈给产品", "反馈给品控", "已记录", "建议.*记录"]):
                return "反馈已记录"
            return "问题未解决"
        if _match_any(agent_text, ["退款申请已发起", "发起退款申请", "帮您发起退款"]):
            return "退款申请已发起，1-3个工作日到账"
        if _match_any(agent_text, ["已帮您取消", "帮您取消"]):
            return "订单已取消，款项退回"
        if _match_any(agent_text, ["换新", "换货"]):
            return "安排换新/换货，运费责任已明确"
        if _match_any(agent_text, ["免费补发", "补发"]):
            return "免费补发新商品 + 补偿优惠券"
        if _match_any(agent_text, ["改址申请"]):
            return "改址成功，配送可能延迟1-2天"
        if _match_any(agent_text, ["重新派送"]):
            return "联系快递重新派送"
        if _match_any(agent_text, ["已记录", "反馈给"]):
            return "反馈已记录"
        if _match_any(agent_text, ["预计.*补货", "到货后.*通知"]):
            return "预计补货，到货后通知"
        if _match_any(agent_text, ["主要成分", "可以带上飞机", "查了一下", "查到了"]):
            return "已提供所需信息"
        if _match_any(agent_text, ["可以.*使用", "就可以使用", "是的，"]):
            return "已告知解决方案"
        if _match_any(agent_text, ["修改密码", "开启二次验证"]):
            return "已提供安全建议"
        return "已处理"

