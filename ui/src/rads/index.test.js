import assert from "node:assert/strict";
import { readFileSync, readdirSync } from "node:fs";
import { join } from "node:path";
import test from "node:test";
import { fileURLToPath } from "node:url";
import {
  DEFAULT_RADS, RADS_SYSTEMS, formOf, lesionLevel, levelTone, liveSystems, radsOf, rowLevel, switchSystem, switchTemplate, systemToMoveTo, templatesEditable, templatesOf, versionOf,
} from "./index.js";

test("without an answer from the server only TI-RADS can be used, and it is the default", () => {
  assert.deepEqual(RADS_SYSTEMS.filter((s) => s.live).map((s) => s.id), [DEFAULT_RADS]);
  assert.equal(DEFAULT_RADS, "tirads");
});

test("a report without a system is TI-RADS", () => {
  assert.equal(radsOf({ id: 1 }).id, "tirads");
  assert.equal(radsOf(undefined).id, "tirads");
  assert.equal(radsOf({ form_id: "unknown" }).id, "tirads");
});

test("a known id or report system is found", () => {
  assert.equal(radsOf("pirads").name, "PI-RADS");
  assert.equal(radsOf({ form_id: "lungrads-2022" }).name, "Lung-RADS");
  assert.equal(radsOf({ form_id: "tirads-acr-2017" }).id, "tirads");
});

test("a report's form id is the backend form pack id, not the short system id", () => {
  // Reports store data/forms/<form_id> (ADR 0012): one id per standard version.
  assert.deepEqual(radsOf("tirads").forms, ["tirads-acr-2017"]);
  assert.deepEqual(radsOf("lungrads").forms, ["lungrads-2022", "lungrads-2026"]);
  assert.equal(radsOf({ form_id: "lungrads" }).id, DEFAULT_RADS);
  const forms = RADS_SYSTEMS.flatMap((s) => s.forms);
  assert.equal(new Set(forms).size, forms.length);
});

test("every system says what it is", () => {
  for (const s of RADS_SYSTEMS) {
    for (const key of ["id", "name", "standard", "version", "modality", "exam", "scores", "example"]) {
      assert.ok(s[key], `${s.id} has ${key}`);
    }
  }
});

test("every category of a pack has a colour, and every form of a system its pack", () => {
  const forms = fileURLToPath(new URL("../../../data/forms/", import.meta.url));
  for (const system of RADS_SYSTEMS.filter((s) => !["tirads", "lungrads"].includes(s.id))) {
    for (const form of system.forms) {
      const text = readFileSync(join(forms, form, "ontology.yaml"), "utf8");
      const codes = [...text.slice(text.indexOf("\n  categories:")).matchAll(/code: "?([\w-]+)/g)].map((m) => m[1]);
      assert.ok(codes.length >= 5, form);
      for (const code of codes) assert.match(system.tones[code] ?? "", /^[0-5]$/, `${form} ${code}`);
    }
  }
});

test("a 4 of a history row is named and coloured by its own form", () => {
  const of = (form_id, category = "4") => rowLevel({ form_id, category });
  assert.deepEqual(of("pirads-2-1"), { text: "4", system: "pirads", tone: "4" });
  assert.deepEqual(of("orads-us-2022"), { text: "4", system: "orads", tone: "4" });
  assert.deepEqual(of("birads-mg-2025"), { text: "4", system: "birads", tone: "4" });
  // 4B is the highest colour in Lung-RADS and not in BI-RADS
  assert.equal(of("lungrads-2022", "4B").tone, "5");
  assert.equal(of("birads-us-2025", "4B").tone, "4");
  assert.deepEqual(of("lirads-ctmr-2018", "LR-M"), { text: "LR-M", system: "lirads", tone: "5" });
  // a row of a server from before forms can only be Lung-RADS
  assert.deepEqual(rowLevel({ category: "4B" }), { text: "4B", system: "lungrads", tone: "5" });
});

test("the order name of a breast case follows the template: ultrasound or mammography", () => {
  const templates = [{ id: "us", form_id: "birads-us-2025" }, { id: "mg", form_id: "birads-mg-2025" }];
  const form = switchSystem({ rads: "tirads", template: null, order_name: "" }, "birads", templates);
  assert.deepEqual([form.template, form.order_name], ["us", "Siêu âm tuyến vú"]);
  assert.equal(switchTemplate(form, "mg", templates).order_name, "Chụp nhũ ảnh");
});

test("a new case is opened with the system's form and only its templates", () => {
  const tirads = radsOf("tirads");
  assert.equal(formOf(tirads), "tirads-acr-2017");
  assert.equal(formOf(radsOf("pirads")), "pirads-2-1");
  const templates = [
    { id: "nodule", form_id: "tirads-acr-2017" },
    { id: "lung", form_id: "lungrads-2022" },
    { id: "old" }, // a template from before forms is TI-RADS
  ];
  assert.deepEqual(templatesOf(templates, tirads).map((t) => t.id), ["nodule", "old"]);
  assert.deepEqual(templatesOf(templates, radsOf("lungrads")).map((t) => t.id), ["lung"]);
});

test("a new case gets the version the server offers, and the one its template belongs to", () => {
  const lung = (...ids) => liveSystems(ids.map((id) => ({ id, ready: true }))).find((s) => s.id === "lungrads");
  assert.equal(formOf(lung("lungrads-2022")), "lungrads-2022");
  assert.equal(formOf(lung("lungrads-2026")), "lungrads-2026");
  // both offered: the server's order, unless the physician picked a template of the other version
  assert.equal(formOf(lung("lungrads-2026", "lungrads-2022")), "lungrads-2026");
  assert.equal(formOf(lung("lungrads-2022", "lungrads-2026"), { id: "x", form_id: "lungrads-2026" }), "lungrads-2026");
  // a TI-RADS template from before forms names none
  assert.equal(formOf(radsOf("tirads"), { id: "old" }), "tirads-acr-2017");
});

test("a version text follows the form of the report, or the form offered", () => {
  assert.equal(versionOf({ form_id: "lungrads-2022" }), "v2022");
  assert.equal(versionOf({ form_id: "lungrads-2026" }), "v2026");
  assert.equal(versionOf({ form_id: "tirads-acr-2017" }), "2017");
  assert.equal(versionOf({}), "2017");
  const shown = (...ids) => liveSystems(ids.map((id) => ({ id, ready: true }))).find((s) => s.id === "lungrads").version;
  assert.equal(shown("lungrads-2026"), "v2026");
  assert.equal(shown("tirads-acr-2017"), "v2022"); // not offered: the version in use so far
});

const live = (forms) => liveSystems(forms).filter((s) => s.live).map((s) => s.id);

test("a system is live when one of its forms is ready on the server", () => {
  assert.deepEqual(live([
    { id: "tirads-acr-2017", ready: true, default: true },
    { id: "lungrads-2022", ready: true },
  ]), ["tirads", "lungrads"]);
  // listed but not ready (no field definitions or layout yet): not offered
  assert.deepEqual(live([{ id: "tirads-acr-2017", ready: true }, { id: "lungrads-2022", ready: false }]), ["tirads"]);
  // a form the server does not offer is not live, even TI-RADS
  assert.deepEqual(live([{ id: "lungrads-2022", ready: true }]), ["lungrads"]);
  // an unknown form id makes no system live
  assert.deepEqual(live([{ id: "tirads-acr-2017", ready: true }, { id: "pirads-2.1", ready: true }]), ["tirads"]);
});

test("no usable /forms answer falls back to TI-RADS only", () => {
  assert.deepEqual(live(null), ["tirads"]);
  assert.deepEqual(live(undefined), ["tirads"]);
  assert.deepEqual(live({ error: "x" }), ["tirads"]);
  // a server from before `ready` existed: only TI-RADS is known to work
  assert.deepEqual(live([{ id: "tirads-acr-2017" }, { id: "lungrads-2022" }]), ["tirads"]);
});

test("liveness keeps every system and its texts, and does not change the shared list", () => {
  const systems = liveSystems([{ id: "lungrads-2022", ready: true }]);
  assert.deepEqual(systems.map((s) => s.id), RADS_SYSTEMS.map((s) => s.id));
  assert.equal(radsOf("lungrads").live, false);
  assert.equal(radsOf("tirads").live, true);
});

test("Lung-RADS has its own order name and diagnosis hint; TI-RADS keeps its texts", () => {
  assert.equal(radsOf("tirads").order, "Siêu âm tuyến giáp và hạch vùng cổ");
  assert.equal(radsOf("tirads").diagnosis, "VD: Theo dõi bướu nhân tuyến giáp");
  assert.equal(radsOf("lungrads").order, "CT liều thấp sàng lọc ung thư phổi");
  assert.ok(radsOf("lungrads").diagnosis.startsWith("VD: "));
});

test("a list row shows the Lung-RADS category with S, else the highest TI-RADS level", () => {
  assert.deepEqual(rowLevel({ category: "4A", s: true, highest_tr: null }), { text: "4A S", system: "lungrads", tone: "4" });
  assert.deepEqual(rowLevel({ category: "2", s: false }), { text: "2", system: "lungrads", tone: "2" });
  assert.deepEqual(rowLevel({ category: null, s: null, highest_tr: "TR4" }), { text: "TR4", system: "tirads", tone: "4" });
  assert.equal(rowLevel({ highest_tr: null }), null);
  assert.equal(rowLevel({ category: null, s: null, highest_tr: null }), null);
});

test("level tones: TI-RADS by its number, Lung-RADS by suspicion", () => {
  assert.equal(levelTone("TR1"), "1");
  assert.equal(levelTone("TR5"), "5");
  assert.deepEqual(["0", "1", "2", "3", "4A", "4B", "4X"].map(levelTone), ["0", "1", "2", "3", "4", "5", "5"]);
  assert.equal(levelTone(null), "0");
});

test("changing the system picks its first template and its order name, keeping what was typed", () => {
  const templates = [
    { id: "nodule", form_id: "tirads-acr-2017" }, { id: "diffuse", form_id: "tirads-acr-2017" },
    { id: "lungrads-nodule", form_id: "lungrads-2022" },
  ];
  const form = { rads: "tirads", template: "diffuse", order_name: radsOf("tirads").order, diagnosis: "", exam_type: "Ngoại trú" };
  const lung = switchSystem(form, "lungrads", templates);
  assert.equal(lung.rads, "lungrads");
  assert.equal(lung.template, "lungrads-nodule");
  assert.equal(lung.order_name, "CT liều thấp sàng lọc ung thư phổi");
  assert.equal(lung.exam_type, "Ngoại trú");
  // back to TI-RADS: its first template, its order name
  const back = switchSystem(lung, "tirads", templates);
  assert.equal(back.template, "nodule");
  assert.equal(back.order_name, "Siêu âm tuyến giáp và hạch vùng cổ");
  // an order name the physician typed stays
  const typed = switchSystem({ ...form, order_name: "CT ngực liều thấp" }, "lungrads", templates);
  assert.equal(typed.order_name, "CT ngực liều thấp");
  // a system without templates: no template rather than one of another form
  assert.equal(switchSystem(form, "lungrads", templates.slice(0, 2)).template, null);
});

test("the template sent is one of the chosen system's templates", () => {
  const templates = [{ id: "nodule", form_id: "tirads-acr-2017" }, { id: "lungrads-nodule", form_id: "lungrads-2022" }];
  assert.equal(switchSystem({ rads: "tirads", template: "nodule", order_name: "" }, "tirads", templates).template, "nodule");
  assert.equal(switchSystem({ rads: "tirads", template: "gone", order_name: "" }, "tirads", templates).template, "nodule");
});

test("templates of every system with reports can be edited in the app", () => {
  assert.equal(templatesEditable({ form_id: "tirads-acr-2017" }), true);
  assert.equal(templatesEditable({}), true); // a report from before forms is TI-RADS
  assert.equal(templatesEditable({ form_id: "lungrads-2022" }), true);
  assert.equal(templatesEditable({ form_id: "lungrads-2026" }), true);
});

test("a Lung-RADS template is saved with the reworded sentences only, never the pack's own wording", () => {
  const defs = { default_phrases: { heart: "trong giới hạn bình thường", bones: "trong giới hạn bình thường" } };
  const body = radsOf("lungrads").template.toSave({
    form_id: "lungrads-2026", blocks: [{ type: "heart", label: " " }, { type: "bones", label: "Xương" }],
    phrases: { heart: "bóng tim không to", bones: " ", category_version: "dựa trên Lung-RADS phiên bản 2026" },
  }, defs);
  assert.deepEqual(body.phrases, { heart: "bóng tim không to" });
  assert.deepEqual(body.blocks.map((b) => b.label), [null, "Xương"]);
});

test("the new-case dialog leaves its system alone until the server has said which systems are live", () => {
  const both = liveSystems([{ id: "tirads-acr-2017", ready: true }, { id: "lungrads-2022", ready: true }]);
  const tiradsOnly = liveSystems([{ id: "tirads-acr-2017", ready: true }]);
  assert.equal(systemToMoveTo("lungrads", null), null); // not answered yet
  assert.equal(systemToMoveTo("lungrads", both), null); // offered: stays
  assert.equal(systemToMoveTo("lungrads", tiradsOnly), "tirads"); // not offered: the first live one
});

test("the level of a lesion comes from the system that scored it", () => {
  assert.deepEqual(lesionLevel({ assessment: { tr_level: "TR4", tr_status: "partial" } }), { tr: "TR4", provisional: true, label: "TR4" });
  assert.deepEqual(lesionLevel({ lungrads: { category: "4A" }, assessment: { tr_status: "not_scored" } }),
    { tr: "4A", provisional: false, label: "Lung-RADS 4A" });
  // a lung nodule without a category yet is not a TI-RADS one
  assert.deepEqual(lesionLevel({ lungrads: { category: null } }), { tr: null, provisional: false, label: null });
});

test("a code two systems share takes the colour of the system asked for", () => {
  assert.equal(levelTone("4A"), "4");
  assert.equal(levelTone("4A", { tones: { "4A": "3" } }), "3");
});

test("only ui/src/rads names a system in code; shared screens ask it", () => {
  const src = fileURLToPath(new URL("..", import.meta.url));
  const named = /\blungrads\b|["'`](tirads|lungrads|pirads|birads|lirads|orads)["'`]|-acr-2017|lungrads-20/;
  const files = readdirSync(src, { recursive: true }).map((f) => f.replaceAll("\\", "/"))
    .filter((f) => /\.jsx?$/.test(f) && !f.endsWith(".test.js") && !f.startsWith("rads/"));
  assert.ok(files.length > 20);
  const code = (f) => readFileSync(join(src, f), "utf8").split("\n").filter((l) => !/^\s*(\/\/|\*|\/\*)/.test(l)).join("\n");
  assert.deepEqual(files.filter((f) => named.test(code(f))), []);
});

test("a history row takes its system from its form, also when the code is one Lung-RADS has", () => {
  assert.equal(rowLevel({ form_id: "lungrads-2026", category: "3" }).system, "lungrads");
  // a TI-RADS study has no category: its highest level is shown
  assert.equal(rowLevel({ form_id: "tirads-acr-2017", category: null, highest_tr: "TR3" }).system, "tirads");
});

test("another template changes the order name only where the forms of the system differ", () => {
  const templates = [{ id: "nodule", form_id: "tirads-acr-2017" }, { id: "diffuse", form_id: "tirads-acr-2017" }];
  const form = { rads: "tirads", template: "nodule", order_name: radsOf("tirads").order };
  assert.deepEqual(switchTemplate(form, "diffuse", templates), { ...form, template: "diffuse" });
  assert.equal(switchTemplate({ ...form, order_name: "Siêu âm cổ" }, "diffuse", templates).order_name, "Siêu âm cổ");
});
