import { afterEach, describe, expect, it, vi } from "vitest";
import { agentAskStream } from "@/services/agentServices";

interface Deferred<T> {
  promise: Promise<T>;
  resolve: (value: T) => void;
}

const createDeferred = <T>(): Deferred<T> => {
  let resolve: (value: T) => void = () => undefined;
  const promise = new Promise<T>((settle) => {
    resolve = settle;
  });
  return { promise, resolve };
};

afterEach(() => {
  vi.unstubAllEnvs();
  vi.unstubAllGlobals();
});

describe("agentAskStream", () => {
  it("notifies the end of the stream only after SSE events are parsed", async () => {
    const firstRead = createDeferred<ReadableStreamReadResult<Uint8Array>>();
    const secondRead = createDeferred<ReadableStreamReadResult<Uint8Array>>();
    const reader = {
      read: vi
        .fn()
        .mockImplementationOnce(() => firstRead.promise)
        .mockImplementationOnce(() => secondRead.promise),
    };
    const fetchMock = vi.fn().mockResolvedValue({
      ok: true,
      body: { getReader: () => reader },
    });
    vi.stubGlobal("fetch", fetchMock);
    vi.stubEnv("VITE_URL", "https://agent.example");

    const eventParsed = createDeferred<void>();
    const endCalled = createDeferred<void>();
    const order: string[] = [];
    const onEvent = vi.fn(() => {
      order.push("event");
      eventParsed.resolve();
    });
    const onEnd = vi.fn(() => {
      order.push("end");
      endCalled.resolve();
    });

    agentAskStream({ query: "hello" }, {}, onEvent, undefined, onEnd);

    expect(fetchMock).toHaveBeenCalledWith(
      "https://agent.example/agent/agent-loop/stream",
      expect.objectContaining({ method: "POST" }),
    );
    expect(onEnd).not.toHaveBeenCalled();

    firstRead.resolve({
      done: false,
      value: new TextEncoder().encode(
        'event: llm_token\ndata: {"token":"hello"}\n\n',
      ),
    });
    await eventParsed.promise;

    expect(onEvent).toHaveBeenCalledWith("llm_token", { token: "hello" });
    expect(onEnd).not.toHaveBeenCalled();

    secondRead.resolve({ done: true, value: undefined });
    await endCalled.promise;

    expect(onEnd).toHaveBeenCalledTimes(1);
    expect(order).toEqual(["event", "end"]);
  });

  it("parses trailing SSE event block without a trailing blank-line delimiter", async () => {
    const firstRead = createDeferred<ReadableStreamReadResult<Uint8Array>>();
    const secondRead = createDeferred<ReadableStreamReadResult<Uint8Array>>();
    const reader = {
      read: vi
        .fn()
        .mockImplementationOnce(() => firstRead.promise)
        .mockImplementationOnce(() => secondRead.promise),
    };
    const fetchMock = vi.fn().mockResolvedValue({
      ok: true,
      body: { getReader: () => reader },
    });
    vi.stubGlobal("fetch", fetchMock);
    vi.stubEnv("VITE_URL", "https://agent.example");

    const onEvent = vi.fn();
    const onEnd = vi.fn();

    agentAskStream({ query: "hello" }, {}, onEvent, undefined, onEnd);

    firstRead.resolve({
      done: false,
      value: new TextEncoder().encode(
        'event: final_message\ndata: {"message":"done"}',
      ),
    });
    secondRead.resolve({ done: true, value: undefined });

    await vi.waitFor(() => {
      expect(onEnd).toHaveBeenCalledTimes(1);
    });

    expect(onEvent).toHaveBeenCalledWith("final_message", { message: "done" });
    expect(onEnd).toHaveBeenCalledTimes(1);
  });
});
