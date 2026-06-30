from __future__ import annotations

import re
from dataclasses import dataclass


@dataclass(frozen=True)
class TextChunk:
    index: int
    content: str
    token_count: int
    metadata: dict


def estimate_token_count(text: str) -> int:
    latin = re.findall(r"[a-zA-Z0-9_]+", text)
    chinese = re.findall(r"[\u4e00-\u9fff]", text)
    return len(latin) + len(chinese)


def clean_text(text: str) -> str:
    text = text.replace("\u3000", " ")
    text = re.sub(r"[ \t\r\f\v]+", " ", text)
    text = re.sub(r"\n{3,}", "\n\n", text)
    return text.strip()


def split_sentences(text: str) -> list[str]:
    cleaned = clean_text(text)
    if not cleaned:
        return []
    parts = re.split(r"(?<=[。！？!?；;])\s*|\n+", cleaned)
    return [part.strip() for part in parts if part and part.strip()]


def chunk_text(
    text: str,
    *,
    target_tokens: int = 420,
    overlap_tokens: int = 70,
) -> list[TextChunk]:
    sentences = split_sentences(text)
    if not sentences:
        return []

    chunks: list[TextChunk] = []
    current: list[str] = []
    current_tokens = 0

    def flush() -> None:
        nonlocal current, current_tokens
        if not current:
            return
        content = clean_text(" ".join(current))
        chunks.append(
            TextChunk(
                index=len(chunks),
                content=content,
                token_count=estimate_token_count(content),
                metadata={"sentence_count": len(current)},
            )
        )
        if overlap_tokens <= 0:
            current = []
            current_tokens = 0
            return
        overlap: list[str] = []
        overlap_total = 0
        for sentence in reversed(current):
            sentence_tokens = estimate_token_count(sentence)
            if overlap and overlap_total + sentence_tokens > overlap_tokens:
                break
            overlap.insert(0, sentence)
            overlap_total += sentence_tokens
        current = overlap
        current_tokens = overlap_total

    for sentence in sentences:
        sentence_tokens = estimate_token_count(sentence)
        if current and current_tokens + sentence_tokens > target_tokens:
            flush()
        if sentence_tokens > target_tokens:
            words = sentence
            step = max(1, target_tokens - overlap_tokens)
            for start in range(0, len(words), step):
                piece = words[start : start + target_tokens]
                if piece.strip():
                    if current:
                        flush()
                    chunks.append(
                        TextChunk(
                            index=len(chunks),
                            content=piece.strip(),
                            token_count=estimate_token_count(piece),
                            metadata={"sentence_count": 1, "split_long_sentence": True},
                        )
                    )
            current = []
            current_tokens = 0
        else:
            current.append(sentence)
            current_tokens += sentence_tokens
    flush()
    return [TextChunk(index=i, content=item.content, token_count=item.token_count, metadata=item.metadata) for i, item in enumerate(chunks)]
