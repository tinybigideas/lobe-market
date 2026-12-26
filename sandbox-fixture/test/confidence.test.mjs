import assert from 'node:assert/strict';
import { test } from 'node:test';
import { createRequire } from 'node:module';
import { ece, aurc, eaurc, macroF1, summarise } from '../eval/metrics.mjs';
import { generate, LABELS } from '../eval/generate.mjs';

const require = createRequire(import.meta.url);
const { CATEGORIES, classifyText } = require('../lambda/classify.js');
const { classify } = require('../lambda/confidence.js');

test('ECE is 0 when confidence equals accuracy in every bin', () => {
  const recs = [
    { label: 'a', pred: 'a', conf: 1 }, { label: 'a', pred: 'a', conf: 1 },
    { label: 'a', pred: 'a', conf: 0.5 }, { label: 'a', pred: 'b', conf: 0.5 },
  ];
  assert.ok(Math.abs(ece(recs)) < 1e-9);
});

test('ECE is large for confident wrong answers', () => {
  assert.ok(ece([{ label: 'a', pred: 'b', conf: 0.99 }]) > 0.9);
});

test('AURC is lower when errors have the lowest confidence, and ties count as pessimistic', () => {
  const good = [{ label: 'a', pred: 'a', conf: 0.9 }, { label: 'a', pred: 'b', conf: 0.1 }];
  const bad = [{ label: 'a', pred: 'a', conf: 0.1 }, { label: 'a', pred: 'b', conf: 0.9 }];
  const tie = [{ label: 'a', pred: 'a', conf: 0.5 }, { label: 'a', pred: 'b', conf: 0.5 }];
  assert.ok(aurc(good) < aurc(bad));
  assert.equal(aurc(tie), aurc(bad));
  assert.ok(Math.abs(eaurc(good)) < 1e-9);
});

test('macro-F1 averages per-class F1', () => {
  const recs = [{ label: 'a', pred: 'a' }, { label: 'b', pred: 'a' }];
  assert.ok(Math.abs(macroF1(recs, ['a', 'b']) - (2 / 3) / 2) < 1e-9);
});

test('summarise reports review share and wrong auto-routes at the 0.85 line', () => {
  const s = summarise([
    { label: 'a', pred: 'a', conf: 0.9 }, { label: 'a', pred: 'b', conf: 0.95 },
    { label: 'a', pred: 'b', conf: 0.3 }, { label: 'a', pred: 'a', conf: 0.7 },
  ], ['a', 'b']);
  assert.equal(s.reviewRate, 0.5);
  assert.equal(s.wrongAutoRate, 0.25);
  assert.equal(s.errorsCaughtByReview, 0.5);
});

test('the synthetic generator is deterministic and covers all 12 categories', () => {
  const a = generate(5, 48);
  const b = generate(5, 48);
  assert.deepEqual(a, b);
  assert.equal(new Set(a.map((d) => d.label)).size, 12);
  assert.equal(LABELS.length, 12);
});

test('confidence model contract: 0..1, a real category id, deterministic', () => {
  const ids = new Set(CATEGORIES.map((c) => c.id));
  for (const d of generate(9, 60, { shift: true })) {
    const r1 = classify(d.text, CATEGORIES);
    const r2 = classify(d.text, CATEGORIES);
    assert.ok(r1.confidence >= 0 && r1.confidence <= 1, 'confidence out of range');
    assert.ok(ids.has(r1.categoryId), 'unknown category ' + r1.categoryId);
    assert.deepEqual(r1, r2);
    assert.equal(typeof r1.method, 'string');
  }
  assert.ok(classify('', CATEGORIES).confidence < 0.6, 'empty text must go to review');
});

test('classifyText keeps the pipeline shape (team, label, model) for the state machine', () => {
  const r = classifyText('Invoice 1042. Amount due GBP 480. VAT 80. Payment terms 30 days. Remittance advice enclosed.');
  assert.equal(r.categoryId, 'invoice');
  assert.equal(r.team, 'Finance');
  assert.equal(typeof r.confidence, 'number');
});
