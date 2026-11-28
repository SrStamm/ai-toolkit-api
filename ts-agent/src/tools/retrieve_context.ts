import { registerLoggedTool } from "./register_logged_tool";
import { httpClient } from "../lib/rag-client";
import { z } from "zod";

registerLoggedTool(
  "retrieve_context",
  "Busca contexto relevante en la base de conocimiento",
  z.object({
    query: z.string(),
    top_k: z.number().optional(),
    domain: z.string().optional(),
    topic: z.string().optional(),
  }),
  async (input, _deps, signal, { log, startTime }) => {
    const results = await httpClient.search(
      input.query,
      {
        topK: input.top_k,
        domain: input.domain ?? "",
        topic: input.topic,
      },
      signal,
    );

    if (!results || !results.context || !results.citations?.length) {
      log.info("execute_no_results", {
        duration_ms: Date.now() - startTime,
      });
      return {
        ok: true,
        output:
          "No se encontró contexto relevante en la base de conocimientos para esta consulta.",
        metadata: { citations: [] },
      };
    }

    log.info("execute_completed", {
      duration_ms: Date.now() - startTime,
      context_len: results.context?.length,
      citation_count: results.citations?.length ?? 0,
    });

    return {
      ok: true,
      output: results.context,
      metadata: { citations: results.citations },
    };
  },
  {
    start: (input) => ({
      query_preview: input.query.slice(0, 80),
      top_k: input.top_k,
      domain: input.domain,
    }),
  },
);
