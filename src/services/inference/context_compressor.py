"""Simple context compressor using OpenAI's GPT models.
Can make it Chunk + query-aware compression ("contextual compression")"""

from openai import AsyncOpenAI

class ContextCompressor:
    def __init__(self, client: AsyncOpenAI, model: str = "gpt-4o-mini"):
        self.client = client
        self.model = model

    async def compress(self, context: str) -> str:
        system_msg = (
            "You compress long conversation history. "
            "Preserve all important facts, entities, user preferences, "
            "and decisions that might be relevant to ANY future question. "
            "Keep the summary concise but complete. Do NOT drop details "
            "just because they are not relevant to the current query."
        )
        user_msg = f"Conversation history:\n{context}"

        resp = await self.client.chat.completions.create(
            model=self.model,
            messages=[
                {"role": "system", "content": system_msg},
                {"role": "user", "content": user_msg},
            ],
            temperature=0.0,
            max_tokens=512,
        )
        return resp.choices[0].message.content
