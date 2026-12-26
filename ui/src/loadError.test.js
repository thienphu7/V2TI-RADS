import assert from "node:assert/strict";
import test from "node:test";
import { loadError } from "./loadError.js";

test("a load failure is told in Vietnamese: missing case, server unreachable, anything else", () => {
  assert.match(loadError({ status: 404, message: "Report x not found" }), /Không tìm thấy ca/);
  assert.match(loadError(new TypeError("Failed to fetch")), /Không kết nối được máy chủ/);
  assert.match(loadError({ status: 502, message: "HTTP 502" }), /Không kết nối được máy chủ/);
  assert.equal(loadError({ status: 422, message: "Mẫu không hợp lệ" }), "Mẫu không hợp lệ");
});
