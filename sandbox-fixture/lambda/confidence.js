'use strict';
// APPROACH: baseline keyword ratio (copied unchanged from the interview skeleton)
// TRIED: (the overnight coder lists each approach family it has tried here)
//
// Contract (see CONFIDENCE_LAB.md):
//   classify(text, categories) -> { categoryId, category, confidence (0..1), margin,
//     runnerUp, topScore, secondScore, method, signals }
//   Deterministic. Pure Node built-ins. No network. No LLM calls.

function classify(text, categories) {
  const hay = String(text || '').toLowerCase();
  const scored = categories.map((cat) => ({
    id: cat.id,
    label: cat.label,
    score: cat.terms.reduce((n, term) => n + (hay.includes(term) ? 1 : 0), 0),
  })).sort((a, b) => b.score - a.score || a.label.localeCompare(b.label));

  const top = scored[0];
  const second = scored[1] || { score: 0, label: null };
  let confidence = 0.18;
  if (top.score > 0) {
    const ratio = top.score / (top.score + second.score + 0.5);
    confidence = 0.28 + ratio * 0.7;
  }
  confidence = Math.round(confidence * 1000) / 1000;
  const margin = top.score === 0 ? 0 : (top.score - second.score) / top.score;
  return {
    category: top.score === 0 ? 'General Correspondence' : top.label,
    categoryId: top.score === 0 ? 'general' : top.id,
    confidence,
    margin: Math.round(margin * 1000) / 1000,
    runnerUp: second.label,
    topScore: top.score,
    secondScore: second.score,
    method: 'keyword-ratio',
    signals: {},
  };
}

module.exports = { classify };
