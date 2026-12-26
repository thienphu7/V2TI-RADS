// Text helpers of the landing page's intro film and system list (kept out of the JSX so they are tested).

/** The systems in use, by name: "TI-RADS · Lung-RADS"; past `max` the rest are counted, so the line stays short. */
export function systemNames(systems, max = 3) {
  const names = systems.filter((s) => s.live).map((s) => s.name);
  const rest = names.length - max;
  return names.slice(0, max).join(" · ") + (rest > 0 ? ` và ${rest} hệ khác` : "");
}

/** Accessible name of the film, with its length read the Vietnamese way ("1 phút 2 giây", "58 giây"). */
export function filmLabel(duration) {
  const total = Math.round(duration);
  const minutes = Math.floor(total / 60);
  const seconds = total % 60;
  const length = minutes ? `${minutes} phút${seconds ? ` ${seconds} giây` : ""}` : `${seconds} giây`;
  return `Video giới thiệu, ví dụ với TI-RADS và Lung-RADS, ${length}, có lời đọc tiếng Việt`;
}
