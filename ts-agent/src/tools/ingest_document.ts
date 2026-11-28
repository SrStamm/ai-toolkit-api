import { registerLoggedTool } from "./register_logged_tool";
import { httpClient } from "../lib/rag-client";
import { z } from "zod";

registerLoggedTool(
  "ingest_document",
  "Ingest a document from a URL into the knowledge base. " +
    "Dispatches an async job and returns a job_id the frontend can poll for progress.",
  z.object({
    url: z.string().url(),
    domain: z.string(),
    topic: z.string(),
  }),
  async (input, _deps, signal, { log, startTime }) => {
    const result = await httpClient.ingest(
      {
        url: input.url,
        source: input.url,
        domain: input.domain,
        topic: input.topic,
      },
      signal,
    );

    log.info("execute_completed", {
      job_id: result.job_id,
      duration_ms: Date.now() - startTime,
    });

    return {
      ok: true,
      complete: true,
      output: `Ingestion job queued. Job ID: ${result.job_id}`,
      metadata: { job_id: result.job_id, status: result.status },
    };
  },
  {
    start: (input) => ({ url: input.url, domain: input.domain }),
    error: (input) => ({ url: input.url }),
  },
);
