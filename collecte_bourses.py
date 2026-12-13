#!/usr/bin/env python3
"""Veille des bourses de master et doctorat en production animale -> bourses.json

Usage : python collecte_bourses.py

Sources :
  - feeds.txt        : une URL de flux RSS/Atom par ligne (# = commentaire)
  - recurrentes.json : bourses connues qui reviennent chaque année (liens officiels)

Le fichier bourses.json est cumulatif : une bourse trouvée un jour reste listée
les jours suivants, même si elle a quitté le flux RSS. Elle est retirée 30 jours
après sa date limite, ou 90 jours après sa dernière apparition si sa date limite
est inconnue.

Aucune dépendance externe (bibliothèque standard uniquement).
"""
import hashlib, json, re, sys, urllib.request
import xml.etree.ElementTree as ET
from datetime import date, timedelta
from html import unescape
from pathlib import Path
from urllib.parse import parse_qs, urlencode, urlparse, urlunparse

# --- Réglages -----------------------------------------------------------------

GARDER_APRES_CLOTURE = 30   # jours de conservation après la date limite
GARDER_SANS_DATE = 90       # jours de conservation d'une entrée sans date limite
TAILLE_MAX = 5_000_000      # octets lus au plus par flux

# Mots qui signalent un financement.
FINANCEMENT = re.compile(
    r"bourse|scholarship|fellowship|stipend|funded|financement|allocation|\bgrants?\b|"
    r"fulbright|erasmus|eiffel|daad|mext|csc|gks|chevening|contrat doctoral", re.I)

# Pertinence pour la production animale : (expression, poids).
DOMAINE = [
    (r"zootechn|animal (?:science|production|husbandry|nutrition|breeding|genetics|health|welfare)|"
     r"sciences? animales?|production animale|productions animales|nutrition animale|santé animale|"
     r"sante animale|bien-être animal|livestock|élevage|elevage|ruminant|cattle|bovin|ovin|caprin|"
     r"dairy|laiti|poultry|avicult|volaille|swine|porcin|aquacult|pisciculture|fish farming|"
     r"veterinar|vétérinaire|veterinaire|feed (?:science|technology)|alimentation animale|"
     r"one health|ILRI|camel|dromadaire|apicult", 3),
    (r"agricultur|agronom|agri-?food|agroalimentaire|food security|sécurité alimentaire|"
     r"securite alimentaire|food systems|rural development|développement rural|CGIAR|"
     r"life sciences|sciences de la vie|biotechnolog", 1),
]
TOUS_DOMAINES = re.compile(
    r"all (?:fields|disciplines|subjects|areas)|any (?:field|discipline)|tous (?:les )?domaines|"
    r"toutes (?:les )?disciplines|all academic fields|open to all fields", re.I)

NIVEAUX = [
    ("Doctorat", re.compile(r"ph\.?d|doctora|doctoral|thèse|these de doctorat", re.I)),
    ("Master", re.compile(r"master|msc|m\.sc|postgraduate|graduate study|mastère", re.I)),
    ("Postdoc", re.compile(r"post-?doc", re.I)),
]
LICENCE_SEULE = re.compile(r"undergraduate|bachelor|licence", re.I)

ELIGIBLE = re.compile(
    r"maroc|morocc|afri(?:ca|que)|developing countr|pays en (?:voie de )?développement|"
    r"low[- ]and middle[- ]income|lmic|international students|étudiants internationaux|"
    r"all countries|tous les pays|all nationalities|toutes nationalités|mena|north africa|"
    r"afrique du nord|maghreb|francophone|OIC member|non-eu", re.I)
NON_ELIGIBLE = re.compile(
    r"(?:only|exclusively) (?:for|open to) (?:eu|us|uk|european|american|british)|"
    r"(?:eu|us|uk) citizens only|réservée? aux ressortissants (?:de l'ue|français|européens)", re.I)

PAYS = {
    "France": r"france|french|français|francaise",
    "Allemagne": r"germany|german|allemagne|deutschland",
    "Pays-Bas": r"netherlands|dutch|pays-bas|wageningen",
    "Belgique": r"belgi",
    "Suisse": r"switzerland|suisse|swiss",
    "Royaume-Uni": r"united kingdom|\buk\b|britain|england|scotland|royaume-uni",
    "Irlande": r"ireland|irlande",
    "Espagne": r"spain|spanish|espagne",
    "Italie": r"italy|italian|italie",
    "Portugal": r"portugal",
    "Hongrie": r"hungar|hongrie",
    "Autriche": r"austria|autriche",
    "Suède": r"sweden|swedish|suède",
    "Norvège": r"norway|norweg|norvège",
    "Danemark": r"denmark|danish|danemark",
    "Finlande": r"finland|finlande",
    "Turquie": r"turkey|türkiye|turkiye|turquie",
    "États-Unis": r"united states|\busa\b|u\.s\.|états-unis|etats-unis|american",
    "Canada": r"canada|canadian",
    "Australie": r"australia|australie",
    "Nouvelle-Zélande": r"new zealand|nouvelle-zélande",
    "Chine": r"china|chinese|chine",
    "Japon": r"japan|japanese|japon",
    "Corée du Sud": r"korea|corée",
    "Kenya": r"kenya",
    "Afrique du Sud": r"south africa|afrique du sud",
    "Maroc": r"maroc|morocco",
    "Europe": r"erasmus mundus|europe|european union|union européenne",
}

LIMITE = re.compile(r"deadline|date limite|avant le|jusqu['’]au|closing|clôture|cloture|apply by|due|closes?", re.I)
MOIS = {m: i + 1 for i, ms in enumerate([
    "janvier january jan", "février fevrier february feb", "mars march mar", "avril april apr",
    "mai may", "juin june jun", "juillet july jul", "août aout august aug",
    "septembre september sep sept", "octobre october oct", "novembre november nov",
    "décembre decembre december dec"]) for m in ms.split()}

# --- Outils texte -------------------------------------------------------------

def tag(e): return e.tag.split("}")[-1]

def nettoyer(txt):
    """Retire les balises HTML et les espaces superflus."""
    txt = unescape(re.sub(r"<[^>]+>", " ", txt or ""))
    return re.sub(r"\s+", " ", unescape(txt)).strip()

def lien_propre(url):
    """Suit les redirections Google (google.com/url?url=…) et retire les paramètres de suivi."""
    url = (url or "").strip()
    u = urlparse(url)
    if u.netloc.endswith("google.com") and u.path == "/url":
        q = parse_qs(u.query)
        cible = (q.get("url") or q.get("q") or [""])[0]
        if cible: u = urlparse(cible)
    q = [(k, v) for k, vs in parse_qs(u.query).items() for v in vs
         if not k.lower().startswith("utm_") and k.lower() not in SUIVI]
    return urlunparse((u.scheme, u.netloc, u.path, "", urlencode(q), ""))

SUIVI = {"fbclid", "gclid", "ct", "cd", "usg", "ved", "sa"}

def cle_titre(t):
    return re.sub(r"[^a-z0-9]+", "", t.lower())[:80]

def ident(lien):
    return hashlib.sha1(lien.encode("utf-8")).hexdigest()[:12]

# --- Analyse ------------------------------------------------------------------

def dates(txt):
    for j, m, a in re.findall(r"\b(\d{1,2})(?:er|st|nd|rd|th)?\s+([a-zéûè]+)\.?,?\s+(20\d\d)\b", txt, re.I):
        if m.lower() in MOIS: yield int(a), MOIS[m.lower()], int(j)
    for m, j, a in re.findall(r"\b([A-Za-zéû]+)\.?\s+(\d{1,2})(?:st|nd|rd|th)?,?\s+(20\d\d)\b", txt):
        if m.lower() in MOIS: yield int(a), MOIS[m.lower()], int(j)
    for a, m, j in re.findall(r"\b(20\d\d)-(\d\d)-(\d\d)\b", txt): yield int(a), int(m), int(j)
    for j, m, a in re.findall(r"\b(\d{1,2})/(\d{1,2})/(20\d\d)\b", txt): yield int(a), int(m), int(j)

def cloture(txt, aujourdhui):
    """Première date future située juste après un mot comme « deadline ». Sinon ''."""
    for k in LIMITE.finditer(txt):
        for a, m, j in dates(txt[k.start():k.end() + 80]):
            try: d = date(a, m, j)
            except ValueError: continue
            if d >= aujourdhui: return d.isoformat()
    return ""

def domaine(txt):
    """Score de pertinence production animale et libellé du domaine."""
    score = sum(p for rx, p in DOMAINE if re.search(rx, txt, re.I))
    if score >= 3: return score, "Production animale"
    if score >= 1: return score, "Agriculture / sciences de la vie"
    if TOUS_DOMAINES.search(txt): return 1, "Tous domaines"
    return 0, ""

def niveau(txt):
    n = [nom for nom, rx in NIVEAUX if rx.search(txt)]
    if "Master" in n and "Doctorat" in n: return "Master / Doctorat"
    if n: return n[0]
    return "" if LICENCE_SEULE.search(txt) else "Non précisé"

def eligibilite(txt):
    if NON_ELIGIBLE.search(txt): return "Peu probable"
    if ELIGIBLE.search(txt): return "Probable"
    return "À vérifier"

def pays(txt):
    trouves = [p for p, rx in PAYS.items() if p != "Maroc" and re.search(rx, txt, re.I)]
    return trouves[0] if len(trouves) == 1 else (", ".join(trouves[:2]) if trouves else "")

def statut_auto(ouv, clo, aujourdhui):
    """a_venir, ouverte, fermee ou inconnu, d'après les dates."""
    if clo and date.fromisoformat(clo) < aujourdhui: return "fermee"
    if ouv and date.fromisoformat(ouv) > aujourdhui: return "a_venir"
    if clo: return "ouverte"
    return "inconnu"

# --- Flux ---------------------------------------------------------------------

def entrees(racine):
    for e in racine.iter():
        if tag(e) in ("item", "entry"):
            d = {}
            for c in e:
                d.setdefault(tag(c), "".join(c.itertext()))
            lien = (d.get("link") or "").strip()
            if not lien:
                lien = next((c.get("href") for c in e if tag(c) == "link" and c.get("href")), "")
            yield d.get("title", ""), lien, d.get("description") or d.get("summary") or d.get("content") or ""

def analyser_flux(contenu, source, aujourdhui):
    """Transforme le XML d'un flux en liste de bourses pertinentes."""
    out = []
    for titre, lien, desc in entrees(ET.fromstring(contenu)):
        titre, lien = nettoyer(titre), lien_propre(lien)
        texte = titre + " . " + nettoyer(desc)
        if not titre or not lien or not FINANCEMENT.search(texte): continue
        score, dom = domaine(texte)
        niv = niveau(texte)
        if score == 0 or not niv: continue
        clo = cloture(texte, aujourdhui)
        out.append({
            "id": ident(lien), "type": "veille", "nom": titre[:160], "lien": lien,
            "source": urlparse(source).netloc, "pays": pays(texte), "niveau": niv,
            "domaine": dom, "score": score, "eligibilite_maroc": eligibilite(texte),
            "ouverture": "", "cloture": clo, "verifie": False,
            "notes": "Date limite détectée automatiquement, à vérifier" if clo else "Date limite non détectée, à compléter",
            "extrait": nettoyer(desc)[:300],
        })
    return out

def telecharger(url):
    req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0 (veille-bourses)"})
    if urlparse(url).scheme != "https":
        raise ValueError("seuls les flux https sont acceptés")
    with urllib.request.urlopen(req, timeout=25) as r:
        contenu = r.read(TAILLE_MAX + 1)
    if len(contenu) > TAILLE_MAX:
        raise ValueError("flux trop volumineux")
    return contenu

# --- Fusion -------------------------------------------------------------------

def fusionner(anciennes, nouvelles, aujourdhui):
    """Cumule les entrées de veille : garde l'historique, met à jour ce qui a changé."""
    par_id = {b["id"]: b for b in anciennes if b.get("type") == "veille" and b.get("id")}
    par_titre = {cle_titre(b["nom"]): b["id"] for b in par_id.values()}
    j = aujourdhui.isoformat()
    for n in nouvelles:
        bid = n["id"] if n["id"] in par_id else par_titre.get(cle_titre(n["nom"]))
        if bid:
            b = par_id[bid]
            b["vu_le"] = j
            if n["cloture"] and not b.get("cloture"):
                b["cloture"], b["notes"] = n["cloture"], n["notes"]
            for k in ("score", "domaine", "eligibilite_maroc"):
                b[k] = n[k]
        else:
            n["detecte_le"] = n["vu_le"] = j
            par_id[n["id"]] = n
            par_titre[cle_titre(n["nom"])] = n["id"]
    garde = []
    for b in par_id.values():
        clo = b.get("cloture")
        if clo and date.fromisoformat(clo) < aujourdhui - timedelta(days=GARDER_APRES_CLOTURE): continue
        if not clo and date.fromisoformat(b.get("vu_le", j)) < aujourdhui - timedelta(days=GARDER_SANS_DATE): continue
        # Barre de Gantt : sans date d'ouverture connue, elle part du jour de détection.
        if clo and not b.get("ouverture"): b["ouverture"] = min(b.get("detecte_le", j), clo)
        garde.append(b)
    return garde

def decaler_un_an(iso):
    d = date.fromisoformat(iso)
    try: return d.replace(year=d.year + 1).isoformat()
    except ValueError: return d.replace(year=d.year + 1, day=28).isoformat()

def recurrentes(liste, aujourdhui):
    """Bourses annuelles : si le cycle connu est passé, on projette le suivant (à vérifier)."""
    out = []
    for r in liste:
        b = dict(r, type="recurrente", id="r-" + ident(r["lien"] + r["nom"]),
                 score=3 if "animal" in r.get("domaine", "").lower() else 1,
                 eligibilite_maroc=r.get("eligibilite_maroc", "Probable"))
        decale, pas = False, int(r.get("tous_les_n_ans", 1))
        while b.get("cloture") and date.fromisoformat(b["cloture"]) < aujourdhui:
            for _ in range(pas):
                b["cloture"] = decaler_un_an(b["cloture"])
                if b.get("ouverture"): b["ouverture"] = decaler_un_an(b["ouverture"])
            decale = True
        if decale:
            b["verifie"] = False
            b["notes"] = "Dates projetées depuis le cycle précédent, à confirmer. " + r.get("notes", "")
        out.append(b)
    return out

# --- Programme ----------------------------------------------------------------

def lire_json(p, defaut):
    try: return json.loads(Path(p).read_text(encoding="utf-8"))
    except (OSError, ValueError): return defaut

def main(aujourdhui=None):
    aujourdhui = aujourdhui or date.today()
    f = Path("feeds.txt")
    if not f.exists():
        sys.exit("Créez feeds.txt avec une URL de flux RSS par ligne.")
    flux = [l.strip() for l in f.read_text(encoding="utf-8").splitlines() if l.strip() and not l.startswith("#")]
    nouvelles, echecs = [], 0
    for url in flux:
        try:
            trouvees = analyser_flux(telecharger(url), url, aujourdhui)
        except Exception as e:
            echecs += 1
            print(f"[échec] {url} : {e}")
            continue
        nouvelles += trouvees
        print(f"[ok] {url} : {len(trouvees)} bourse(s) pertinente(s)")
    if flux and echecs == len(flux):
        sys.exit("Aucun flux n'a pu être lu : bourses.json n'est pas modifié.")
    anciennes = lire_json("bourses.json", [])
    veille = fusionner(anciennes if isinstance(anciennes, list) else [], nouvelles, aujourdhui)
    toutes = recurrentes(lire_json("recurrentes.json", []), aujourdhui) + veille
    for b in toutes:
        b["statut_auto"] = statut_auto(b.get("ouverture"), b.get("cloture"), aujourdhui)
    toutes.sort(key=lambda b: (b.get("cloture") or "9999", -b.get("score", 0)))
    Path("bourses.json").write_text(json.dumps(toutes, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"{len(toutes)} entrée(s) dans bourses.json ({len(veille)} de veille, {len(toutes) - len(veille)} récurrentes)")

if __name__ == "__main__":
    main()
