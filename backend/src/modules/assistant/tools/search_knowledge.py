"""Tool: tra tài liệu đã duyệt (A13) → `knowledge.service.search`."""
from __future__ import annotations

from pydantic import BaseModel, Field

from src.core.security import AuthContext
from src.modules.assistant.schemas import ToolResult


class SearchKnowledgeArgs(BaseModel):
    query: str
    top_k: int = Field(default=5, ge=1, le=10)


class SearchKnowledgeTool:
    name = "search_knowledge"
    description = "Tìm đoạn tài liệu y khoa đã duyệt liên quan tới câu hỏi (hybrid search + rerank)."
    args_schema = SearchKnowledgeArgs

    def run(self, args: SearchKnowledgeArgs, ctx: AuthContext) -> ToolResult:
        from src.modules.knowledge import service as knowledge_service

        evidence = knowledge_service.search(args.query, ctx, top_k=args.top_k)
        return ToolResult(self.name, ok=True, data=len(evidence), evidence=tuple(evidence))
