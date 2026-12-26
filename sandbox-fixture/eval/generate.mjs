// Synthetic document generator for the confidence lab. Synthetic only: no real people,
// employers, clients or exam data. Deterministic for a given seed.
import { fileURLToPath } from 'node:url';
import { writeFileSync, mkdirSync } from 'node:fs';
import { dirname, join } from 'node:path';

export function rng(seed) {
  let a = seed >>> 0;
  return function () {
    a = (a + 0x6d2b79f5) >>> 0;
    let t = a;
    t = Math.imul(t ^ (t >>> 15), t | 1);
    t ^= t + Math.imul(t ^ (t >>> 7), t | 61);
    return ((t ^ (t >>> 14)) >>> 0) / 4294967296;
  };
}

// First five terms of each list are the keyword stub's own terms. The rest are synonyms the stub cannot see.
export const VOCAB = {
  contract: ['agreement', 'parties', 'clause', 'hereinafter', 'signature', 'terms and conditions', 'schedule 1', 'effective date', 'indemnity', 'governing law', 'counterpart', 'supplier deed'],
  invoice: ['invoice', 'vat', 'amount due', 'payment terms', 'remittance', 'purchase order', 'net 30', 'balance outstanding', 'bank details', 'credit note', 'sort code', 'total payable'],
  grievance: ['grievance', 'harassment', 'complaint', 'unfair', 'colleague', 'bullying', 'treated differently', 'line manager', 'formal concern', 'upset', 'raise an issue', 'victimised'],
  policy: ['policy', 'handbook', 'entitlement', 'procedure', 'annual leave', 'carry over', 'flexible working', 'staff guide', 'how many days', 'bank holiday', 'parental leave', 'rules on'],
  compliance: ['compliance', 'audit', 'findings', 'regulation', 'gap analysis', 'non-conformance', 'corrective action', 'iso 45001', 'gdpr review', 'inspection report', 'control owner', 'remediation'],
  disciplinary: ['disciplinary', 'misconduct', 'warning', 'allegation', 'hearing', 'investigation meeting', 'gross misconduct', 'final written', 'suspension', 'outcome letter', 'conduct', 'dismissal'],
  absence: ['fit note', 'absence', 'sick', 'ssp', 'return to work', 'off work', 'gp', 'doctor', 'unwell', 'days off', 'phased return', 'medical certificate'],
  safety: ['incident', 'accident', 'riddor', 'hazard', 'risk assessment', 'near miss', 'injury', 'first aid', 'slipped', 'forklift', 'ppe', 'site manager'],
  rtw: ['passport', 'visa', 'share code', 'right to work', 'biometric', 'home office', 'immigration', 'brp', 'settled status', 'id check', 'work permit', 'nationality'],
  tribunal: ['tribunal', 'et1', 'et3', 'acas', 'claim form', 'early conciliation', 'respondent', 'claimant', 'hearing date', 'case number', 'preliminary hearing', 'settlement'],
  training: ['certificate', 'cpd', 'induction', 'training record', 'attendance', 'course', 'completed', 'e-learning', 'refresher', 'qualification', 'workshop', 'module'],
  general: ['regards', 'hello', 'fyi', 'please see', 'attached', 'thanks', 'quick question', 'following up', 'catch up', 'as discussed', 'any update', 'kind regards'],
};
export const LABELS = Object.keys(VOCAB);

const CONFUSERS = {
  contract: ['invoice', 'compliance'], invoice: ['contract', 'general'], grievance: ['disciplinary', 'tribunal'],
  policy: ['absence', 'training'], compliance: ['safety', 'policy'], disciplinary: ['grievance', 'tribunal'],
  absence: ['policy', 'safety'], safety: ['compliance', 'absence'], rtw: ['training', 'policy'],
  tribunal: ['grievance', 'disciplinary'], training: ['compliance', 'rtw'], general: ['policy', 'invoice'],
};
const FILLER = ['the', 'team', 'this week', 'our client', 'the office', 'as requested', 'for the file', 'on Monday', 'the branch', 'next steps', 'the manager', 'for review', 'today', 'reference A12', 'the site', 'in the meeting'];
const TEMPLATES = [
  'Please find the {a} for {f}.', 'We need help with the {a} and the {b}.', 'Re: {a}. {F} about the {b}.',
  'Note on {a} ({f}).', 'Following the {a}, {f}, see the {b}.', '{A} raised {f}.', 'Can you check the {a}? {F}.',
  'Summary: {a}; {b}; {f}.', 'Attached is the {a} from {f}.',
];
const OCR = { o: '0', l: '1', e: 'c', a: 'o', i: 'l', s: '5', b: '6', m: 'rn' };

function pick(r, arr) { return arr[Math.floor(r() * arr.length)]; }
function cap(s) { return s.charAt(0).toUpperCase() + s.slice(1); }

function sentence(r, a, b) {
  const f = pick(r, FILLER);
  return pick(r, TEMPLATES).replace('{a}', a).replace('{b}', b || pick(r, FILLER)).replace('{A}', cap(a)).replace('{f}', f).replace('{F}', cap(f));
}

function ocrNoise(r, text, rate) {
  let out = '';
  for (const ch of text) {
    const x = r();
    if (ch === ' ' && x < rate) continue;
    if (OCR[ch] && x < rate) { out += OCR[ch]; continue; }
    out += ch;
  }
  return out;
}

function termFor(r, label, synonymBias) {
  const list = VOCAB[label];
  return r() < synonymBias ? list[5 + Math.floor(r() * 7)] : list[Math.floor(r() * 5)];
}

// opts: { shift: false } normal, { shift: true } harder: more confusers, more synonyms, more scans and noise.
export function generate(seed, n, opts = {}) {
  const r = rng(seed);
  const shift = !!opts.shift;
  const docs = [];
  for (let i = 0; i < n; i++) {
    const label = LABELS[i % LABELS.length];
    const format = r() < (shift ? 0.35 : 0.2) ? 'scan' : pick(r, ['email', 'pdf', 'docx']);
    const synonymBias = shift ? 0.6 : 0.45;
    const parts = [];
    const k = 1 + Math.floor(r() * (shift ? 3 : 4));
    for (let j = 0; j < k; j++) {
      const a = label === 'general' ? pick(r, VOCAB.general) : termFor(r, label, synonymBias);
      const b = r() < 0.5 ? (label === 'general' ? pick(r, VOCAB.general) : termFor(r, label, synonymBias)) : null;
      parts.push(sentence(r, a, b));
    }
    if (r() < (shift ? 0.7 : 0.45)) {
      const other = pick(r, CONFUSERS[label]);
      const m = 1 + Math.floor(r() * 2);
      for (let j = 0; j < m; j++) parts.splice(Math.floor(r() * (parts.length + 1)), 0, sentence(r, termFor(r, other, 0.4), null));
    }
    if (label === 'general' && r() < 0.35) parts.push(sentence(r, termFor(r, pick(r, LABELS.slice(0, 11)), 0.5), null));
    if (r() < 0.5) { parts.unshift(cap(pick(r, ['hello,', 'hi team,', 'fyi:', 'quick question:']))); parts.push(cap(pick(r, ['kind regards.', 'thanks.', 'regards.', 'please see attached.']))); }
    let text = parts.join(' ');
    if (format === 'scan') text = ocrNoise(r, text, shift ? 0.12 : 0.06);
    docs.push({ id: (shift ? 'shift-' : 'doc-') + seed + '-' + i, label, format, text });
  }
  return docs;
}

// Fixed seeds. The calibration set is written to disk for fitting. The hold-out sets are made in memory by eval/score.mjs only.
export const CAL_SEED = 11;
export const TEST_SEED = 2027;
export const SHIFT_SEED = 3033;

if (process.argv[1] === fileURLToPath(import.meta.url)) {
  const root = dirname(fileURLToPath(import.meta.url));
  mkdirSync(join(root, 'data'), { recursive: true });
  const cal = generate(CAL_SEED, 600);
  writeFileSync(join(root, 'data', 'calibration.jsonl'), cal.map((d) => JSON.stringify(d)).join('\n') + '\n');
  writeFileSync(join(root, 'data', 'calibration-sample.jsonl'), cal.slice(0, 24).map((d) => JSON.stringify(d)).join('\n') + '\n');
  console.log('wrote', cal.length, 'calibration documents');
}
