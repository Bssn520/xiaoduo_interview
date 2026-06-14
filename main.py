"""客服对话结构化信息提取工具

用法:
    uv run python main.py              # Mock 模式（默认）
    uv run python main.py --llm        # LLM 模式（需配置 .env）
    uv run python main.py --sample 5   # 随机抽检 N 条
    uv run python main.py --input data/custom.json  # 指定输入文件
"""

import argparse
import json
import random
import sys
from collections import Counter
from pathlib import Path

from extractors import MockExtractor, LLMExtractor, BaseExtractor
from schemas import ConversationExtract


# ── 加载数据 ────────────────────────────────────────────

def load_conversations(filepath: str) -> list[dict]:
    """加载对话 JSON 文件"""
    path = Path(filepath)
    if not path.exists():
        print(f"❌ 文件不存在: {filepath}")
        sys.exit(1)
    with open(path, "r", encoding="utf-8") as f:
        data = json.load(f)
    if not isinstance(data, list):
        print("❌ 输入文件应为对话数组")
        sys.exit(1)
    return data


# ── 统计 ────────────────────────────────────────────────

def print_statistics(extracts: list[ConversationExtract]) -> None:
    """打印统计摘要"""
    total = len(extracts)

    # 分类分布
    cat_counter = Counter(e.primary_category.value for e in extracts)

    # 解决率
    resolved_count = sum(1 for e in extracts if e.is_resolved)
    escalated_count = sum(1 for e in extracts if e.has_escalation)

    # 情绪分布
    sentiment_counter = Counter(e.user_sentiment.value for e in extracts)

    # 投诉
    complaint_count = sum(1 for e in extracts if e.has_complaint)

    # 补偿
    compensated_count = sum(1 for e in extracts if e.compensation_offered is not None)

    # 跟进
    follow_up_count = sum(1 for e in extracts if e.requires_follow_up)

    # 多诉求
    multi_issue_count = sum(1 for e in extracts if len(e.user_issues) > 1)

    print("\n" + "=" * 60)
    print("📊  提取统计摘要")
    print("=" * 60)
    print(f"\n总对话数: {total}")
    print(f"解决率: {resolved_count}/{total} ({resolved_count / total:.1%})")
    print(f"升级/转人工: {escalated_count} 条")
    print(f"含投诉: {complaint_count} 条")
    print(f"含补偿: {compensated_count} 条")
    print(f"需跟进: {follow_up_count} 条")
    print(f"多诉求: {multi_issue_count} 条")

    print("\n── 问题分类分布 ──")
    for category, count in cat_counter.most_common():
        bar = "█" * int(count / total * 40)
        print(f"  {category:　<12s}  {count:>2d}  {bar}")

    print("\n── 情绪分布 ──")
    for sentiment, count in sentiment_counter.most_common():
        bar = "█" * int(count / total * 40)
        print(f"  {sentiment:　<8s}  {count:>2d}  {bar}")

    print("=" * 60 + "\n")


# ── 抽检 ────────────────────────────────────────────────

def print_sample(extracts: list[ConversationExtract], conversations: list[dict], n: int) -> None:
    """随机抽检 n 条，打印详情供人工比对"""
    indices = random.sample(range(len(extracts)), min(n, len(extracts)))
    print("\n" + "=" * 60)
    print(f"🔍  随机抽检 {n} 条 — 人工验证")
    print("=" * 60)

    for idx in indices:
        extract = extracts[idx]
        conv = conversations[idx]
        user_messages = [t["content"] for t in conv["turns"] if t["role"] == "user"]

        print(f"\n{'─' * 50}")
        print(f"📝 [{extract.conversation_id}] {extract.primary_category.value}")
        print(f"   渠道: {extract.channel.value} | 客服: {extract.agent} | 轮次: {extract.turn_count}")
        print(f"   用户首句: {user_messages[0][:80]}...")
        print(f"   情绪: {extract.user_sentiment.value} "
              f"({extract.sentiment_start.value} → {extract.sentiment_end.value})")
        print(f"   解决: {'✅ 是' if extract.is_resolved else '❌ 否'} ({extract.resolution_type.value})")
        if extract.resolution_summary:
            print(f"   结果: {extract.resolution_summary}")
        if len(extract.user_issues) > 1:
            print(f"   多诉求 ({len(extract.user_issues)}个):")
            for issue in extract.user_issues:
                print(f"     - [{issue.category.value}] {issue.summary}")
        else:
            print(f"   诉求: {extract.user_issues[0].summary if extract.user_issues else 'N/A'}")
        print(f"   投诉: {'是' if extract.has_complaint else '否'} | "
              f"升级: {'是' if extract.has_escalation else '否'}")
        if extract.compensation_offered:
            print(f"   补偿: {extract.compensation_offered}")
        if extract.requires_follow_up:
            print(f"   跟进: {extract.follow_up_detail}")
    print("\n" + "=" * 60 + "\n")


# ── 主函数 ──────────────────────────────────────────────

def main():
    parser = argparse.ArgumentParser(
        description="客服对话结构化信息提取工具",
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    parser.add_argument(
        "--input", "-i",
        default="data/conversations.json",
        help="输入对话 JSON 文件路径 (默认: data/conversations.json)",
    )
    parser.add_argument(
        "--output", "-o",
        default="data/structured_output.json",
        help="输出 JSON 文件路径 (默认: data/structured_output.json)",
    )
    parser.add_argument(
        "--llm",
        action="store_true",
        help="使用 LLM 模式（需配置 .env 中的 API 密钥）",
    )
    parser.add_argument(
        "--sample", "-s",
        type=int,
        default=0,
        help="随机抽检 N 条打印详情 (默认: 0, 不抽检)",
    )
    parser.add_argument(
        "--no-stats",
        action="store_true",
        help="不打印统计摘要",
    )

    args = parser.parse_args()

    # 1. 加载数据
    print(f"📂 加载对话数据: {args.input}")
    conversations = load_conversations(args.input)
    print(f"   共 {len(conversations)} 条对话")

    # 2. 选择提取器
    if args.llm:
        print("🤖 使用 LLM 模式提取...")
        try:
            extractor: BaseExtractor = LLMExtractor()
        except ValueError as e:
            print(f"❌ LLM 初始化失败: {e}")
            print("   → 回退到 Mock 模式")
            extractor = MockExtractor()
    else:
        print("🧩 使用 Mock 模式提取...")
        extractor = MockExtractor()

    # 3. 逐条提取
    extracts: list[ConversationExtract] = []
    total = len(conversations)
    for i, conv in enumerate(conversations):
        conv_id = conv.get("id", f"#{i}")
        try:
            result = extractor.extract(conv)
            extracts.append(result)
            # 打印进度（Mock 模式因为是本地规则，打印可能刷屏，仅在 LLM 模式下逐条打印）
            if args.llm:
                print(f"   [{i+1}/{total}] {conv_id} 提取完成 — {result.primary_category.value}")
            else:
                print(f"   [{i+1}/{total}] {conv_id} — {result.primary_category.value} | "
                      f"{'✅' if result.is_resolved else '❌'} | {result.user_sentiment.value}")
        except Exception as e:
            print(f"   [{i+1}/{total}] {conv_id} ⚠️ 提取出错: {e}")
            # 继续处理其他对话

    print(f"\n✅ 成功提取 {len(extracts)}/{total} 条")

    # 4. 输出结构化 JSON
    output_path = Path(args.output)
    output_path.parent.mkdir(parents=True, exist_ok=True)
    with open(output_path, "w", encoding="utf-8") as f:
        json.dump(
            [e.model_dump() for e in extracts],
            f,
            ensure_ascii=False,
            indent=2,
        )
    print(f"💾 结果已保存到: {args.output}")

    # 5. 统计摘要
    if not args.no_stats:
        print_statistics(extracts)

    # 6. 抽检
    if args.sample > 0:
        print_sample(extracts, conversations, args.sample)


if __name__ == "__main__":
    main()
