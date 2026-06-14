from abc import ABC, abstractmethod

from schemas import ConversationExtract


class BaseExtractor(ABC):
    """提取器抽象基类"""

    @abstractmethod
    def extract(self, conversation: dict) -> ConversationExtract:
        """从单条对话中提取结构化信息"""
        ...
