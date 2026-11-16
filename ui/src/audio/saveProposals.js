// Save what an enrollment reading proposes into the physician's voice profile; nothing is lost
// silently. Kept apart from the component so it can be tested without a browser (npm test).

/** The profile to save into; made on first use (or again when `fresh`). Null when it cannot be made now. */
async function ensureProfile({ api, getProfileId, setProfileId, profileName }, fresh = false) {
  if (!fresh && getProfileId()) return getProfileId();
  try {
    const created = await api.createVoiceProfile(profileName);
    setProfileId(created.id);
    return created.id;
  } catch {
    return null;
  }
}

/**
 * A variant the backend refuses (already known, unsafe) is skipped. A profile the backend no
 * longer has (database reset, other server) is made again once; a profile changed meanwhile
 * (another tab) is retried once. Whatever still fails is returned in `failed` so the result can
 * say so and save it again without a new reading. `profile` is the last saved profile, if any.
 */
export async function saveProposals(proposed, deps) {
  const learned = [];
  const failed = [];
  let profile = null;
  if (!proposed.length) return { learned, failed, profile };
  let id = await ensureProfile(deps);
  let remade = false;
  for (const p of proposed) {
    const body = { field_key: p.field_key, value: p.value, heard: p.heard };
    let saved = null;
    let rejected = false;
    for (let attempt = 0; attempt < 2 && id && !saved; attempt += 1) {
      try {
        saved = await deps.api.addVoiceVariant(id, body);
      } catch (err) {
        if (err.code === "VOICE_VARIANT_REJECTED") { rejected = true; break; }
        if (err.code === "VOICE_PROFILE_NOT_FOUND" && !remade) {
          remade = true;
          id = await ensureProfile(deps, true);
        } else if (err.code !== "VOICE_PROFILE_CHANGED") break;
      }
    }
    if (saved) {
      profile = saved;
      const variant = saved.variants.find((v) => v.field_key === p.field_key && v.value === p.value && v.heard === p.heard);
      if (variant) learned.push(variant);
    } else if (!rejected) {
      failed.push(p);
    }
  }
  return { learned, failed, profile };
}
