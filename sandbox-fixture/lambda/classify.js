'use strict';
// Thin wrapper the pipeline would call: picks the category and adds the team. Confidence comes from confidence.js.
const { CATEGORIES } = require('./categories.js');
const confidenceModel = require('./confidence.js');

function classifyText(text) {
  const r = confidenceModel.classify(text, CATEGORIES);
  const cat = CATEGORIES.find((c) => c.id === r.categoryId) || CATEGORIES.find((c) => c.id === 'general');
  return { ...r, category: cat.label, categoryId: cat.id, team: cat.team };
}

module.exports = { CATEGORIES, classifyText };
