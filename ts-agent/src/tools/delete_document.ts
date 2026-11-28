import { registerLoggedTool } from "./register_logged_tool";
import { httpClient } from "../lib/rag-client";
import { z } from "zod";

registerLoggedTool(
  "delete_document",
  "Elimina un documento con el source ingresado.",
  z.object({
    source: z.string(),
  }),
  async (input, _deps, signal, { log, startTime }) => {
    const result = await httpClient.deleteDocument(input.source, signal);

    log.info("execute_completed", {
      source: result.source,
      duration_ms: Date.now() - startTime,
    });

    return {
      ok: true,
      output: `Documento ${result.source} eliminado`,
      metadata: { source: result.source },
    };
  },
  {
    start: (input) => ({ source: input.source }),
    error: (input) => ({ source: input.source }),
  },
);
