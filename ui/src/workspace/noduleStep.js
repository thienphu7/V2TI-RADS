// Which finding tab "next/previous nodule" (voice command) moves to. Nodule tabs are `n<id>`.
// From a tab that is not a nodule, next goes to the first nodule and previous to the last.
// Returns the target tab, or null when there is no nodule in that direction.
export function stepNoduleTab(tabs, currentTab, step) {
  const nods = tabs.filter((t) => /^n\d+$/.test(t.id));
  const i = nods.findIndex((t) => t.id === currentTab);
  return (i < 0 ? nods[step > 0 ? 0 : nods.length - 1] : nods[i + step]) ?? null;
}
