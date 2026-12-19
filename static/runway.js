/* =============================================================================
   MailPilot — Runway (écran d'ouverture du Studio)
   -----------------------------------------------------------------------------
   Remplace la fiche prospect par une seule phrase libre. Pendant la frappe,
   MailPilot repère les informations utiles (prénom, poste, entreprise, secteur,
   ville, email, besoin, langue), les surligne dans le texte et les affiche sous
   la phrase. Seules les informations obligatoires manquantes sont demandées.

   Le module est autonome :
     - MPRunway.parse(text)  → analyse pure, sans DOM (testée dans tests/js/)
     - MPRunway.mount(opts)  → branche l'interface sur le Studio existant
   Il produit exactement l'objet `prospect` attendu par POST /api/generate :
   aucune modification du backend.
   ============================================================================= */
(function (root, factory) {
  const api = factory();
  if (typeof module === "object" && module.exports) module.exports = api;
  else root.MPRunway = api;
})(typeof self !== "undefined" ? self : this, function () {
  "use strict";

  /* ---------------------------------------------------------------------------
     Référentiels
     ------------------------------------------------------------------------- */
  // Mêmes libellés que le backend et l'ancienne fiche (agent + base de connaissances).
  const SECTORS = {
    logistics: "Transport et logistique",
    health: "Santé privée",
    realestate: "Immobilier",
    retail: "Distribution et commerce",
    industry: "Industrie",
    accounting: "Cabinets comptables",
    services: "Services B2B et cabinets de conseil",
  };
  const SECTOR_LIST = Object.values(SECTORS);

  // Ordre important : le premier qui correspond gagne (« expert-comptable » avant « conseil »).
  const SECTOR_RULES = [
    ["accounting", /\b(comptab\w*|fiduciaire\w*|accounting|accountants?|audit\w*)\b/i],
    ["logistics", /\b(logisti\w*|transports?|transporteurs?|fret|freight|shipping|entrep[oô]ts?|warehous\w*|supply[- ]chain|transit\w*|messagerie)\b/i],
    ["health", /\b(cliniques?|clinics?|polycliniques?|sant[ée]|health\w*|h[oô]pita\w*|hospitals?|m[ée]dica\w*|laboratoires?|pharma\w*)\b/i],
    ["realestate", /\b(immobili\w*|real[- ]estate|promoteurs?|promotion immobili\w*|propert(y|ies))\b/i],
    ["retail", /\b(distribut\w*|commerces?|retail\w*|grossistes?|wholesal\w*|n[ée]goce|magasins?|e-?commerce)\b/i],
    ["industry", /\b(industri\w*|usines?|factor(y|ies)|manufactur\w*|fabrica\w*|agroalimentaire)\b/i],
    ["services", /\b(conseil|consulting|consultan\w*|cabinets?|services? b2b|agence (digitale|marketing|de communication))\b/i],
  ];

  const CITIES = ["Casablanca", "Rabat", "Marrakech", "Fès", "Fes", "Tanger", "Tangier", "Agadir", "Meknès", "Meknes",
    "Oujda", "Kénitra", "Kenitra", "Tétouan", "Tetouan", "Salé", "Sale", "El Jadida", "Mohammedia", "Laâyoune", "Laayoune",
    "Nador", "Béni Mellal", "Beni Mellal", "Safi", "Khouribga", "Settat", "Dakhla", "Essaouira", "Témara", "Temara",
    "Ifrane", "Berrechid", "Paris", "Lyon", "Marseille", "Lille", "Toulouse", "Bordeaux", "Nantes", "Bruxelles", "Brussels",
    "Genève", "Geneva", "Montréal", "Montreal", "Dakar", "Tunis", "Alger", "Abidjan", "Madrid", "Barcelone", "Barcelona",
    "London", "Londres", "Dubai", "Dubaï", "Doha", "Riyad", "Riyadh"];

  // Titres reconnus. Le titre continue ensuite sur quelques mots (« directrice administrative et financière »).
  const ROLE_HEAD = "(?:co-?)?fondat(?:eur|rice)|co-?founder|founder|vice[- ]pr[ée]sident(?:e)?|pr[ée]sident(?:e)?|directeur|directrice|director|g[ée]rant(?:e)?|responsable|head|chef|manager|associ[ée]e?|partner|owner|expert[- ]comptable|chief\\s+\\w+\\s+officer|ceo|cfo|coo|cto|cmo|cio|cso|dg|pdg|daf|drh|dsi|raf|vp";
  const ROLE_RE = new RegExp("(?<![\\p{L}\\d])(" + ROLE_HEAD + ")(?![\\p{L}\\d])", "iu");
  // Mots de titre écrits avec une majuscule (« Directeur Financier », « Head of Operations »).
  const TITLE_WORDS = /^(financi(?:er|[eè]re)|commercia(?:l|le)|g[ée]n[ée]ra(?:l|le)|administrati(?:f|ve)|techniques?|marketing|achats?|ventes?|op[ée]rations?|juridiques?|informatiques?|digita(?:l|le)|num[ée]riques?|rh|it|hr|export|production|qualit[ée]|logistiques?|supply|sales|finance|procurement|purchasing|growth|partnerships?|business|development|d[ée]veloppement|executive|officer|managing|agence|r[ée]giona(?:l|le)|national(?:e)?|adjoint(?:e)?|deputy|senior|principal|strat[ée]gie|strategy|innovation|clients?|customer|success|exp[ée]rience)$/i;
  const ROLE_STOP = /^(chez|at|@|à|a|in|au|for|pour|from|de la soci[ée]t[ée]|du groupe|ils?|elles?|they|he|she|qui|who|which|based|bas[ée]e?|situ[ée]e?|dans|sur)$/i;

  const COMPANY_LEAD = /(?<![\p{L}\d])(?:chez|at|@|de la soci[ée]t[ée]|de l['’]entreprise|du groupe|soci[ée]t[ée]|entreprise|company)\s+/giu;
  const COMPANY_STOP = /\s+(?:à|a|in|au|en|based|bas[ée]e?|situ[ée]e?|qui|who|which|where|où|ils?|elles?|they|depuis|since|pour|for|avec|with)\s+|\s+[—–-]\s+|[,;:\n(]|\.(?:\s|$)/iu;
  const COMPANY_PREFIX = /^(?:la soci[ée]t[ée]|l['’]entreprise|le groupe|the)\s+/i;

  const NOT_A_NAME = new Set(["le", "la", "les", "un", "une", "des", "pour", "écris", "ecris", "écrire", "rédige", "redige",
    "email", "mail", "bonjour", "salut", "hello", "hi", "dear", "write", "draft", "to", "the", "a", "an", "il", "elle",
    "ils", "elles", "nous", "on", "client", "prospect", "monsieur", "madame", "mme", "m", "mr", "mrs", "ms", "dr", "société",
    "entreprise", "notre", "mon", "ma", "this", "our", "my", "chez", "at"]);

  const FREE_MAIL = /^(gmail|googlemail|outlook|hotmail|live|yahoo|icloud|me|proton|protonmail|gmx|aol|menara)\./i;

  // Ce qui signale un besoin ou une difficulté.
  const PAIN_TRIGGER = /(?<![\p{L}])(?:(?:ils?|elles?|on|they|he|she|we|l['’]équipe|leur équipe|the team)\s+(?:perd\w*|lose|losing|souffr\w*|struggl\w*|gal[eè]r\w*|cherch\w*|veu\w*|want\w*|need\w*|manqu\w*|ont du mal|a du mal|have trouble|has trouble|n['’]arrive\w* pas|can['’]?t)|(?:probl[eè]mes?|difficult[ée]s?|besoins?|enjeux?|pain points?|challenges?|soucis?|frein)\b\s*(?::|de|d['’]|with|of|avec|en)?\s*)/iu;
  const PAIN_WORDS = /(retards?|d[ée]lais?|lenteur|perte|trop de temps|manuel\w*|excel|erreurs?|impay[ée]s?|relances?|suivi|visibilit[ée]|r[ée]activit[ée]|co[uû]ts?|late|delays?|slow|manual|errors?|follow[- ]up|backlog|churn|time-consuming|paperwork|invoices?|factur\w*|paiements?|payments?)/i;

  const EN_HINT = /\b(the|at|is|are|with|and|they|their|of|for|who|based|struggl\w*|company|head|team|wants?|needs?)\b/gi;
  const FR_HINT = /\b(le|la|les|chez|est|sont|avec|et|ils|elles|des|du|pour|qui|à|une|leur|perd\w*|veut|société|équipe)\b/gi;

  const FIELDS = ["first_name", "last_name", "role", "company", "sector", "city", "email", "pain_points", "notes", "language"];
  const REQUIRED = ["first_name", "role", "company"];

  /* ---------------------------------------------------------------------------
     Utilitaires d'analyse
     ------------------------------------------------------------------------- */
  const fold = (s) => s.normalize("NFD").replace(/[\u0300-\u036f]/g, "").toLowerCase();
  const tidy = (s) => s.replace(/\s+/g, " ").replace(/^[\s,;:.—–-]+|[\s,;:—–-]+$/g, "").trim();
  const cap = (s) => s ? s.charAt(0).toUpperCase() + s.slice(1) : s;
  const isUpperStart = (s) => /^[\p{Lu}\d]/u.test(s);

  function overlaps(spans, a, b) { return spans.some(s => a < s.end && b > s.start); }

  function findCity(text, spans) {
    for (const c of CITIES) {
      const re = new RegExp("(?<![\\p{L}])" + c.replace(/ /g, "\\s+") + "(?![\\p{L}])", "iu");
      const m = re.exec(text);
      if (m && !overlaps(spans, m.index, m.index + m[0].length)) {
        // forme canonique de la liste, mais en gardant l'accent si l'utilisateur l'a tapé
        return {value: CITIES.find(x => fold(x) === fold(m[0])) && isUpperStart(m[0]) ? m[0] : cap(m[0]), start: m.index, end: m.index + m[0].length};
      }
    }
    // « à Tiznit », « based in Oslo » : un nom propre après une préposition de lieu
    const m = /(?<![\p{L}])(?:à|in|based in|bas[ée]e? à|situ[ée]e? à)\s+(\p{Lu}[\p{L}'’-]+(?:\s\p{Lu}[\p{L}'’-]+)?)/u.exec(text);
    if (m) {
      const start = m.index + m[0].length - m[1].length;
      if (!overlaps(spans, start, start + m[1].length)) return {value: m[1], start, end: start + m[1].length};
    }
    return null;
  }

  function findRole(text, spans) {
    const m = ROLE_RE.exec(text);
    if (!m || overlaps(spans, m.index, m.index + m[0].length)) return null;
    let end = m.index + m[0].length;
    // prolonger le titre sur 6 mots au plus, jusqu'à un mot d'arrêt ou une ponctuation
    const rest = text.slice(end);
    const tokens = rest.match(/^(?:[ \t]+(?:d['’])?[\p{L}'’-]+){0,6}/u)?.[0] || "";
    let taken = "";
    for (const tok of tokens.match(/[ \t]+(?:d['’])?[\p{L}'’-]+/gu) || []) {
      const w = tok.trim();
      if (ROLE_STOP.test(w)) break;
      if (/^(de|des|du|of|d['’].*|et|and|&|l['’].*|la|le|les|aux?)$/i.test(w) || /^[\p{Ll}]/u.test(w) || TITLE_WORDS.test(w)) taken += tok;
      else break;
    }
    // ne pas finir sur un mot de liaison (« directeur de »)
    taken = taken.replace(/(?:[ \t]+(?:du groupe|de la soci[ée]t[ée]|de l['’]entreprise|of the company))$/i, "")
                 .replace(/(?:[ \t]+(?:de|des|du|of|et|and|la|le|les|aux?|d['’]|l['’]))+$/i, "");
    end += taken.length;
    return {value: tidy(text.slice(m.index, end)), start: m.index, end};
  }

  function findCompany(text, spans) {
    COMPANY_LEAD.lastIndex = 0;
    let m;
    while ((m = COMPANY_LEAD.exec(text))) {
      const from = m.index + m[0].length;
      let chunk = text.slice(from);
      const stop = COMPANY_STOP.exec(chunk);
      if (stop) chunk = chunk.slice(0, stop.index);
      const pre = COMPANY_PREFIX.exec(chunk);
      const offset = pre ? pre[0].length : 0;
      const name = tidy(chunk.slice(offset));
      if (name && isUpperStart(name) && name.length <= 60 && !overlaps(spans, from + offset, from + offset + name.length)) {
        return {value: name, start: from + offset, end: from + offset + name.length};
      }
    }
    return null;
  }

  function findName(text) {
    // « écris à Karim Bennani », « email to Sarah »
    const lead = /(?:[ée]cri(?:s|re|vez)|r[ée]dige\w*|email|mail|message|write|draft)(?:\s+(?:un|an|a)\s+(?:e-?)?mail)?\s+(?:à|a|pour|to|for)\s+/iu.exec(text);
    const from = lead ? lead.index + lead[0].length : (text.match(/^\s*/)[0].length);
    const m = /^(?:(?:M\.|Mme|Mr|Mrs|Ms|Dr)\.?\s+)?(\p{Lu}[\p{Ll}'’-]+|\p{Lu}{2,})(?:[ \t]+(\p{Lu}[\p{L}'’-]+))?/u.exec(text.slice(from));
    if (!m) return null;
    const first = m[1];
    if (NOT_A_NAME.has(fold(first)) || ROLE_RE.test(first) && fold(first).length <= 4) return null;
    if (CITIES.some(c => fold(c) === fold(first))) return null;
    let last = m[2] || "";
    if (last && (ROLE_RE.test(last) || NOT_A_NAME.has(fold(last)) || CITIES.some(c => fold(c) === fold(last)))) last = "";
    const start = from + m[0].indexOf(first);
    const end = last ? from + m[0].indexOf(last, first.length) + last.length : start + first.length;
    const norm = (w) => /^\p{Lu}{2,}$/u.test(w) ? w.charAt(0) + w.slice(1).toLowerCase() : w;
    return {first: norm(first), last: last ? norm(last) : "", start, end};
  }

  function detectLanguage(text) {
    if (/\b(en anglais|in english|langue\s*:\s*en|english please)\b/i.test(text)) return {value: "en", explicit: true};
    if (/\b(en fran[çc]ais|in french|langue\s*:\s*fr)\b/i.test(text)) return {value: "fr", explicit: true};
    const en = (text.match(EN_HINT) || []).length, fr = (text.match(FR_HINT) || []).length;
    return {value: en >= 2 && en > fr ? "en" : "fr", explicit: false};
  }

  /* ---------------------------------------------------------------------------
     parse(text) → { fields, spans, guesses }
       fields  : objet prospect complet (chaînes vides si inconnu)
       spans   : passages reconnus dans le texte [{start, end, kind}]
       guesses : champs déduits indirectement (ex. entreprise depuis l'email)
     ------------------------------------------------------------------------- */
  function parse(raw) {
    const text = String(raw || "");
    const fields = Object.fromEntries(FIELDS.map(k => [k, ""]));
    const spans = [], guesses = {};
    const add = (kind, start, end) => { if (end > start) spans.push({kind, start, end}); };
    if (!text.trim()) { fields.language = "fr"; return {fields, spans, guesses, langExplicit: false}; }

    const email = /[\w.+-]+@[\w-]+(?:\.[\w-]+)+/.exec(text);
    if (email) { fields.email = email[0]; add("email", email.index, email.index + email[0].length); }

    const name = findName(text);
    if (name) { fields.first_name = name.first; fields.last_name = name.last; add("name", name.start, name.end); }

    const company = findCompany(text, spans);
    if (company) { fields.company = company.value; add("company", company.start, company.end); }

    const role = findRole(text, spans);
    if (role) { fields.role = role.value; add("role", role.start, role.end); }

    const city = findCity(text, spans);
    if (city) { fields.city = city.value; add("city", city.start, city.end); }

    // « Karim Bennani, DAF, Atlas Transports » ou « directeur de la Clinique Al Amal » :
    // un nom en majuscule juste après le poste
    if (!fields.company && role) {
      const after = text.slice(role.end);
      const m = /^\s*(?:[,—–-]|\s(?:de la|du|de l['’]|de|d['’]|of the|of))\s*(\p{Lu}[\p{L}\d&'’ .-]{1,58}?)(?=\s*(?:[,;.\n(]|$|\s+(?:à|a|in|au|qui|who|ils?|elles?|they)\s))/u.exec(after);
      if (m) {
        const start = role.end + m[0].length - m[1].length, value = tidy(m[1]);
        if (!overlaps(spans, start, start + value.length) && !CITIES.some(c => fold(c) === fold(value))) {
          fields.company = value; add("company", start, start + value.length);
        }
      }
    }
    // entreprise déduite du domaine de l'email professionnel
    if (!fields.company && fields.email) {
      const dom = fields.email.split("@")[1] || "";
      if (!FREE_MAIL.test(dom)) { fields.company = cap(dom.split(".")[0].replace(/[-_]+/g, " ")); guesses.company = true; }
    }

    // secteur : d'abord dans le texte libre, sinon dans le nom de l'entreprise
    for (const [key, re] of SECTOR_RULES) {
      const m = re.exec(text);
      if (m) {
        fields.sector = SECTORS[key];
        if (!overlaps(spans, m.index, m.index + m[0].length)) add("sector", m.index, m.index + m[0].length);
        break;
      }
    }

    const lang = detectLanguage(text);
    fields.language = lang.value;

    // Besoin et contexte : ce qui reste une fois les entités retirées, segment par segment.
    const pains = [], notes = [];
    const segRe = /[^,.;\n—–]+/g;
    let seg;
    while ((seg = segRe.exec(text))) {
      const s0 = seg.index, s1 = s0 + seg[0].length;
      let rest = "";
      for (let i = s0; i < s1; i++) if (!spans.some(s => i >= s.start && i < s.end)) rest += text[i]; else rest += " ";
      const clean = tidy(rest.replace(/(?<![\p{L}])(chez|at|@|à|in|based|bas[ée]e?|situ[ée]e?|de la soci[ée]t[ée]|l['’]entreprise|du groupe|le|la|les|the|a|an|un|une|et|and|est|is|works?|travaille|en anglais|in english|en fran[çc]ais|in french|écris(?: un email)?|email|mail|pour|to|à|company|entreprise|soci[ée]t[ée]|firm|business|bo[iî]te|groupe|group|maroc|morocco|of|de|du|des|d['’]une?)(?![\p{L}])/giu, " "));
      if (clean.replace(/[^\p{L}\d]/gu, "").length < 4) continue;
      const trig = PAIN_TRIGGER.exec(seg[0]);
      if (trig) {
        const start = s0 + trig.index;
        pains.push(tidy(text.slice(start, s1)));
        add("pain", start, s1);
      } else if (PAIN_WORDS.test(clean)) {
        const lead = seg[0].search(/\S/);
        pains.push(tidy(rest));   // les mots de l'utilisateur, entités retirées
        const startAt = s0 + Math.max(0, lead);
        // surligner le segment brut, sans recouvrir une entité déjà trouvée
        if (!overlaps(spans, startAt, s1)) add("pain", startAt, s1);
      } else {
        notes.push(tidy(seg[0]));
      }
    }
    fields.pain_points = pains.join(" ; ").slice(0, 600);
    // le contexte non classé part dans les notes du commercial (lues par le modèle)
    fields.notes = notes.filter(n => n.replace(/[^\p{L}]/gu, "").length >= 6 && !/^(?:[ée]cris|r[ée]dige|write|draft)\b/i.test(n)).join(". ").slice(0, 600);

    spans.sort((a, b) => a.start - b.start);
    return {fields, spans, guesses, langExplicit: lang.explicit};
  }

  /* ---------------------------------------------------------------------------
     Interface
     ------------------------------------------------------------------------- */
  const LABELS = {
    name: "Prospect", role: "Poste", company: "Entreprise", sector: "Secteur", city: "Ville",
    email: "Email", pain_points: "Besoin", notes: "Contexte", language: "Langue",
  };
  const MISSING_LABEL = {first_name: "prénom", role: "poste", company: "entreprise"};
  const EXAMPLES = [
    "Salma Idrissi, directrice administrative et financière chez Atlas Transports à Casablanca. Retards de paiement clients, rencontrée au salon Logismed.",
    "Youssef Benali, directeur commercial chez Medi Distribution à Fès. Le suivi des devis leur prend trop de temps.",
    "Sarah Miller, Head of Operations at BlueOcean Logistics in Tangier. They struggle with late invoices.",
  ];

  function mount(opts) {
    const {esc, icon, avatar, onSubmit, onFile, onOpenQueue, searchKb, onLinkedIn} = opts;
    const el = (id) => document.getElementById(id);
    const reduce = () => matchMedia("(prefers-reduced-motion: reduce)").matches;

    const input = el("rwInput"), mirror = el("rwMirror"), heard = el("rwHeard"), go = el("rwGo"),
      hint = el("rwHint"), knows = el("rwKnows"), waiting = el("rwWaiting"), examples = el("rwExamples"),
      field = el("rwField"), root = el("runway"),
      preview = el("rwPreview"), personCard = el("rwPerson"), insightCard = el("rwInsight");

    // Corrections de l'utilisateur : elles priment sur l'analyse (null = pas de correction).
    let overrides = {};
    let last = parse("");
    let shown = new Set();          // puces déjà affichées (pour n'animer que les nouvelles)
    let typingTimer = null;
    let disabled = false;

    const merged = () => {
      const f = {...last.fields};
      for (const [k, v] of Object.entries(overrides)) if (v !== null && v !== undefined) f[k] = v;
      return f;
    };
    const missing = () => { const f = merged(); return REQUIRED.filter(k => !String(f[k] || "").trim()); };

    /* ---- surlignage dans le texte (calque miroir sous la zone de saisie) ---- */
    function paintMirror() {
      const t = input.value; let html = "", i = 0;
      for (const s of last.spans) {
        if (s.start < i) continue;
        html += esc(t.slice(i, s.start)) + `<mark data-k="${s.kind}">${esc(t.slice(s.start, s.end))}</mark>`;
        i = s.end;
      }
      mirror.innerHTML = html + esc(t.slice(i)) + "\u200b";
    }
    function autosize() {
      input.style.height = "auto";
      const h = Math.max(input.scrollHeight, 58);
      input.style.height = h + "px"; mirror.style.height = h + "px";
    }

    /* ---- ce que MailPilot a compris ---- */
    function chip(key, label, value, extra = "") {
      const isNew = !shown.has(key + ":" + value);
      const mine = overrides[key === "name" ? "first_name" : key] != null || (key === "name" && overrides.last_name != null);
      return `<button type="button" class="rw-chip${isNew ? " is-new" : ""}${mine ? " is-mine" : ""}${extra}" data-key="${key}" title="${esc(label)} : cliquer pour corriger">
        <span class="k">${esc(label)}</span><span class="v">${esc(value)}</span></button>`;
    }
    function renderHeard() {
      const f = merged(), text = input.value.trim(), parts = [], seen = new Set();
      const push = (key, html, sig) => { parts.push(html); seen.add(sig); };
      const name = [f.first_name, f.last_name].filter(Boolean).join(" ");
      if (name) push("name", chip("name", LABELS.name, name), "name:" + name);
      for (const k of ["role", "company", "sector", "city", "email", "pain_points", "notes"]) {
        if (f[k]) {
          const guess = k === "company" && last.guesses.company && overrides.company == null;
          push(k, chip(k, LABELS[k] + (guess ? " · déduite" : ""), f[k], guess ? " is-guess" : ""), k + ":" + f[k]);
        }
      }
      if (text) {
        const lang = f.language === "en" ? "English" : "Français";
        push("language", chip("language", LABELS.language, lang, " is-lang"), "language:" + lang);
        const miss = missing();
        // on ne réclame les champs obligatoires qu'après un vrai début de phrase
        if (text.length >= 6) for (const k of miss) parts.push(`<button type="button" class="rw-ghost" data-key="${k}">${icon("plus")}${esc(MISSING_LABEL[k])}</button>`);
      }
      heard.innerHTML = parts.join("");
      shown = seen;
      heard.hidden = !parts.length;
      go.classList.toggle("ready", !!text && !missing().length && !disabled);
      go.setAttribute("aria-disabled", String(!text || !!missing().length || disabled));
      const n = missing().length;
      hint.textContent = !text ? "" : n ? `Il manque : ${missing().map(k => MISSING_LABEL[k]).join(", ")}` : "Entrée pour rédiger";
      renderPreview(f);
    }

    /* ---- aperçu : le prospect, et ce que la base NovaFlow apporte (recherche réelle dans la base) ---- */
    let kbKey = "", kbTimer = null, kbSeq = 0, personKey = "";
    function renderPreview(f) {
      const ready = !!(f.first_name && (f.company || f.role));
      preview.hidden = !ready;
      if (!ready) { personKey = ""; kbKey = ""; insightCard.hidden = true; return; }
      const sig = [f.first_name, f.last_name, f.role, f.company, f.city, f.sector].join("|");
      if (sig !== personKey) {
        personKey = sig;
        const who = [f.first_name, f.last_name].filter(Boolean).join(" ");
        const sub = [f.role, f.company].filter(Boolean).join(" · ");
        const where = [f.sector, f.city].filter(Boolean).join(" · ");
        personCard.innerHTML = `<h4>Prospect</h4><div class="rw-person">${avatar(f, "ini")}<div><b>${esc(who)}</b><small>${esc(sub)}</small>${where ? `<small>${esc(where)}</small>` : ""}</div></div>`;
      }
      const q = [f.sector, f.pain_points, f.role].filter(Boolean).join(" ").trim();
      if (!searchKb || !q || q === kbKey) return;
      kbKey = q; clearTimeout(kbTimer);
      insightCard.hidden = false; insightCard.classList.add("loading");
      if (!insightCard.innerHTML) insightCard.innerHTML = `<h4>${icon("book")}Dans votre base</h4><b>Recherche</b><p>Recherche d'une référence proche…</p>`;
      kbTimer = setTimeout(() => {
        const seq = ++kbSeq;
        searchKb(q).then(hits => { if (seq === kbSeq) renderInsight(hits || []); }).catch(() => { if (seq === kbSeq) insightCard.hidden = true; });
      }, 450);
    }
    function renderInsight(hits) {
      insightCard.classList.remove("loading");
      const ref = hits.find(h => /reference/i.test(h.source));
      const sector = hits.find(h => /secteur/i.test(h.source));
      if (!ref && !sector) { insightCard.hidden = true; return; }
      const line = (h, label) => ((h.text.split("\n").find(l => l.toLowerCase().startsWith(label)) || "").split(":").slice(1).join(":").trim());
      const nums = (t) => esc(t).replace(/(\d+(?:[.,]\d+)?\s?(?:%|jours?|h|heures?|fois)?)/g, '<span class="num">$1</span>');
      const prod = sector ? (sector.text.match(/Produit conseillé\s*:\s*([^.\n]+)/i) || [])[1] : "";
      let html = `<h4>${icon("book")}Référence la plus proche dans votre base</h4>`;
      if (ref) {
        const result = line(ref, "résultat") || line(ref, "result");
        html += `<b>${esc(ref.section)}</b><p>${result ? nums(result) : esc(ref.text.slice(0, 160))}</p>`;
      } else {
        html += `<b>${esc(sector.section)}</b><p>${esc(line(sector, "enjeux") || sector.text.slice(0, 160))}</p>`;
      }
      if (prod) html += `<span class="prod">${icon("spark")}Produit conseillé : <em>${esc(prod.trim())}</em></span>`;
      insightCard.innerHTML = html; insightCard.hidden = false;
      insightCard.style.animation = "none"; void insightCard.offsetWidth; insightCard.style.animation = "";
    }

    function update() {
      last = parse(input.value);
      paintMirror(); autosize(); renderHeard();
      root.classList.toggle("has-text", !!input.value.trim());
    }

    /* ---- correction en place d'une information ---- */
    function editInline(btn, key) {
      if (key === "language") { overrides.language = merged().language === "en" ? "fr" : "en"; renderHeard(); input.focus(); return; }
      if (key === "sector") return pickSector(btn);
      const f = merged();
      const current = key === "name" ? [f.first_name, f.last_name].filter(Boolean).join(" ") : (key === "first_name" ? "" : f[key] || "");
      const ph = key === "name" || key === "first_name" ? "Prénom Nom" : (LABELS[key] || MISSING_LABEL[key] || "").toLowerCase();
      const box = document.createElement("span");
      box.className = "rw-edit";
      box.innerHTML = `<input aria-label="${esc(ph)}" placeholder="${esc(ph)}" value="${esc(current)}">`;
      btn.replaceWith(box);
      const inp = box.firstElementChild;
      inp.style.width = Math.max(8, (current || ph).length + 2) + "ch";
      inp.focus(); inp.select();
      let done = false;
      const commit = (save) => {
        if (done) return; done = true;
        if (save) {
          const v = inp.value.trim();
          if (key === "name" || key === "first_name") {
            const [a, ...b] = v.split(/\s+/);
            overrides.first_name = a || ""; overrides.last_name = b.join(" ");
          } else overrides[key] = v;
        }
        renderHeard();
        const next = save && heard.querySelector(".rw-ghost");
        if (next && save) editInline(next, next.dataset.key); else input.focus();
      };
      inp.addEventListener("input", () => { inp.style.width = Math.max(8, inp.value.length + 2) + "ch"; });
      inp.addEventListener("keydown", (e) => {
        if (e.key === "Enter") { e.preventDefault(); commit(true); }
        if (e.key === "Escape") { e.preventDefault(); e.stopPropagation(); commit(false); }
      });
      inp.addEventListener("blur", () => commit(true));
    }
    function pickSector(btn) {
      closeMenu();
      const cur = merged().sector;
      const menu = document.createElement("div");
      menu.className = "rw-menu"; menu.setAttribute("role", "listbox"); menu.id = "rwMenu";
      menu.innerHTML = SECTOR_LIST.map(s => `<button type="button" role="option" aria-selected="${s === cur}">${esc(s)}</button>`).join("")
        + `<button type="button" class="rw-menu-clear" data-clear="1">Aucun secteur</button>`;
      document.body.appendChild(menu);
      const r = btn.getBoundingClientRect();
      menu.style.left = Math.min(r.left, innerWidth - menu.offsetWidth - 12) + "px";
      menu.style.top = (r.bottom + 6) + "px";
      menu.querySelector('[aria-selected="true"]')?.focus() || menu.firstElementChild.focus();
      menu.addEventListener("click", (e) => {
        const b = e.target.closest("button"); if (!b) return;
        overrides.sector = b.dataset.clear ? "" : b.textContent; closeMenu(); renderHeard(); input.focus();
      });
      menu.addEventListener("keydown", (e) => {
        const items = [...menu.querySelectorAll("button")], k = items.indexOf(document.activeElement);
        if (e.key === "ArrowDown") { e.preventDefault(); items[(k + 1) % items.length].focus(); }
        if (e.key === "ArrowUp") { e.preventDefault(); items[(k - 1 + items.length) % items.length].focus(); }
        if (e.key === "Escape") { e.preventDefault(); e.stopPropagation(); closeMenu(); btn.focus(); }
      });
      setTimeout(() => document.addEventListener("mousedown", outside), 0);
    }
    function outside(e) { if (!e.target.closest("#rwMenu")) closeMenu(); }
    function closeMenu() { el("rwMenu")?.remove(); document.removeEventListener("mousedown", outside); }

    heard.addEventListener("click", (e) => {
      const b = e.target.closest("button[data-key]"); if (!b || disabled) return;
      editInline(b, b.dataset.key);
    });

    /* ---- envoi ---- */
    function submit() {
      if (disabled) return;
      const text = input.value.trim();
      if (!text) { input.focus(); return; }
      const miss = missing();
      if (miss.length) {
        const ghost = heard.querySelector(".rw-ghost");
        heard.querySelectorAll(".rw-ghost").forEach(g => g.animate(
          [{transform: "translateX(0)"}, {transform: "translateX(-4px)"}, {transform: "translateX(4px)"}, {transform: "translateX(0)"}],
          {duration: 240, easing: "ease-out"}));
        if (ghost) editInline(ghost, ghost.dataset.key);
        return;
      }
      const prospect = merged();
      for (const k of FIELDS) prospect[k] = String(prospect[k] ?? "").trim();
      prospect.language = prospect.language === "en" ? "en" : "fr";
      onSubmit(prospect, text);
    }
    go.addEventListener("click", submit);
    // Une nouvelle phrase (champ vidé, ou début différent) efface les corrections de la précédente.
    let prevText = "";
    const sameBrief = (a, b) => {
      let pre = 0, suf = 0;
      while (pre < a.length && pre < b.length && a[pre] === b[pre]) pre++;
      while (suf < a.length - pre && suf < b.length - pre && a[a.length - 1 - suf] === b[b.length - 1 - suf]) suf++;
      return pre >= 3 || suf >= 3;   // une retouche garde le début ou la fin ; un collage remplace tout
    };
    input.addEventListener("input", () => {
      stopTyping();
      const t = input.value.trim();
      if (!t || (prevText && !sameBrief(prevText, t))) overrides = {};
      prevText = t;
      update();
    });
    input.addEventListener("scroll", () => { mirror.scrollTop = input.scrollTop; });
    input.addEventListener("keydown", (e) => {
      if (e.key === "Enter" && !e.shiftKey && !e.isComposing) { e.preventDefault(); submit(); }
    });
    /* Le halo dit ce que fait l'IA : au repos, à l'écoute (champ actif), en réflexion (rédaction). */
    function setHalo() {
      field.dataset.halo = disabled ? "think" : (document.activeElement === input || typingTimer) ? "listen" : "idle";
    }
    input.addEventListener("focus", () => { field.classList.add("focus"); setHalo(); });
    input.addEventListener("blur", () => { field.classList.remove("focus"); setHalo(); });

    /* ---- exemples : la phrase s'écrit sous les yeux, les puces apparaissent ---- */
    examples.innerHTML = EXAMPLES.map((t, k) => {
      const p = parse(t).fields;
      return `<button type="button" class="rw-ex" data-k="${k}">${avatar(p, "ini sm")}<span><b>${esc(p.first_name)} ${esc(p.last_name)}</b> · ${esc(p.company)}</span></button>`;
    }).join("");
    examples.addEventListener("click", (e) => {
      const b = e.target.closest(".rw-ex"); if (!b || disabled) return;
      typeOut(EXAMPLES[+b.dataset.k]);
    });
    function stopTyping() { if (typingTimer) { clearInterval(typingTimer); typingTimer = null; root.classList.remove("typing"); } }
    function typeOut(text) {
      stopTyping(); overrides = {}; input.focus();
      if (reduce()) { input.value = text; prevText = text; update(); return; }
      let i = 0; input.value = ""; prevText = ""; root.classList.add("typing"); update();
      typingTimer = setInterval(() => {
        i = Math.min(text.length, i + 2);
        input.value = text.slice(0, i); update();
        input.setSelectionRange(i, i);
        if (i >= text.length) { prevText = text; stopTyping(); }
      }, 16);
    }

    /* ---- fichier CSV déposé n'importe où sur l'écran d'ouverture ---- */
    let depth = 0;
    const isFile = (e) => [...(e.dataTransfer?.types || [])].includes("Files");
    root.addEventListener("dragenter", (e) => { if (!isFile(e)) return; e.preventDefault(); depth++; root.classList.add("drag"); });
    root.addEventListener("dragover", (e) => { if (isFile(e)) e.preventDefault(); });
    root.addEventListener("dragleave", () => { depth = Math.max(0, depth - 1); if (!depth) root.classList.remove("drag"); });
    root.addEventListener("drop", (e) => {
      if (!isFile(e)) return; e.preventDefault(); depth = 0; root.classList.remove("drag");
      const f = e.dataTransfer.files[0]; if (f) onFile(f);
    });
    waiting.addEventListener("click", (e) => { if (e.target.closest("a")) { e.preventDefault(); onOpenQueue(); } });
    el("rwLinkedIn")?.addEventListener("click", () => onLinkedIn && onLinkedIn());

    update();

    /* ---- API publique du composant ---- */
    return {
      focus() { setTimeout(() => input.focus({preventScroll: true}), 30); },
      reset() { stopTyping(); overrides = {}; prevText = ""; input.value = ""; update(); },
      /** Préremplit la phrase à partir d'un prospect existant (ex. brouillon ouvert depuis la liste). */
      setFromProspect(p) {
        stopTyping();
        const who = [p.first_name, p.last_name].filter(Boolean).join(" ");
        const en = p.language === "en";
        let s = who;
        if (p.role) s += `, ${p.role}`;
        if (p.company) s += en ? ` at ${p.company}` : ` chez ${p.company}`;
        if (p.city) s += en ? ` in ${p.city}` : ` à ${p.city}`;
        s += ".";
        if (p.pain_points) s += " " + cap(p.pain_points) + ".";
        if (p.notes) s += " " + cap(p.notes) + (/[.!?]$/.test(p.notes) ? "" : ".");
        input.value = s; prevText = s;
        last = parse(s);
        // les valeurs d'origine priment : la phrase reconstruite peut être relue autrement
        overrides = {};
        for (const k of FIELDS) if (p[k] && p[k] !== last.fields[k]) overrides[k] = p[k];
        update();
      },
      setDisabled(on) { disabled = on; input.readOnly = on; root.classList.toggle("busy", on); setHalo(); renderHeard(); },
      setKnowledge(chunks, ok) {
        knows.textContent = !ok ? "Le modèle est indisponible pour l'instant : vous pouvez préparer la demande, la rédaction reprendra quand il sera prêt."
          : chunks ? null
          : "Je m'appuie sur votre base NovaFlow : offres, prix et références clients.";
        if (ok && chunks) knows.innerHTML = `Je m'appuie sur votre base NovaFlow : <b>${Number(chunks)}</b> extraits sur les offres, les prix et les références clients.`;
        knows.classList.toggle("bad", !ok);
      },
      setWaiting(n) {
        waiting.innerHTML = n ? `<a href="#inbox"><b>${Number(n)}</b> email${n > 1 ? "s" : ""} attend${n > 1 ? "ent" : ""} votre relecture${icon("arrow")}</a>` : "";
        waiting.hidden = !n;
      },
      /** Écrit un exemple sous les yeux de l'utilisateur (bouton « Voir un exemple » de l'accueil). */
      demo(k = 0) { typeOut(EXAMPLES[k % EXAMPLES.length]); },
      /** Remplace la phrase (ex. profil LinkedIn collé) et relance l'analyse. */
      setText(t) { stopTyping(); overrides = {}; input.value = String(t || ""); prevText = input.value.trim(); update(); input.focus(); },
      get text() { return input.value; },
    };
  }

  return {parse, mount, SECTORS: SECTOR_LIST, REQUIRED, FIELDS};
});
