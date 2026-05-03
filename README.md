# Magicpin AI Challenge: Vera 2.0

## Approach
This implementation replaces the rule-based approach of the existing Vera assistant with an LLM-powered engine using **Gemini 1.5 Pro**. It features a FastAPI server acting as the stateful conversation engine. 

- **Context Ingestion:** The bot ingests the four contexts (Category, Merchant, Trigger, Customer) and maintains them in an in-memory dictionary.
- **Proactive Nudges:** At each `/v1/tick`, the bot examines available triggers and generates tailored, high-conversion initial messages using Gemini. Prompt engineering ensures constraints like specificity, single CTAs, and tone matching are met.
- **Conversational Handling:** The `/v1/reply` endpoint maintains a rolling history. Hard-coded short circuits are used to prevent Auto-Reply Hell and to elegantly handle Hostile merchants. Otherwise, Gemini processes the context to continue the conversation or pivot to an action sequence.

## Tradeoffs
- **In-Memory Store:** The current state is held in memory, which wouldn't scale beyond a single instance or survive restarts. In a production environment, this would be replaced with Redis.
- **LLM Latency vs Timeout:** The 30s timeout restriction forced a compromise. By using Gemini directly rather than a complex agent loop or retrieval-augmented generation (RAG) over long documents, the bot guarantees sub-30s responses.

## Future Improvements
- **RAG for Digest Items:** Embedding the `patient_content_library` and `digest` items into a vector database to fetch precisely relevant articles.
- **Vector DB for Conversation History:** Using vector similarity to recall preferences the merchant might have expressed days or weeks ago outside the current 24h window.
