export interface SseEvent<TData> {
  event: string;
  data: TData;
}

/**
 * Collects SSE blocks emitted by an async stream.
 *
 * A chunk is captured only when it contains both an event name and a data
 * payload, matching the original per-test parsing behavior.
 */
export async function collectSseEvents<TData>(
  chunks: AsyncIterable<string>,
): Promise<SseEvent<TData>[]> {
  const events: SseEvent<TData>[] = [];

  for await (const chunk of chunks) {
    const lines = chunk.split("\n");
    let eventName = "";
    let dataStr = "";

    for (const line of lines) {
      if (line.startsWith("event:")) eventName = line.slice(6).trim();
      if (line.startsWith("data:")) dataStr = line.slice(5).trim();
    }

    if (eventName && dataStr) {
      events.push({ event: eventName, data: JSON.parse(dataStr) as TData });
    }
  }

  return events;
}
