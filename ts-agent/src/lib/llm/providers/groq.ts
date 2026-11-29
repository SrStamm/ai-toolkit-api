// Groq provider — OpenAI-compatible, no response_format support
import { OpenAICompatibleProvider } from "./openai-compatible";
import { logger } from "../../logger";

const log = logger.child("llm:groq");

export class GroqProvider extends OpenAICompatibleProvider {
  constructor(
    baseUrl: string,
    apiKey: string,
    model: string,
    temperature: number,
    maxTokens?: number,
  ) {
    super(baseUrl, apiKey, model, temperature, maxTokens, {
      providerName: "groq",
      log,
      buildExtraPayload: () => ({
        // Explicitly disable tool calling — Groq/Llama activates it by default
        tools: [],
        tool_choice: "none",
      }),
      buildExtraStartFields: () => ({}),
      formatError: (status, body) => `Groq API failed: ${status} — ${body}`,
    });
  }
}
