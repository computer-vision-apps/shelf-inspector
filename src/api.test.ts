import { describe, expect, it } from "vitest";
import { request, RequestError, waitForInspection } from "./api";
import { json, report, stubFetch } from "./test/fixtures";

describe("request", () => {
  it("sends JSON and returns the parsed body", async () => {
    const fetch = stubFetch((url) => url === "/x" ? json({ ok: true }) : undefined);
    await expect(request("/x", "POST", { a: 1 })).resolves.toEqual({ ok: true });
    const init = fetch.mock.calls[0]?.[1];
    expect(init?.method).toBe("POST");
    expect(init?.body).toBe('{"a":1}');
  });

  it("returns undefined for 204 responses", async () => {
    stubFetch(() => json(null, 204));
    await expect(request("/x")).resolves.toBeUndefined();
  });

  it("throws the server's error code, or a generic code when the body is not JSON", async () => {
    stubFetch((url) => url === "/a" ? json({ code: "review-conflict" }, 409) : undefined,
      () => new Response("<html>", { status: 500 }));
    await expect(request("/a")).rejects.toEqual(new RequestError("review-conflict"));
    await expect(request("/b")).rejects.toEqual(new RequestError("request"));
  });
});

describe("waitForInspection", () => {
  it("polls until the inspection leaves the pending state", async () => {
    let calls = 0;
    stubFetch(() => {
      calls += 1;
      return json(calls < 2 ? { status: "pending" } : report());
    });
    const result = await waitForInspection("abc", new AbortController().signal);
    expect(result.status).toBe("ready");
    expect(calls).toBe(2);
  });

  it("stops when the caller aborts", async () => {
    stubFetch(() => json({ status: "pending" }));
    const controller = new AbortController();
    controller.abort();
    await expect(waitForInspection("abc", controller.signal)).rejects.toThrow();
  });
});
