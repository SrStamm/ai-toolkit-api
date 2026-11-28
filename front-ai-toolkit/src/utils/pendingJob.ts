import type { Job, JobSource } from "@/contexts/JobContext";

const DEFAULT_PENDING_MESSAGE = "Iniciando...";

/** Build the pending job passed to JobContext when a backend task is accepted. */
export function createPendingJob(
  id: string,
  source: JobSource,
  message: string = DEFAULT_PENDING_MESSAGE,
): Omit<Job, "createdAt"> {
  return {
    id,
    type: "job",
    source,
    status: "pending",
    progress: 0,
    message,
  };
}
