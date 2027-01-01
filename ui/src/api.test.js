import assert from "node:assert/strict";
import { afterEach, test } from "node:test";
import { api } from "./api.js";
import { loadError } from "./loadError.js";

const realFetch = globalThis.fetch;
afterEach(() => { globalThis.fetch = realFetch; });
const answer = (body, status) => { globalThis.fetch = async () => new Response(body, { status }); };

test("a successful answer cut off halfway is a failure, told as a lost connection", async () => {
  answer('{"active": "fast", "engi', 200);
  await assert.rejects(api.engines(), (err) => {
    assert.equal(err.code, "ANSWER_UNREADABLE");
    assert.match(err.message, /Mất kết nối/);
    assert.match(loadError(err), /Không kết nối được máy chủ/);
    return true;
  });
});

test("an answer without content is no failure", async () => {
  answer(null, 204);
  assert.equal(await api.signOut(), null);
});

test("an error answer keeps its status, readable or not", async () => {
  answer("<html>Bad gateway", 502);
  await assert.rejects(api.engines(), { status: 502, code: "HTTP_ERROR", message: "HTTP 502" });
  answer('{"error": {"code": "REPORT_NOT_FOUND", "message": "gone"}}', 404);
  await assert.rejects(api.report("x"), { status: 404, code: "REPORT_NOT_FOUND", message: "gone" });
});
