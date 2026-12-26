# Confidence lab (private, local, synthetic data only)

An essentials-only copy of the Intake Floor interview skeleton (classifier, confidence, synthetic eval), used to try new ways of scoring classification confidence.

## The question
The brief: PDF, Word and scans, 12 categories, a confidence score, weak cases to a person. The pipeline routes on
confidence: 0.85 or above goes straight to the team, 0.60 to 0.85 goes to the judge, below 0.60 goes to review.
So the confidence number decides who sees what. A good confidence score is:
- calibrated: of the documents scored 0.8, about 80% are right (ECE, lower is better);
- well ranked: wrong answers get lower scores than right ones (excess AURC, lower is better);
- safe: few wrong answers clear 0.85 and skip a person (wrong auto-route rate);
- useful: not everything goes to review (review share).

## The one file to change
lambda/confidence.js exports classify(text, categories) and returns
{ categoryId, category, confidence, margin, runnerUp, topScore, secondScore, method, signals }.
categories is the CATEGORIES array from lambda/categories.js: { id, label, team, terms } for 12 categories.
lambda/classify.js calls it and adds the team. Keep the first line comment "// APPROACH: <short name>" up to date,
and keep a "// TRIED:" line listing every approach family tried so far.

Rules: deterministic (same text, same answer; seeded randomness only), plain Node built-ins (fs, path, crypto),
no npm packages, no network, no LLM or Ollama calls, scoring under 30 seconds. It may read
eval/data/calibration.jsonl (600 labelled synthetic documents: { id, label, format, text }, format is email, pdf,
docx or scan; scans have OCR noise like 0 for o, 1 for l, rn for m, and missing spaces) to fit anything at load time.
It must not read or import anything else under eval/. eval/data/calibration-sample.jsonl shows 24 of them.

## Measure
node eval/score.mjs prints confidence_cost on two hold-out sets made in memory (600 test, 300 harder "shifted"
documents with more scans, more synonyms and more mixed topics):
cost = 100 * (ECE + excess AURC + 3 * wrong auto-route share + 0.3 * review share). Lower is better.
The weights mean auto-routing a document only pays off when auto-routed answers are right at least 90% of the time.
Baseline (keyword ratio stub): cost 78.57; accuracy 0.471, macro-F1 0.510, ECE 0.186, eAURC 0.289,
wrong auto 0.0078, review share 0.957.

## Guards (node eval/guard.mjs; a change that fails any is undone)
accuracy and macro-F1 may not drop more than 1 point below baseline; review share between 0.05 and 0.96;
wrong auto-routed share at most 0.03; confidences in 0..1; predictions are real category ids; the routing
tests and the confidence tests pass; no peeking at the hold-out generator.

## Approach menu (be creative; each round try a different family, or combine with what was kept)
1. Fuzzy evidence: character n-gram or edit-distance matching so OCR-noisy terms still count; lower confidence when text looks garbled.
2. Second signal: a multinomial naive Bayes or TF-IDF centroid model fitted on calibration.jsonl; confidence from agreement between it and the keyword score.
3. Margin and entropy: softmax over class scores with a temperature fitted on the calibration set (temperature scaling).
4. Post-hoc calibration: histogram binning, isotonic regression (pool adjacent violators) or Platt / beta scaling fitted on calibration.jsonl.
5. Self-consistency without an LLM: seeded perturbations of the text (drop sentences or words, shuffle order) and re-classify N times; confidence = agreement rate (test-time augmentation).
6. Conformal prediction: nonconformity scores on the calibration set; prediction-set size of 1 means confident, larger sets mean review.
7. Confusion-aware: learn which category pairs get confused on calibration (grievance vs disciplinary, policy vs absence...) and shrink confidence when the runner-up is a known confuser.
8. Trust score / kNN: nearest calibration neighbours by character trigram vectors; ratio of distance to the nearest other-class vs predicted-class neighbours.
9. Evidence coverage: how much of the document the predicted class explains, versus email wrapper words (hello, regards, attached).
10. Stacking: a small logistic regression in plain JS over features (margin, top score, length, noise ratio, agreement, kNN) trained on calibration.jsonl to predict "is this prediction right".
11. Out-of-distribution score: share of tokens never seen in calibration; unfamiliar text gets less confidence.
12. Venn-Abers or selective classification with a learned abstain rule.
Also fine: improving the classifier itself, as long as the confidence work stays the point.
