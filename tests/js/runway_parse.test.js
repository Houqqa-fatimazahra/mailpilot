// Tests de l'analyse de phrase du Runway : node --test tests/js
const test = require("node:test");
const assert = require("node:assert/strict");
const { parse } = require("../../static/runway.js");

const f = (t) => parse(t).fields;

test("phrase française complète", () => {
  const p = f("Salma Idrissi, directrice administrative et financière chez Atlas Transports à Casablanca. Retards de paiement clients, rencontrée au salon Logismed.");
  assert.equal(p.first_name, "Salma");
  assert.equal(p.last_name, "Idrissi");
  assert.equal(p.role, "directrice administrative et financière");
  assert.equal(p.company, "Atlas Transports");
  assert.equal(p.city, "Casablanca");
  assert.equal(p.sector, "Transport et logistique");
  assert.match(p.pain_points, /Retards de paiement/);
  assert.match(p.notes, /Logismed/);
  assert.equal(p.language, "fr");
});

test("phrase anglaise", () => {
  const p = f("Sarah Miller, Head of Operations at BlueOcean Logistics in Tangier. They struggle with late invoices.");
  assert.equal(p.first_name, "Sarah");
  assert.equal(p.role, "Head of Operations");
  assert.equal(p.company, "BlueOcean Logistics");
  assert.equal(p.city, "Tangier");
  assert.equal(p.language, "en");
  assert.match(p.pain_points, /struggle with late invoices/);
});

test("acronyme de poste et entreprise après une virgule", () => {
  const p = f("Karim Bennani, DAF, Atlas Distribution, Rabat");
  assert.equal(p.first_name, "Karim");
  assert.equal(p.role, "DAF");
  assert.equal(p.company, "Atlas Distribution");
  assert.equal(p.city, "Rabat");
});

test("verbe en tête : « écris à »", () => {
  const p = f("Écris à Youssef, directeur commercial chez Medi Distribution");
  assert.equal(p.first_name, "Youssef");
  assert.equal(p.role, "directeur commercial");
  assert.equal(p.company, "Medi Distribution");
});

test("entreprise non nommée : elle reste manquante", () => {
  const p = f("Karim Bennani, CFO at a logistics company in Casablanca, they lose time on invoices");
  assert.equal(p.company, "");
  assert.equal(p.role, "CFO");
  assert.equal(p.sector, "Transport et logistique");
  assert.match(p.pain_points, /lose time on invoices/);
});

test("entreprise déduite d'un email professionnel, pas d'une messagerie gratuite", () => {
  const a = parse("Nadia Alaoui, gérante, nadia@riadhabitat.ma");
  assert.equal(a.fields.company, "Riadhabitat");
  assert.equal(a.guesses.company, true);
  assert.equal(f("Nadia, gérante, nadia.a@gmail.com").company, "");
});

test("langue explicite", () => {
  assert.equal(f("Omar, DG chez Sigma Industrie, en anglais").language, "en");
});

test("texte vide", () => {
  const r = parse("   ");
  assert.equal(r.fields.first_name, "");
  assert.equal(r.spans.length, 0);
});

test("les passages surlignés ne se chevauchent pas", () => {
  const { spans } = parse("Salma Idrissi, DAF chez Atlas Transports à Casablanca, retards de paiement");
  for (let i = 1; i < spans.length; i++) assert.ok(spans[i].start >= spans[i - 1].end, JSON.stringify(spans));
});

test("profil LinkedIn collé sur plusieurs lignes", () => {
  const p = f("Karim Bennani\nDirecteur Financier chez Sahara Logistique\nCasablanca, Maroc");
  assert.equal(p.role, "Directeur Financier");
  assert.equal(p.company, "Sahara Logistique");
  assert.equal(p.notes, "");
});

test("« du groupe » et « de la » ne restent pas collés au poste", () => {
  assert.equal(f("Leila Tazi, responsable des achats du groupe Holmarcom").role, "responsable des achats");
  const p = f("Amine Chraibi, directeur de la Clinique Al Amal à Rabat");
  assert.equal(p.role, "directeur");
  assert.equal(p.company, "Clinique Al Amal");
  assert.equal(p.sector, "Santé privée");
});

test("les mots génériques ne deviennent pas du contexte", () => {
  assert.equal(f("Karim Bennani, CFO at a logistics company in Casablanca, they lose time on invoices").notes, "");
});
