// Shared OpenAI-compatible chat-completions provider base.
import type { LLMResponse, Message } from "../../../types/llm";
import type { LLMInterface } from "../client";
import type { Logger } from "../../logger";

interface OpenAICompatibleUsage {
  prompt_tokens: number;
  completion_tokens: number;
  total_tokens: number;
}

interface OpenAICompatibleMessage {
  role: string;
  content: string;
}

interface OpenAICompatibleChoice {
  index: number;
  finish_reason: string;
  message: OpenAICompatibleMessage;
}

interface OpenAICompatibleResponse {
  model: string;
  usage: OpenAICompatibleUsage;
  choices: OpenAICompatibleChoice[];
}

export interface OpenAICompatibleProviderConfig {
  providerName: string;
  log: Logger;
  buildExtraPayload: () => Record<string, unknown>;
  buildExtraStartFields: () => Record<string, unknown>;
  formatError: (status: number, body: string) => string;
}

export abstract class OpenAICompatibleProvider implements LLMInterface {
  protected readonly endpoint: string;

  constructor(
    protected readonly baseUrl: string,
    protected readonly apiKey: string,
    protected readonly model: string,
    protected readonly temperature: number,
    protected readonly maxTokens: number | undefined,
    private readonly config: OpenAICompatibleProviderConfig,
  ) {
    this.endpoint = `${this.baseUrl}/chat/completions`;
  }

  async chat(messages: Message[], systemPrompt: string): Promise<LLMResponse> {
    const data = {
      model: this.model,
      messages: [{ role: "system", content: systemPrompt }, ...messages],
      temperature: this.temperature,
      ...(this.maxTokens !== undefined && { max_tokens: this.maxTokens }),
      ...this.config.buildExtraPayload(),
    };

    this.config.log.debug("api_call_start", {
      model: this.model,
      message_count: data.messages.length,
      temperature: this.temperature,
      ...this.config.buildExtraStartFields(),
    });

    const startTime = Date.now();

    const response = await fetch(this.endpoint, {
      method: "POST",
      headers: {
        Authorization: `Bearer ${this.apiKey}`,
        "Content-Type": "application/json",
      },
      body: JSON.stringify(data),
    });

    if (!response.ok) {
      const body = await response.text().catch(() => "");
      this.config.log.error("api_call_failed", {
        status: response.status,
        body_preview: body.slice(0, 200),
        duration_ms: Date.now() - startTime,
      });
      throw new Error(this.config.formatError(response.status, body));
    }

    const raw = (await response.json()) as OpenAICompatibleResponse;

    this.config.log.info("api_call_completed", {
      model: raw.model,
      prompt_tokens: raw.usage.prompt_tokens,
      completion_tokens: raw.usage.completion_tokens,
      total_tokens: raw.usage.total_tokens,
      finish_reason: raw.choices[0]?.finish_reason,
      duration_ms: Date.now() - startTime,
    });

    return {
      content: raw.choices[0].message.content,
      usage: {
        prompt_tokens: raw.usage.prompt_tokens,
        completion_tokens: raw.usage.completion_tokens,
        total_tokens: raw.usage.total_tokens,
      },
      cost: { input_cost: 0, output_cost: 0, total_cost: 0 },
      model: raw.model,
      provider: this.config.providerName,
    };
  }
}
