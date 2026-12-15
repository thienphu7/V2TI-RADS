import assert from "node:assert/strict";
import { test } from "node:test";
import { CHAPTER_MARKS, chapters } from "./timeline.mjs";

test("chapters are placed on the final timeline, to a tenth of a second", () => {
  const timeline = { toNew: (t) => t * 2.004, duration: 120.04 };
  assert.deepEqual(chapters(timeline, [["Đọc kết quả", 15], ["Xem lại", 24], ["Xác nhận và in", 39]]), {
    duration: 120,
    chapters: [{ title: "Đọc kết quả", start: 30.1 }, { title: "Xem lại", start: 48.1 }, { title: "Xác nhận và in", start: 78.2 }],
  });
});

test("the film has its three steps as chapters, in order", () => {
  assert.deepEqual(CHAPTER_MARKS.map(([title]) => title), ["Đọc kết quả", "Xem lại", "Xác nhận và in"]);
  assert.ok(CHAPTER_MARKS.every(([, at], i) => i === 0 || at > CHAPTER_MARKS[i - 1][1]));
});
