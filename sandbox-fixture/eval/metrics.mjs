// Confidence-quality metrics. Pure functions. records: [{ label, pred, conf }]
export const AUTO = 0.85;
export const JUDGE_LOW = 0.6;

export function ece(records, bins = 15) {
  const n = records.length;
  const b = Array.from({ length: bins }, () => ({ n: 0, acc: 0, conf: 0 }));
  for (const x of records) {
    const i = Math.min(bins - 1, Math.floor(x.conf * bins));
    b[i].n += 1; b[i].acc += x.pred === x.label ? 1 : 0; b[i].conf += x.conf;
  }
  return b.reduce((s, k) => s + (k.n ? Math.abs(k.acc / k.n - k.conf / k.n) * (k.n / n) : 0), 0);
}

// Area under the risk-coverage curve. Ties in confidence are broken pessimistically (wrong answers first),
// so giving many documents the same confidence cannot hide errors.
export function aurc(records) {
  const s = records.map((x) => ({ c: x.conf, wrong: x.pred === x.label ? 0 : 1 }))
    .sort((p, q) => q.c - p.c || q.wrong - p.wrong);
  let errors = 0, sum = 0;
  s.forEach((x, k) => { errors += x.wrong; sum += errors / (k + 1); });
  return sum / s.length;
}

// Excess AURC: AURC minus the best AURC possible with the same number of errors (all errors ranked last).
// It measures how well confidence ranks right above wrong, separately from raw accuracy.
export function eaurc(records) {
  const n = records.length;
  const e = records.filter((x) => x.pred !== x.label).length;
  let best = 0;
  for (let k = 1; k <= n; k++) best += Math.max(0, k - (n - e)) / k;
  return aurc(records) - best / n;
}

export function macroF1(records, labels) {
  let total = 0;
  for (const l of labels) {
    const tp = records.filter((x) => x.pred === l && x.label === l).length;
    const fp = records.filter((x) => x.pred === l && x.label !== l).length;
    const fn = records.filter((x) => x.pred !== l && x.label === l).length;
    total += tp === 0 ? 0 : (2 * tp) / (2 * tp + fp + fn);
  }
  return total / labels.length;
}

export function summarise(records, labels) {
  const n = records.length;
  const wrong = records.filter((x) => x.pred !== x.label);
  const auto = records.filter((x) => x.conf >= AUTO);
  const wrongAuto = auto.filter((x) => x.pred !== x.label).length;
  const review = n - auto.length;
  const caught = wrong.filter((x) => x.conf < AUTO).length;
  const brier = records.reduce((s, x) => s + (x.conf - (x.pred === x.label ? 1 : 0)) ** 2, 0) / n;
  const out = {
    n,
    accuracy: (n - wrong.length) / n,
    macroF1: macroF1(records, labels),
    ece: ece(records),
    aurc: aurc(records),
    eaurc: eaurc(records),
    brier,
    wrongAutoRate: wrongAuto / n,
    autoPrecision: auto.length ? (auto.length - wrongAuto) / auto.length : 1,
    reviewRate: review / n,
    errorsCaughtByReview: wrong.length ? caught / wrong.length : 1,
  };
  // Confidence cost (lower is better). Weights 3 and 0.3 make auto-routing worth it only when the
  // auto-routed answer is right at least 90% of the time (the brief's accuracy target): 1 - 0.3/3 = 0.9.
  out.cost = 100 * (out.ece + out.eaurc + 3 * out.wrongAutoRate + 0.3 * out.reviewRate);
  return out;
}
