# 📚 Chunking Strategies Reference

This document explains the chunking decisions made in this skill, based on current (2026) industry best practices.

## 🎯 Why Chunk?

LLMs have context limits. Even when they don't, large prompts:
- Cost more (token-based pricing)
- Are slower
- Suffer from "lost in the middle" attention degradation

## 📐 Optimal Chunk Sizes (2026 Best Practice)

| Use Case | Tokens | Why |
|----------|--------|-----|
| **RAG retrieval** | 512-1024 | Best retrieval accuracy |
| **Summarization (map)** | 800-1500 | Balance context + cost |
| **Embedding generation** | 256-512 | Match embedding model limits |

We chose **800 tokens** with **100-token overlap** as a balanced default.

## 🧩 Chunking Strategies (in order of preference)

### 1. Markdown Header-Based (Best)
Split on `#`, `##`, `###`. Preserves semantic structure perfectly.
**Used when:** Document has clear markdown structure.

### 2. Sentence-Aware with Overlap (Default)
Split on sentence boundaries, accumulate up to target size.
Add overlap from previous chunk's tail for context continuity.
**Used when:** No markdown structure detected.

### 3. Layout-Aware (Future Enhancement)
Use tools like Docling or Marker to preserve tables, lists, figures.
**Recommended for:** Technical PDFs with complex tables.

### 4. LLM-Driven Semantic Chunking (Advanced)
Have an LLM read the document and decide chunk boundaries.
**Best quality but** most expensive. Worth it for high-value documents.

## 🔄 Map-Reduce Pattern

For documents larger than the context window:

```
[Chunk 1] → [Mini Summary 1] ─┐
[Chunk 2] → [Mini Summary 2] ─┼→ [Combine] → [Final Summary]
[Chunk 3] → [Mini Summary 3] ─┘
```

**Pros:** Handles arbitrarily large documents
**Cons:** May lose cross-section context; costs N+1 API calls

## 🎓 Tokenizer Alignment

Always use the same tokenizer family as your downstream model:
- **Claude / GPT-4:** `cl100k_base` (we use this)
- **Older GPT:** `p50k_base`
- **LLaMA:** SentencePiece-based tokenizers

Mismatched tokenizers cause chunk size estimates to drift by 10-30%.

## ⚖️ Trade-offs

| Decision | Larger Chunks | Smaller Chunks |
|----------|---------------|----------------|
| Context preservation | ✅ Better | ❌ Worse |
| Retrieval precision | ❌ Worse | ✅ Better |
| API cost | ✅ Lower (fewer calls) | ❌ Higher |
| Summary quality | ✅ Often better | Depends |