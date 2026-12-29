import { postLinkReaction } from "./client";

const accepted = { alert_id: "a", assignment_id: "b", assignment_status: "acknowledged", alert_status: "acknowledged" };

function json(status: number, body: unknown): Response {
  return new Response(JSON.stringify(body), { status, headers: { "Content-Type": "application/json" } });
}

/** fetch, который отвечает по очереди; ошибка в очереди — обрыв связи. Возвращает отправленные ключи. */
function stubFetch(...answers: (Response | Error)[]): string[] {
  const keys: string[] = [];
  vi.stubGlobal("fetch", (_url: string, init: RequestInit) => {
    keys.push(new Headers(init.headers).get("Idempotency-Key") ?? "");
    const answer = answers.shift();
    return answer instanceof Response ? Promise.resolve(answer) : Promise.reject(answer ?? new Error("нет ответа"));
  });
  return keys;
}

describe("postLinkReaction", () => {
  afterEach(() => vi.unstubAllGlobals());

  it("повтор после обрыва связи уходит с тем же ключом и получает next_token", async () => {
    const keys = stubFetch(new TypeError("Failed to fetch"), json(200, { ...accepted, next_token: "next" }));
    await expect(postLinkReaction("t-lost", "acknowledged")).rejects.toThrow();
    const result = await postLinkReaction("t-lost", "acknowledged");
    expect(result).toMatchObject({ kind: "ok", data: { next_token: "next" } });
    expect(keys[0]).toMatch(/^[0-9a-f]{32}$/);
    expect(keys[1]).toBe(keys[0]);
  });

  it("5xx и «запрос ещё выполняется» сохраняют ключ", async () => {
    const busy = { code: "request_in_progress", message: "ещё выполняется" };
    const keys = stubFetch(json(502, {}), json(409, busy), json(200, accepted));
    for (let attempt = 0; attempt < 3; attempt += 1) {
      await postLinkReaction("t-busy", "acknowledged");
    }
    expect(new Set(keys).size).toBe(1);
  });

  it("обрыв посреди тела ответа сохраняет ключ", async () => {
    const broken = new ReadableStream({ start: (controller) => controller.error(new TypeError("network error")) });
    const keys = stubFetch(new Response(broken, { status: 200 }), json(200, accepted));
    await expect(postLinkReaction("t-body", "acknowledged")).rejects.toThrow();
    await postLinkReaction("t-body", "acknowledged");
    expect(keys[1]).toBe(keys[0]);
  });

  it("после окончательного ответа и для другой реакции ключ новый", async () => {
    const conflict = { code: "concurrent_update", message: "попробуйте ещё раз" };
    const keys = stubFetch(json(409, conflict), json(200, accepted), json(410, {}));
    await postLinkReaction("t-new", "acknowledged");
    await postLinkReaction("t-new", "acknowledged");
    await postLinkReaction("t-new", "rejected");
    expect(new Set(keys).size).toBe(3);
  });
});
