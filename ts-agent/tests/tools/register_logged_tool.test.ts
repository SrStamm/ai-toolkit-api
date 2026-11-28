import { vi, describe, it, expect, beforeEach } from "vitest";
import { z } from "zod";

vi.mock("../../src/lib/logger", () => {
  const log = {
    debug: vi.fn(),
    info: vi.fn(),
    warn: vi.fn(),
    error: vi.fn(),
    child: vi.fn(() => log),
  };
  return { logger: log };
});

import { logger } from "../../src/lib/logger";
import { registerLoggedTool } from "../../src/tools/register_logged_tool";
import { getTool } from "../../src/tools/registry";
import type { DependencyContainer } from "../../src/types/tools";

const deps = {} as DependencyContainer;

describe("registerLoggedTool", () => {
  beforeEach(() => {
    vi.clearAllMocks();
  });

  it("registers the tool with its schema and no dependencies", () => {
    const schema = z.object({ value: z.string() });

    registerLoggedTool(
      "logged_registration",
      "Registration contract",
      schema,
      async () => ({ ok: true, output: "", metadata: {} }),
    );

    const tool = getTool("logged_registration");
    expect(tool).toBeDefined();
    expect(tool!.name).toBe("logged_registration");
    expect(tool!.description).toBe("Registration contract");
    expect(tool!.schema).toBe(schema);
    expect(tool!.dependencies).toEqual([]);
    expect(logger.child).toHaveBeenCalledWith("tool:logged_registration");
  });

  it("logs per-tool start fields and shares the child logger and start time", async () => {
    registerLoggedTool(
      "logged_success",
      "Success contract",
      z.object({ value: z.string() }),
      async (input, _deps, signal, { log, startTime }) => {
        expect(signal).toBeUndefined();
        log.info("execute_completed", {
          duration_ms: Date.now() - startTime,
          value: input.value,
        });
        return { ok: true, output: input.value, metadata: {} };
      },
      { start: (input) => ({ value: input.value }) },
    );

    const result = await getTool("logged_success")!.execute({ value: "v" }, deps);

    expect(result).toEqual({ ok: true, output: "v", metadata: {} });
    expect(logger.debug).toHaveBeenCalledWith("execute_start", { value: "v" });
    expect(logger.info).toHaveBeenCalledWith("execute_completed", {
      duration_ms: expect.any(Number),
      value: "v",
    });
    expect(logger.error).not.toHaveBeenCalled();
  });

  it("logs per-tool error fields and rethrows the same error instance", async () => {
    const failure = new Error("boom");

    registerLoggedTool(
      "logged_failure",
      "Failure contract",
      z.object({ value: z.string() }),
      async () => {
        throw failure;
      },
      { error: (input) => ({ value: input.value }) },
    );

    await expect(
      getTool("logged_failure")!.execute({ value: "v" }, deps),
    ).rejects.toBe(failure);

    expect(logger.error).toHaveBeenCalledWith("execute_failed", {
      value: "v",
      duration_ms: expect.any(Number),
      error: "boom",
    });
  });

  it("rethrows non-Error values and stringifies them in the failure log", async () => {
    registerLoggedTool(
      "logged_string_failure",
      "Non-Error failure contract",
      z.object({}),
      async () => {
        throw "plain failure";
      },
    );

    await expect(getTool("logged_string_failure")!.execute({}, deps)).rejects.toBe(
      "plain failure",
    );

    expect(logger.error).toHaveBeenCalledWith("execute_failed", {
      duration_ms: expect.any(Number),
      error: "plain failure",
    });
  });
});
