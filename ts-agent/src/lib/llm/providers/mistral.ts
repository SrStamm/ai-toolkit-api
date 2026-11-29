// Mistral provider
import { configDotenv } from "dotenv";
import { OpenAICompatibleProvider } from "./openai-compatible";
import { logger } from "../../logger";

configDotenv();

const log = logger.child("llm:mistral");

export class MistralProvider extends OpenAICompatibleProvider {
  constructor(
    baseUrl: string,
    apiKey: string,
    model: string,
    temperature: number,
    maxTokens?: number,
  ) {
    super(baseUrl, apiKey, model, temperature, maxTokens, {
      providerName: "mistral",
      log,
      buildExtraPayload: () =>
        baseUrl.includes("mistral")
          ? { response_format: { type: "json_object" } }
          : {},
      buildExtraStartFields: () => ({
        json_mode: baseUrl.includes("mistral"),
      }),
      formatError: (status) => `LLM client failed: ${status}`,
    });
  }
}
