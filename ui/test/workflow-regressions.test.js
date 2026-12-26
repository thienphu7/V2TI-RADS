import assert from "node:assert/strict";
import { after, test } from "node:test";
import { fileURLToPath } from "node:url";
import { Window } from "happy-dom";
import { act, createElement } from "react";
import { createServer } from "vite";

const window = new Window({ url: "http://localhost/", width: 375, height: 812 });
const { document } = window;
Object.assign(globalThis, {
  window, document, location: window.location, localStorage: window.localStorage,
  IS_REACT_ACT_ENVIRONMENT: true,
});

const vite = await createServer({
  root: fileURLToPath(new URL("../", import.meta.url)),
  server: { middlewareMode: true, hmr: false, watch: null },
});
after(async () => {
  await vite.close();
  await window.close();
});
const { createRoot } = await import("react-dom/client");
const { default: App } = await vite.ssrLoadModule("/src/App.jsx");

const template = { id: "nodule", name: "Mẫu kiểm thử", builtin: true };
const patient = { id: "patient-1", pid: 24010501, full_name: "Bệnh nhân kiểm thử", gender: "female", date_of_birth: "1982-04-03" };
const responses = {
  "/auth/session": { user: { username: "test", full_name: "Người dùng kiểm thử" }, consent_pending: false },
  "/deployment": { demo: false },
  "/templates": [template],
  "/forms": [{ id: "tirads-acr-2017", ready: true }],
  "/asr/engines": { active: "accurate", engines: [{ mode: "accurate", state: "ready" }] },
  "/field-definitions": { layout: { sections: [] }, fields: {} },
  "/consents/voice": { status: { voice_profile: "denied" } },
  "/voice-profiles": [],
  "/reports": [],
  "/patient-directory": { can_list: false, can_register: false },
  "/patients/lookup": patient,
  "/patients/patient-1/reports": [],
};

async function show(t, hash, handleRequest) {
  t.mock.method(globalThis, "fetch", async (url, options) => {
    const path = new URL(url, location.origin).pathname.slice("/api/v1".length);
    const response = handleRequest(path, options.method);
    if (response) return response;
    assert.ok(Object.hasOwn(responses, path), `Unexpected request: ${options.method} ${path}`);
    return Response.json(responses[path]);
  });
  location.hash = hash;
  const host = document.createElement("div");
  document.body.append(host);
  const root = createRoot(host);
  t.after(async () => {
    await act(() => root.unmount());
    host.remove();
  });
  await act(() => root.render(createElement(App)));
}

function element(selector) {
  const match = document.querySelector(selector);
  assert.ok(match, `Missing element: ${selector}`);
  return match;
}

async function click(selector) {
  await act(() => { element(selector).click(); });
}

const reminders = [
  { code: "DIAGNOSIS_MISSING", field: "section.diagnosis", severity: "info", done: false, message: "Thiếu chẩn đoán" },
  { code: "DEFAULTS_UNCONFIRMED", field: "defaults", severity: "info", done: false, message: "Còn mặc định" },
  { code: "SUGGESTIONS_UNCONFIRMED", field: "suggestions", severity: "info", done: false, message: "Còn đề xuất" },
];
const sections = [
  { key: "diagnosis", title: "Chẩn đoán", lines: [] },
  { key: "technique", title: "Kỹ thuật", lines: [{ indent: 0, spans: [
    { status: "default", text: "Mặc định", default_key: "technique" },
  ] }] },
  { key: "description", title: "Mô tả", lines: [{ indent: 0, spans: [
    { status: "suggested", text: "Đề xuất", field: "gland.parenchyma" },
  ] }] },
  { key: "conclusion", title: "Kết luận", lines: [] },
];

test("report reminders open the report pane on a phone and highlight their targets", async (t) => {
  const report = {
    id: "case-1", patient, template_id: template.id, form_id: "tirads-acr-2017",
    status: "draft", nodules: [], fields: {}, transcript: [], checklist: reminders,
    order: { ordered_at: "2026-12-26T00:00:00Z", order_name: "Chỉ định kiểm thử" },
    report: { sections },
  };
  await show(t, "#/cases/case-1", (path) => path === "/reports/case-1" && Response.json(report));

  for (const [index, target] of ["[data-key=diagnosis]", "[data-default=technique]", ".s-suggested"].entries()) {
    await click(".pane-todo");
    const reminder = document.querySelectorAll(".p-reminders .go")[index];
    await act(() => { reminder.click(); });
    assert.equal(element(".pane-switch button:last-child").getAttribute("aria-pressed"), "true", reminders[index].field);
    assert.ok(element(`.wx-doc ${target}`).classList.contains("flash"), reminders[index].field);
  }
});

test("new case cannot be dismissed during creation and can retry a failed request", async (t) => {
  let requests = 0;
  const firstSave = Promise.withResolvers();
  const retry = Promise.withResolvers();
  await show(t, "#/cases", (path, method) => {
    if (path === "/reports/created-case") return Response.json({}, { status: 404 });
    if (path !== "/reports" || method !== "POST") return undefined;
    requests++;
    return requests === 1 ? firstSave.promise : retry.promise;
  });

  await click(".cl-new");
  const dialog = element("dialog[open]");
  const pid = element("dialog input");
  const setValue = Object.getOwnPropertyDescriptor(window.HTMLInputElement.prototype, "value").set;
  await act(() => {
    setValue.call(pid, String(patient.pid));
    pid.dispatchEvent(new window.Event("input", { bubbles: true }));
  });
  await act(() => { pid.dispatchEvent(new window.KeyboardEvent("keydown", { key: "Enter", bubbles: true })); });

  const create = element("dialog .dlg-foot .primary");
  const cancel = element("dialog button[value=cancel]");
  assert.equal(create.disabled, false);
  await act(() => { create.click(); });
  assert.equal(requests, 1);
  assert.equal(create.disabled, true);
  assert.equal(cancel.disabled, true);
  assert.equal(dialog.dispatchEvent(new window.Event("cancel", { cancelable: true })), false);
  assert.equal(dialog.open, true);

  await act(() => { firstSave.resolve(Response.json({ error: { message: "Kiểm thử lỗi lưu" } }, { status: 503 })); });
  assert.ok(dialog.querySelector("[role=alert]"));
  assert.equal(pid.value, String(patient.pid));
  assert.equal(cancel.disabled, false);
  assert.equal(dialog.dispatchEvent(new window.Event("cancel", { cancelable: true })), true);

  await act(() => { create.click(); create.click(); });
  assert.equal(requests, 2, "multiple clicks must share the same in-flight request");
  await act(() => { retry.resolve(Response.json({ id: "created-case" })); });
  assert.equal(location.hash, "#/cases/created-case");
});
