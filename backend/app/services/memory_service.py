import json
import uuid
from typing import Any

from google import genai
from google.genai import types
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.models.conversation import MemoryEmbedding

_client = genai.Client(api_key=settings.GEMINI_API_KEY)


async def embed_text(text: str) -> list[float]:
    resp = await _client.aio.models.embed_content(
        model=settings.GEMINI_EMBEDDING_MODEL,
        contents=text,
        config=types.EmbedContentConfig(output_dimensionality=1536),
    )
    return list(resp.embeddings[0].values)


class MemoryService:
    def __init__(self, db: AsyncSession, user_id: uuid.UUID) -> None:
        self.db = db
        self.user_id = user_id

    async def search_memories(self, query: str, limit: int = 5) -> list[MemoryEmbedding]:
        query_vec = await embed_text(query)
        stmt = (
            select(MemoryEmbedding)
            .where(
                MemoryEmbedding.user_id == self.user_id,
                MemoryEmbedding.embedding.is_not(None),
            )
            .order_by(MemoryEmbedding.embedding.cosine_distance(query_vec))
            .limit(limit)
        )
        result = await self.db.execute(stmt)
        return list(result.scalars().all())

    async def save_memory(self, content: str, metadata: dict[str, Any] | None = None) -> MemoryEmbedding:
        vec = await embed_text(content)
        mem = MemoryEmbedding(
            user_id=self.user_id,
            content=content,
            embedding=vec,
            metadata_=metadata or {},
        )
        self.db.add(mem)
        await self.db.flush()
        return mem

    async def extract_and_store_preferences(self, user_message: str, assistant_reply: str) -> list[str]:
        prompt = (
            "Extract any durable scheduling preferences, working hours, default meeting durations, "
            "timezone habits, or recurring contacts stated by the user in this exchange. "
            "Return ONLY a JSON array of short factual strings (e.g. "
            '["Never book meetings before 10:00 AM", "Default meeting duration is 30 minutes"]). '
            "If none were stated, return [].\n\n"
            f"User: {user_message}\nAssistant: {assistant_reply}"
        )
        try:
            resp = await _client.aio.models.generate_content(
                model=settings.GEMINI_CHAT_MODEL,
                contents=prompt,
                config=types.GenerateContentConfig(
                    response_mime_type="application/json",
                    temperature=0.0,
                ),
            )
            facts = json.loads(resp.text or "[]")
            if not isinstance(facts, list):
                return []
            saved: list[str] = []
            for fact in facts:
                if isinstance(fact, str) and fact.strip():
                    clean = fact.strip()
                    await self.save_memory(clean, metadata={"source": "chat_extraction"})
                    saved.append(clean)
            return saved
        except Exception:
            return []