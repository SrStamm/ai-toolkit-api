import { registerLoggedTool } from "./register_logged_tool";
import { httpClient } from "../lib/rag-client";
import { z } from "zod";

registerLoggedTool(
  "list_documents",
  "Lista los documentos disponibles en la base de conocimiento.",
  z.object({
    domain: z.string().optional(),
  }),
  async (input, _deps, signal, { log, startTime }) => {
    const result = await httpClient.listSources(input.domain, signal);

    if (result.metadata.documents.length === 0) {
      log.info("execute_no_documents", {
        duration_ms: Date.now() - startTime,
      });
      return {
        ok: true,
        output: "No hay documentos en la base de conocimiento",
        metadata: { documents: [], count: 0 },
      };
    }

    log.info("execute_completed", {
      duration_ms: Date.now() - startTime,
      document_count: result.metadata?.count ?? 0,
    });

    return {
      ok: true,
      output: result.output,
      metadata: {
        documents: result.metadata.documents,
        count: result.metadata.count,
      },
    };
  },
  {
    start: (input) => ({ domain: input.domain }),
  },
);
