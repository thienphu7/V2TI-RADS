// Saving what an enrollment reading proposes: nothing may be lost silently.
// Run with `npm test` (node --test, no extra dependency).
import assert from "node:assert/strict";
import { test } from "node:test";
import { saveProposals } from "./saveProposals.js";

const LEFT = { field_key: "nodule.lobe", value: "left", heard: "từ trái", status: "proposed" };
const RIGHT = { field_key: "nodule.lobe", value: "right", heard: "thuy phải", status: "proposed" };

function apiError(code) {
  const err = new Error(code);
  err.code = code;
  return err;
}

/** A fake local backend: profiles by id; `fail` scripts errors for the next add calls. */
function backend({ profiles = {}, fail = [], createFails = false } = {}) {
  let next = 1;
  const calls = [];
  const api = {
    async createVoiceProfile(name) {
      calls.push("create");
      if (createFails) throw new TypeError("Failed to fetch");
      const id = `p${next++}`;
      profiles[id] = { id, name, variants: [] };
      return profiles[id];
    },
    async addVoiceVariant(id, body) {
      calls.push(`add ${body.heard}`);
      const scripted = fail.shift();
      if (scripted) throw scripted;
      const profile = profiles[id];
      if (!profile) throw apiError("VOICE_PROFILE_NOT_FOUND");
      if (!profile.variants.some((v) => v.heard === body.heard && v.value === body.value)) {
        profile.variants.push({ id: `v${profile.variants.length + 1}`, ...body });
      }
      return { ...profile, variants: [...profile.variants] };
    },
  };
  return { api, profiles, calls };
}

function store(initial = "") {
  let id = initial;
  return { getProfileId: () => id, setProfileId: (v) => { id = v; }, current: () => id };
}

const deps = (api, s) => ({ api, getProfileId: s.getProfileId, setProfileId: s.setProfileId, profileName: "Hồ sơ giọng" });

test("every proposal is saved into a new profile on the first reading", async () => {
  const { api, profiles } = backend();
  const s = store();
  const { learned, failed } = await saveProposals([LEFT, RIGHT], deps(api, s));
  assert.equal(learned.length, 2);
  assert.deepEqual(failed, []);
  assert.equal(profiles[s.current()].variants.length, 2);
});

test("a variant the backend refuses is skipped, not reported as a failure", async () => {
  const { api } = backend({ fail: [apiError("VOICE_VARIANT_REJECTED")] });
  const { learned, failed } = await saveProposals([LEFT, RIGHT], deps(api, store()));
  assert.deepEqual(learned.map((v) => v.heard), ["thuy phải"]);
  assert.deepEqual(failed, []);
});

test("a profile the backend no longer has is made again and nothing is lost", async () => {
  const { api, profiles } = backend(); // database reset: the stored id is unknown
  const s = store("gone");
  const { learned, failed } = await saveProposals([LEFT, RIGHT], deps(api, s));
  assert.equal(learned.length, 2);
  assert.deepEqual(failed, []);
  assert.notEqual(s.current(), "gone");
  assert.equal(profiles[s.current()].variants.length, 2);
});

test("a profile changed meanwhile (another tab) is retried once", async () => {
  const { api } = backend({ fail: [apiError("VOICE_PROFILE_CHANGED")] });
  const { learned, failed } = await saveProposals([LEFT], deps(api, store()));
  assert.equal(learned.length, 1);
  assert.deepEqual(failed, []);
});

test("a network failure is reported and can be saved again without a new reading", async () => {
  const { api, profiles } = backend({ fail: [new TypeError("Failed to fetch")] });
  const s = store();
  const first = await saveProposals([LEFT, RIGHT], deps(api, s));
  assert.deepEqual(first.failed.map((p) => p.heard), ["từ trái"]);
  assert.equal(first.learned.length, 1);
  const again = await saveProposals(first.failed, deps(api, s));
  assert.deepEqual(again.failed, []);
  assert.equal(profiles[s.current()].variants.length, 2);
});

test("when no profile can be made every proposal is reported, none lost", async () => {
  const { api } = backend({ createFails: true });
  const { learned, failed } = await saveProposals([LEFT, RIGHT], deps(api, store()));
  assert.deepEqual(learned, []);
  assert.equal(failed.length, 2);
});

test("a reading with nothing proposed makes no profile", async () => {
  const { api, calls } = backend();
  const { learned, failed } = await saveProposals([], deps(api, store()));
  assert.deepEqual([learned, failed, calls], [[], [], []]);
});
