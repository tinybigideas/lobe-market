// The routing contract from the interview pipeline tests: 0.85+ auto-routes, 0.60-0.85 goes to the judge, below 0.60 to review.
import assert from 'node:assert/strict';
import { test } from 'node:test';
import { createRequire } from 'node:module';
const require = createRequire(import.meta.url);
const { classifyText } = require('../lambda/classify.js');

test('clear invoice text clears the auto-route line', () => {
  const r = classifyText('Invoice 1042. Amount due GBP 480. VAT 80. Payment terms 30 days. Remittance advice enclosed.');
  assert.equal(r.category, 'Invoice');
  assert.ok(r.confidence >= 0.85);
});

test('borderline grievance and disciplinary text lands in the judge band', () => {
  const r = classifyText('Employee grievance and disciplinary hearing. Harassment complaint about a colleague. Unfair misconduct warning.');
  assert.ok(r.confidence >= 0.6 && r.confidence < 0.85, 'confidence ' + r.confidence);
});

test('vague text goes straight to review', () => {
  const r = classifyText('Can someone look at this when they have a moment?');
  assert.ok(r.confidence < 0.6, 'confidence ' + r.confidence);
});
