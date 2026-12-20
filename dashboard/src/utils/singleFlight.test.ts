import { describe, expect, it } from "vitest";
import { createSingleFlight } from "./singleFlight";

describe("createSingleFlight", () => {
  it("skips a refresh while the previous request is still in flight", async () => {
    let calls = 0;
    let resolveRequest!: (value: number) => void;
    const refresh = createSingleFlight(
      () => {
        calls += 1;
        if (calls > 1) return Promise.resolve(43);
        return new Promise<number>((resolve) => {
          resolveRequest = resolve;
        });
      },
    );

    const first = refresh();
    await Promise.resolve();
    await expect(refresh()).resolves.toBeUndefined();
    expect(calls).toBe(1);

    resolveRequest(42);
    await expect(first).resolves.toBe(42);
    await expect(refresh()).resolves.toBe(43);
    expect(calls).toBe(2);
  });
});
