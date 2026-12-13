#!/usr/bin/env python3
"""Collecte des bourses depuis des flux RSS/Atom -> bourses.json

Usage : python collecte_bourses.py
Les flux sont lus dans feeds.txt (une URL par ligne, # = commentaire).
Aucune dépendance externe (bibliothèque standard uniquement).
"""
import json, re, sys, urllib.request
import xml.etree.ElementTree as ET
from datetime import date
from html import unescape
from pathlib import Path

MOTS = re.compile(r"bourse|scholarship|fellowship|doctora|phd|stipend|funded|fulbright|erasmus|campus france|eiffel", re.I)
LIMITE = re.compile(r"deadline|date limite|avant le|jusqu['’]au|closing|clôture|cloture|apply by|due", re.I)
MOIS = {m: i + 1 for i, ms in enumerate([
    "janvier january", "février fevrier february", "mars march", "avril april", "mai may", "juin june",
    "juillet july", "août aout august", "septembre september", "octobre october", "novembre november",
    "décembre decembre december"]) for m in ms.split()}

def tag(e): return e.tag.split("}")[-1]

def entrees(racine):
    for e in racine.iter():
        if tag(e) in ("item", "entry"):
            d = {tag(c): (c.text or "") for c in e}
            lien = d.get("link", "").strip()
            if not lien:
                lien = next((c.get("href") for c in e if tag(c) == "link" and c.get("href")), "")
            yield d.get("title", "").strip(), lien, d.get("description") or d.get("summary") or d.get("content") or ""

def dates(txt):
    for j, m, a in re.findall(r"\b(\d{1,2})(?:er)?\s+([a-zéûè]+)\s+(20\d\d)\b", txt, re.I):
        if m.lower() in MOIS: yield date(int(a), MOIS[m.lower()], int(j))
    for m, j, a in re.findall(r"\b([A-Za-z]+)\s+(\d{1,2})(?:st|nd|rd|th)?,?\s+(20\d\d)\b", txt):
        if m.lower() in MOIS: yield date(int(a), MOIS[m.lower()], int(j))
    for a, m, j in re.findall(r"\b(20\d\d)-(\d\d)-(\d\d)\b", txt): yield date(int(a), int(m), int(j))
    for j, m, a in re.findall(r"\b(\d{1,2})/(\d{1,2})/(20\d\d)\b", txt): yield date(int(a), int(m), int(j))

def cloture(txt):
    """Première date future située juste après un mot comme 'deadline'. Sinon ''."""
    for k in LIMITE.finditer(txt):
        try:
            for d in dates(txt[k.start():k.end() + 80]):
                if d >= date.today(): return d.isoformat()
        except ValueError:
            pass
    return ""

def main():
    f = Path("feeds.txt")
    if not f.exists():
        sys.exit("Créez feeds.txt avec une URL de flux RSS par ligne.")
    flux = [l.strip() for l in f.read_text(encoding="utf-8").splitlines() if l.strip() and not l.startswith("#")]
    out, vus = [], set()
    p = Path("bourses.json")
    ancien = {}
    if p.exists():
        try: ancien = {x["lien"]: x.get("ouverture", "") for x in json.loads(p.read_text(encoding="utf-8"))}
        except Exception: pass
    for url in flux:
        try:
            req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
            racine = ET.fromstring(urllib.request.urlopen(req, timeout=20).read())
        except Exception as e:
            print(f"[échec] {url} : {e}")
            continue
        n = 0
        for titre, lien, desc in entrees(racine):
            texte = unescape(re.sub(r"<[^>]+>", " ", titre + " . " + desc))
            if not lien or lien in vus or not MOTS.search(texte): continue
            vus.add(lien); n += 1
            c = cloture(texte)
            out.append({"nom": titre[:120], "lien": lien, "pays": "", "niveau": "Master / Doctorat",
                        "ouverture": ancien.get(lien) or (date.today().isoformat() if c else ""), "cloture": c,
                        "statut": "surveiller", "verifie": False,
                        "notes": "Date limite détectée automatiquement, à vérifier" if c else "Date limite non détectée, à compléter"})
        print(f"[ok] {url} : {n} entrée(s) retenue(s)")
    p.write_text(json.dumps(out, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"{len(out)} entrée(s) écrites dans bourses.json")

if __name__ == "__main__":
    main()
