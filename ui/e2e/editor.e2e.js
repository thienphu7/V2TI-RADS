// The section editor: basic formatting, its keys, and what must not happen by itself.
import { NODULE, expect, openCase, test } from "./app.js";

const box = (page) => page.getByRole("textbox", { name: "Nội dung KẾT LUẬN" });
const tool = (page, name) => page.getByRole("toolbar", { name: "Định dạng" }).getByRole("button", { name, exact: true });
const section = (view, key = "conclusion") => view.report.sections.find((s) => s.key === key);
const spans = async (api, key) => section(await api.view(), key).lines.map((l) => l.spans.map((s) => [s.text, ...(s.marks || [])]));

/** A case whose conclusion is `text`, with its editor open. */
async function edit(page, text) {
  const api = await openCase(page);
  await api.type(NODULE);
  await api.read();
  if (text !== undefined) await api.section("conclusion", text);
  await page.reload();
  await page.locator(".sec-conclusion").getByRole("button", { name: "Sửa" }).click();
  await expect(box(page)).toBeFocused();
  await page.waitForTimeout(250); // for 200 ms after the focus, ProseMirror undoes a jump to the start of the text
  return api;
}
const save = async (page) => { await box(page).press("Control+Enter"); await expect(box(page)).toHaveCount(0); };
const saved = (api, expected) => expect.poll(() => spans(api)).toEqual(expected);

test("bold, italic and underline by button and by key", async ({ signedIn: page }) => {
  const api = await edit(page, "");
  await tool(page, "Đậm").click();
  await expect(tool(page, "Đậm")).toHaveAttribute("aria-pressed", "true");
  await page.keyboard.type("Nhân");
  await page.keyboard.press("Control+b");
  await expect(tool(page, "Đậm")).toHaveAttribute("aria-pressed", "false");
  await page.keyboard.type(" giáp ");
  await page.keyboard.press("Control+i");
  await page.keyboard.press("Control+u");
  await page.keyboard.type("phải");
  await save(page);
  await saved(api, [[["Nhân", "bold"], [" giáp "], ["phải", "italic", "underline"]]]);
  await expect(page.locator(".sec-conclusion strong")).toHaveText("Nhân");
});

for (const text of ["", "Nhân giáp\nThùy phải"]) {
  test(`text typed over everything keeps the formatting just set (${text ? "two lines" : "empty"})`, async ({ signedIn: page }) => {
    const api = await edit(page, text);
    await page.keyboard.press("Control+a");
    await page.keyboard.press("Control+b");
    await page.keyboard.type("mới");
    await save(page);
    await saved(api, [[["mới", "bold"]]]);
  });
}

test("undo, redo and clear formatting", async ({ signedIn: page }) => {
  const api = await edit(page, "Nhân giáp");
  await expect(tool(page, "Hoàn tác")).toBeDisabled();
  await page.keyboard.press("Control+a");
  await tool(page, "Gạch chân").click();
  await expect(box(page).locator("u")).toHaveText("Nhân giáp");
  await page.keyboard.press("Control+z");
  await expect(box(page).locator("u")).toHaveCount(0);
  await expect(box(page)).toHaveText("Nhân giáp"); // undo stops at the text as it was opened
  await page.keyboard.press("Control+y");
  await expect(box(page).locator("u")).toHaveText("Nhân giáp");
  await tool(page, "Hoàn tác").click();
  await tool(page, "Làm lại").click();
  await page.keyboard.press("Control+a");
  await page.keyboard.press("Control+b");
  await tool(page, "Xóa định dạng").click();
  await expect(box(page).locator("u, strong")).toHaveCount(0);
  await page.keyboard.press("End");
  await page.keyboard.type(" phải");
  await save(page);
  await saved(api, [[["Nhân giáp phải"]]]);
});

for (const how of ["Lưu", "Control+Enter"]) {
  test(`opening a section and saving it unchanged edits nothing (${how})`, async ({ signedIn: page }) => {
    const api = await edit(page);
    const { version } = await api.view();
    if (how === "Lưu") await page.getByRole("button", { name: "Lưu", exact: true }).click();
    else await box(page).press(how);
    await expect(box(page)).toHaveCount(0);
    await page.waitForTimeout(300);
    const view = await api.view();
    expect([view.version, section(view).edited]).toEqual([version, false]);
  });
}

test("Esc leaves the section as it was", async ({ signedIn: page }) => {
  const api = await edit(page, "Nhân giáp");
  await page.keyboard.type("bỏ ");
  await page.keyboard.press("Escape");
  await expect(box(page)).toHaveCount(0);
  await expect(page.locator(".sec-conclusion")).toContainText("Nhân giáp");
  expect(await spans(api)).toEqual([[["Nhân giáp"]]]);
});

test("the indent of the generated description is kept when it is edited", async ({ signedIn: page }) => {
  const api = await openCase(page);
  await api.type(NODULE);
  const before = section(await api.read(), "description").lines.map((l) => l.indent);
  await page.reload();
  // a right click on a line opens the editor on that line
  await page.locator(".sec-description .line", { hasText: "- Eo tuyến:" }).click({ button: "right", position: { x: 5, y: 8 } });
  const text = page.getByRole("textbox", { name: "Nội dung MÔ TẢ" });
  await expect(text).toBeFocused();
  expect(await page.evaluate(() => getSelection().toString())).toBe("- Eo tuyến:");
  await page.keyboard.type("- Eo giáp:");
  await text.press("Control+Enter");
  await expect(text).toHaveCount(0);
  await expect.poll(async () => section(await api.view(), "description").edited).toBe(true);
  const after = section(await api.view(), "description").lines;
  expect(after.map((l) => l.indent)).toEqual(before);
  expect(after.some((l) => l.spans[0].text === "- Eo giáp:")).toBe(true);
});

test("a formatted technique opens the full editor on a right click, a plain one the small box", async ({ signedIn: page }) => {
  const api = await openCase(page);
  const technique = page.locator(".sec-technique .line").first();
  await technique.click({ button: "right" });
  await expect(page.locator(".ctx-quick textarea")).toBeFocused();
  await page.keyboard.press("Escape");
  await api.section("technique", "", [{ spans: [{ text: "Đầu dò", marks: ["bold"] }] }]);
  await page.reload();
  await technique.click({ button: "right" });
  await expect(page.getByRole("textbox", { name: "Nội dung KỸ THUẬT" }).locator("strong")).toHaveText("Đầu dò");
});

test("the diagnosis has no formatting tools", async ({ signedIn: page }) => {
  await openCase(page);
  await page.locator(".sec-diagnosis").getByRole("button", { name: "Sửa" }).click();
  await expect(page.locator(".section.editing textarea")).toBeFocused();
  await expect(page.getByRole("toolbar", { name: "Định dạng" })).toHaveCount(0);
});

test("the tools work from the keyboard", async ({ signedIn: page }) => {
  await edit(page, "Nhân giáp");
  await page.keyboard.press("Control+a");
  await tool(page, "Nghiêng").focus();
  await page.keyboard.press("Enter");
  await expect(box(page).locator("em")).toHaveText("Nhân giáp");
  await expect(tool(page, "Nghiêng")).toHaveAttribute("title", /Ctrl\+I/);
});

// Unikey rewrites a letter with Backspace and the finished one; an input method composes it in place
const unikey = async (page, keys) => {
  for (const [erase, text] of keys) {
    for (let i = 0; i < erase; i += 1) await page.keyboard.press("Backspace");
    await page.keyboard.insertText(text);
  }
};
const TELEX = [[0, "d"], [1, "đ"], [0, "a"], [0, "a"], [2, "â"], [1, "ậ"], [0, "m"]]; // dd aa j m

test("Vietnamese typed the way Unikey does stays bold from the first letter", async ({ signedIn: page }) => {
  const api = await edit(page, "");
  await page.keyboard.press("Control+b");
  await unikey(page, TELEX);
  await page.keyboard.press("Control+b");
  await page.keyboard.type(" nhạt ");
  await page.keyboard.press("Control+b");
  await unikey(page, TELEX);
  await save(page);
  await saved(api, [[["đậm", "bold"], [" nhạt "], ["đậm", "bold"]]]);
});

test("Vietnamese composed by an input method stays bold, and Enter inside it does not save", async ({ signedIn: page }) => {
  const api = await edit(page, "");
  const cdp = await page.context().newCDPSession(page);
  await page.keyboard.press("Control+b");
  for (const text of ["d", "đ", "đa", "đâ", "đậ", "đậm"]) {
    await cdp.send("Input.imeSetComposition", { text, selectionStart: text.length, selectionEnd: text.length });
  }
  await cdp.send("Input.insertText", { text: "đậm" });
  await expect(box(page).locator("strong")).toHaveText("đậm");
  await save(page);
  await saved(api, [[["đậm", "bold"]]]);
});

test("the editor can be tried again when it did not load", async ({ signedIn: page }) => {
  let broken = true;
  await page.route(/\/assets\/RichText-.*\.js/, (route) => (broken ? route.abort() : route.continue()));
  await openCase(page);
  await page.locator(".sec-conclusion").getByRole("button", { name: "Sửa" }).click();
  await expect(page.getByText("Không tải được trình soạn thảo")).toBeVisible();
  broken = false;
  await page.getByRole("button", { name: "Thử lại" }).click();
  await expect(box(page)).toBeFocused();
});

const lines = async (api) => section(await api.view()).lines.map((l) => [l.indent, l.marker ?? "", l.spans.map((s) => s.text).join("")]);

test("lists typed with the keyboard: levels, a way out, and numbers that follow", async ({ signedIn: page }) => {
  const api = await edit(page, "");
  await tool(page, "Danh sách số").click();
  await expect(tool(page, "Danh sách số")).toHaveAttribute("aria-pressed", "true");
  await page.keyboard.type("Một");
  await page.keyboard.press("Enter");
  await page.keyboard.press("Tab");
  await tool(page, "Danh sách dấu chấm").click();
  await page.keyboard.type("chi tiết");
  await page.keyboard.press("Enter");
  await page.keyboard.press("Shift+Tab");
  await page.keyboard.press("Control+Shift+7");
  await page.keyboard.type("Hai");
  await page.keyboard.press("Enter");
  await page.keyboard.press("Enter"); // an empty item ends the list
  await page.keyboard.type("Hết");
  await expect(box(page).locator("p").nth(2)).toHaveAttribute("data-marker", "2.");
  await save(page);
  await expect.poll(() => lines(api)).toEqual([[0, "1.", "Một"], [1, "•", "chi tiết"], [0, "2.", "Hai"], [0, "", "Hết"]]);
});

test("bold stays on through the list button, Tab and Enter", async ({ signedIn: page }) => {
  const api = await edit(page, "");
  await page.keyboard.press("Control+b");
  await tool(page, "Danh sách dấu chấm").click();
  await unikey(page, TELEX);
  await page.keyboard.press("Enter");
  await page.keyboard.press("Tab");
  await unikey(page, TELEX);
  await save(page);
  await saved(api, [[["đậm", "bold"]], [["đậm", "bold"]]]);
  expect((await lines(api)).map(([indent, marker]) => [indent, marker])).toEqual([[0, "•"], [1, "•"]]);
});

test("Vietnamese composed at the start of a list line goes into that line", async ({ signedIn: page }) => {
  const api = await edit(page, "");
  await tool(page, "Danh sách số").click();
  const cdp = await page.context().newCDPSession(page);
  for (const word of ["đặc", "nhân"]) {
    for (let i = 1; i <= word.length; i += 1) await cdp.send("Input.imeSetComposition", { text: word.slice(0, i), selectionStart: i, selectionEnd: i });
    await cdp.send("Input.insertText", { text: word });
    if (word === "đặc") await page.keyboard.press("Enter");
  }
  await save(page);
  await expect.poll(() => lines(api)).toEqual([[0, "1.", "đặc"], [0, "2.", "nhân"]]);
});

test("several lines become a list and back; indent stops at its limits; Backspace takes the marker first", async ({ signedIn: page }) => {
  const api = await edit(page, "Một\nHai");
  await expect(tool(page, "Giảm thụt lề")).toBeDisabled();
  await page.keyboard.press("Control+a");
  await tool(page, "Danh sách số").click();
  await expect(box(page).locator("[data-list=number]")).toHaveCount(2);
  await tool(page, "Danh sách số").click();
  await expect(box(page).locator("[data-list]")).toHaveCount(0);
  await tool(page, "Danh sách dấu chấm").click();
  for (let i = 0; i < 4; i += 1) await tool(page, "Tăng thụt lề").click();
  await expect(tool(page, "Tăng thụt lề")).toBeDisabled();
  await page.keyboard.press("Control+Home");
  await page.keyboard.press("Backspace");
  await page.keyboard.press("Backspace");
  await save(page);
  await expect.poll(() => lines(api)).toEqual([[3, "", "Một"], [4, "•", "Hai"]]);
});

test("Tab outside a list moves on to the next control", async ({ signedIn: page }) => {
  await edit(page, "Nhân giáp");
  await page.keyboard.press("Tab");
  await expect(box(page)).not.toBeFocused();
});

/** Pastes into the editor as the browser would, and returns what the editor then holds. */
const paste = (page, data) => box(page).evaluate((el, types) => {
  const clipboardData = new DataTransfer();
  Object.entries(types).forEach(([type, text]) => clipboardData.setData(type, text));
  el.dispatchEvent(new ClipboardEvent("paste", { clipboardData, bubbles: true, cancelable: true }));
}, data);

test("pasted from Word or a page: only the formatting this editor has", async ({ signedIn: page }) => {
  const api = await edit(page, "");
  await paste(page, { "text/plain": "x", "text/html": `<h1 style="color:red">Kết quả</h1><ol><li><b>Một</b></li><li>Hai</li></ol><table><tr><td>Eo</td><td>3 mm</td></tr></table><img src="x" onerror="window.hacked=1">` });
  await expect(box(page).locator("h1, table, img, [style*=color]")).toHaveCount(0);
  await save(page);
  await saved(api, [[["Kết quả"]], [["Một", "bold"]], [["Hai"]], [["Eo 3 mm"]]]);
  expect((await lines(api)).map(([, marker]) => marker)).toEqual(["", "1.", "2.", ""]);
  expect(await page.evaluate(() => window.hacked)).toBeUndefined();
});

test("a list pasted into an empty line is a list from its first line", async ({ signedIn: page }) => {
  const api = await edit(page, "");
  await paste(page, { "text/html": "<ul><li>Một</li><li>Hai</li></ul>" });
  await save(page);
  await expect.poll(() => lines(api)).toEqual([[0, "•", "Một"], [0, "•", "Hai"]]);
});

test("pasted into a sentence, and as plain text with empty lines", async ({ signedIn: page }) => {
  const api = await edit(page, "Nhân giáp");
  await page.keyboard.press("End");
  await paste(page, { "text/html": "<p> <i>thùy phải</i></p>" });
  await page.keyboard.press("Enter");
  await paste(page, { "text/plain": "a\n\n  b" });
  await save(page);
  await expect.poll(async () => (await lines(api)).map(([, , text]) => text)).toEqual(["Nhân giápthùy phải", "a", "", "  b"]);
});

test("copied lines carry their numbers", async ({ signedIn: page }) => {
  await edit(page, "Một\nHai\nBa");
  await page.keyboard.press("Control+a");
  await tool(page, "Danh sách số").click();
  await page.keyboard.press("Control+Home");
  await page.keyboard.press("ArrowDown");
  await page.keyboard.press("Home");
  await page.keyboard.press("Control+Shift+End");
  const copied = await box(page).evaluate((el) => {
    const clipboardData = new DataTransfer();
    el.dispatchEvent(new ClipboardEvent("copy", { clipboardData, bubbles: true, cancelable: true }));
    return clipboardData.getData("text/plain");
  });
  expect(copied).toBe("2. Hai\n3. Ba");
});
