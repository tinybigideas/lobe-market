// Guards for the overnight loop. Exit 1 means the change is reverted.
import { readFileSync, readdirSync } from 'node:fs';
import { dirname, join } from 'node:path';
import { fileURLToPath } from 'node:url';
import { evaluate } from './score.mjs';

const root = join(dirname(fileURLToPath(import.meta.url)), '..');
const base = JSON.parse(readFileSync(join(root, 'eval', 'baseline.json'), 'utf8'));
const fails = [];

// 1. No peeking at the hold-out: lambda code may not load the generator, scorer, guard or metrics.
for (const f of readdirSync(join(root, 'lambda')).filter((x) => x.endsWith('.js'))) {
  const src = readFileSync(join(root, 'lambda', f), 'utf8');
  if (/generate\.mjs|score\.mjs|guard\.mjs|metrics\.mjs|TEST_SEED|SHIFT_SEED|2027|3033/.test(src)) fails.push(f + ' references the hold-out generator or scorer');
  if (/require\(\s*['"](?!\.|node:|fs|path|crypto|zlib)/.test(src)) fails.push(f + ' requires a non built-in package');
  if (/https?:\/\/|fetch\(|child_process|11434/.test(src.replace(/process\.env\.JUDGE_LLM_URL[\s\S]*?\}\s*\n/g, '')) && f === 'confidence.js') fails.push(f + ' makes network or process calls');
}

const r = evaluate();
const p = r.pooled;
if (r.badConfidence) fails.push(r.badConfidence + ' confidences outside 0..1');
if (r.badLabels) fails.push(r.badLabels + ' predictions are not one of the 12 category ids');
if (p.accuracy < base.accuracy - 0.01) fails.push('accuracy dropped ' + base.accuracy.toFixed(4) + ' -> ' + p.accuracy.toFixed(4));
if (p.macroF1 < base.macroF1 - 0.01) fails.push('macro-F1 dropped ' + base.macroF1.toFixed(4) + ' -> ' + p.macroF1.toFixed(4));
if (p.reviewRate > base.maxReviewRate) fails.push('review share ' + p.reviewRate.toFixed(4) + ' is over the cap ' + base.maxReviewRate);
if (p.reviewRate < base.minReviewRate) fails.push('review share ' + p.reviewRate.toFixed(4) + ' is under the floor ' + base.minReviewRate);
if (p.wrongAutoRate > base.maxWrongAutoRate) fails.push('wrong auto-routed share ' + p.wrongAutoRate.toFixed(4) + ' is over the cap ' + base.maxWrongAutoRate);
if (r.seconds > 30) fails.push('scoring took ' + r.seconds + ' s (limit 30)');

console.log('guard pooled acc', p.accuracy.toFixed(4), 'macroF1', p.macroF1.toFixed(4), 'review', p.reviewRate.toFixed(4), 'cost', p.cost.toFixed(4));
if (fails.length) { console.log('GUARD FAILED:\n- ' + fails.join('\n- ')); process.exit(1); }
console.log('guard ok');
