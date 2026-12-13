"""TEMPLATE/ACTION độc lập, không LLM và không tự thực hiện thao tác của bệnh nhân."""
from src.modules.assistant.executors.registry import execute
from src.modules.assistant.executors.types import ExecutorResult

__all__ = ['execute', 'ExecutorResult']
