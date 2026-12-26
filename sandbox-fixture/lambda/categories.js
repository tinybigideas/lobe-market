'use strict';
// The 12 categories, teams and keyword terms from the Intake Floor interview skeleton (lambda/index.js).
const CATEGORIES = [
  {
    "id": "contract",
    "label": "Contract",
    "team": "Commercial",
    "terms": [
      "agreement",
      "parties",
      "clause",
      "hereinafter",
      "signature"
    ]
  },
  {
    "id": "invoice",
    "label": "Invoice",
    "team": "Finance",
    "terms": [
      "invoice",
      "vat",
      "amount due",
      "payment terms",
      "remittance"
    ]
  },
  {
    "id": "grievance",
    "label": "Employee Grievance",
    "team": "Advisory",
    "terms": [
      "grievance",
      "harassment",
      "complaint",
      "unfair",
      "colleague"
    ]
  },
  {
    "id": "policy",
    "label": "Policy Query",
    "team": "Advisory",
    "terms": [
      "policy",
      "handbook",
      "entitlement",
      "procedure",
      "annual leave"
    ]
  },
  {
    "id": "compliance",
    "label": "Compliance Report",
    "team": "Compliance",
    "terms": [
      "compliance",
      "audit",
      "findings",
      "regulation",
      "gap analysis"
    ]
  },
  {
    "id": "disciplinary",
    "label": "Disciplinary Record",
    "team": "Advisory",
    "terms": [
      "disciplinary",
      "misconduct",
      "warning",
      "allegation",
      "hearing"
    ]
  },
  {
    "id": "absence",
    "label": "Absence Note",
    "team": "Advisory",
    "terms": [
      "fit note",
      "absence",
      "sick",
      "ssp",
      "return to work"
    ]
  },
  {
    "id": "safety",
    "label": "Health and Safety Incident",
    "team": "Health and Safety",
    "terms": [
      "incident",
      "accident",
      "riddor",
      "hazard",
      "risk assessment"
    ]
  },
  {
    "id": "rtw",
    "label": "Right to Work",
    "team": "HR Admin",
    "terms": [
      "passport",
      "visa",
      "share code",
      "right to work",
      "biometric"
    ]
  },
  {
    "id": "tribunal",
    "label": "Tribunal Correspondence",
    "team": "Legal",
    "terms": [
      "tribunal",
      "et1",
      "et3",
      "acas",
      "claim form"
    ]
  },
  {
    "id": "training",
    "label": "Training Record",
    "team": "Learning",
    "terms": [
      "certificate",
      "cpd",
      "induction",
      "training record",
      "attendance"
    ]
  },
  {
    "id": "general",
    "label": "General Correspondence",
    "team": "Triage",
    "terms": [
      "regards",
      "hello",
      "fyi",
      "please see",
      "attached"
    ]
  }
];

module.exports = { CATEGORIES };
