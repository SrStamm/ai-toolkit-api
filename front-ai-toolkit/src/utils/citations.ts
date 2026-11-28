export interface DoneEventMetadata {
  job_id?: string;
  citations?: string[];
}

export function citationsFromDoneEvent(data: Record<string, unknown>): string[] {
  const metadata = data.metadata as DoneEventMetadata | undefined;
  return metadata?.citations ?? [];
}
