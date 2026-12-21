"""Raccolta dei tempi di percorrenza in tempo reale da TomTom.

corridoi.csv  -> i punti di ogni corridoio, in ordine di percorso
finestre.csv  -> quando misurare ogni corridoio (ora italiana)
Ogni esecuzione misura i corridoi che sono nella loro finestra e aggiunge
una riga per pezzo a data/AAAA-MM.csv.
TUTTI=1 misura tutti i corridoi a prescindere dall'ora (per le prove).
PROVA=1 non chiama TomTom: mostra solo cosa misurerebbe (con ORA_PROVA si simula un orario).
pause.csv     -> (facoltativo) periodi senza misure, date comprese (es. feste). TUTTI=1 misura comunque.
appoggi.csv   -> (facoltativo) punti di appoggio dentro alcuni pezzi: TomTom resta su quella strada
                 invece di deviare quando c'è coda. Stesso numero di richieste; se TomTom rifiuta, si misura come prima.
"""
import csv, json, os, sys, time, urllib.request
from collections import OrderedDict
from datetime import datetime, timezone
from zoneinfo import ZoneInfo

GIORNI = ["lun", "mar", "mer", "gio", "ven", "sab", "dom"]
MARGINE_MIN = 7  # tolleranza per i ritardi delle sveglie di GitHub

def leggi_csv(nome):
    with open(nome, newline="", encoding="utf-8") as f:
        return [r for r in csv.DictReader(f) if r[next(iter(r))].strip() and not r[next(iter(r))].startswith("#")]

def giorni_validi(spec):
    spec = spec.strip().lower()
    if "-" in spec:
        a, b = spec.split("-"); return GIORNI[GIORNI.index(a):GIORNI.index(b) + 1]
    return [g.strip() for g in spec.split(",")]

def minuti(hhmm):
    h, m = map(int, hhmm.split(":")); return h * 60 + m

adesso = datetime.now(timezone.utc).astimezone(ZoneInfo("Europe/Rome"))
if os.environ.get("ORA_PROVA"):  # es. "2026-11-25 07:00", solo per le prove
    adesso = datetime.strptime(os.environ["ORA_PROVA"], "%Y-%m-%d %H:%M").replace(tzinfo=ZoneInfo("Europe/Rome"))
oggi = GIORNI[adesso.weekday()]
ora = adesso.hour * 60 + adesso.minute
tutti = os.environ.get("TUTTI") == "1"
prova = os.environ.get("PROVA") == "1"

# periodi di pausa (pause.csv): in quei giorni non si misura niente
if os.path.exists("pause.csv") and not tutti:
    for r in leggi_csv("pause.csv"):
        if r["dal"].strip() <= f"{adesso:%Y-%m-%d}" <= r["al"].strip():
            print(f"{adesso:%Y-%m-%d %H:%M} - pausa ({r.get('motivo', '').strip() or 'senza motivo'}): nessuna misura")
            sys.exit(0)

corr = OrderedDict()
for r in leggi_csv("corridoi.csv"):
    corr.setdefault(r["corridoio"].strip(), []).append((r["punto"].strip(), float(r["lat"]), float(r["lon"])))

# punti di appoggio per pezzo: {corridoio: {n_pezzo: [(lat, lon), ...]}}
appoggi = {}
if os.path.exists("appoggi.csv"):
    for r in sorted(leggi_csv("appoggi.csv"), key=lambda r: (r["corridoio"], int(r["n_pezzo"]), int(r["ordine"]))):
        appoggi.setdefault(r["corridoio"].strip(), {}).setdefault(int(r["n_pezzo"]), []).append((float(r["lat"]), float(r["lon"])))
for nome in appoggi:
    if nome not in corr: print(f"ATTENZIONE: '{nome}' è in appoggi.csv ma non in corridoi.csv")

da_misurare = []
for r in leggi_csv("finestre.csv"):
    nome = r["corridoio"].strip()
    if nome not in corr:
        print(f"ATTENZIONE: '{nome}' è in finestre.csv ma non in corridoi.csv"); continue
    if oggi in giorni_validi(r["giorni"]) and minuti(r["inizio"]) - MARGINE_MIN <= ora <= minuti(r["fine"]) + MARGINE_MIN:
        if nome not in da_misurare: da_misurare.append(nome)
if tutti:
    da_misurare = list(corr)

# niente doppioni: se un'altra sveglia ha già misurato il corridoio da poco, questa lo salta.
# Di norma 11 minuti (in pratica una misura ogni 20); tra le 7:20 e le 7:45 solo 8, così si misura ogni 10
# (7:22, 7:32, 7:42) e il picco delle 7:30 non si perde.
ANTIDOPPIONE_MIN = 8 if 7 * 60 + 20 <= ora <= 7 * 60 + 45 else 11
fdati = f"data/{adesso:%Y-%m}.csv"
if os.path.exists(fdati) and not tutti:
    ultimo = {}
    with open(fdati, newline="", encoding="utf-8") as f:
        for r in csv.DictReader(f):
            if r["data"] == f"{adesso:%Y-%m-%d}":
                ultimo[r["corridoio"]] = max(ultimo.get(r["corridoio"], 0), minuti(r["ora_misura"][:5]))
    saltati = [n for n in da_misurare if n in ultimo and 0 <= ora - ultimo[n] < ANTIDOPPIONE_MIN]
    for n in saltati: print(f"{n}: già misurato alle {ultimo[n]//60:02d}:{ultimo[n]%60:02d}, salto")
    da_misurare = [n for n in da_misurare if n not in saltati]

print(f"{adesso:%Y-%m-%d %H:%M} ({oggi}) - corridoi da misurare: {da_misurare or 'nessuno'}")
if not da_misurare or prova:
    sys.exit(0)

KEY = os.environ.get("TOMTOM_KEY")
if not KEY:
    sys.exit("Manca il secret TOMTOM_KEY")

os.makedirs("data", exist_ok=True)
out = f"data/{adesso:%Y-%m}.csv"
nuovo = not os.path.exists(out)
righe = []
for nome in da_misurare:
    pts = corr[nome]
    loc = ":".join(f"{a:.7f},{b:.7f}" for _, a, b in pts)
    url = (f"https://api.tomtom.com/routing/1/calculateRoute/{loc}/json?key={KEY}"
           "&traffic=true&travelMode=car&routeType=fastest&computeTravelTimeFor=all")
    corpo = None
    if nome in appoggi:  # una voce per pezzo: vuota, oppure inizio + appoggi + fine del pezzo
        legs = []
        for i in range(len(pts) - 1):
            if i + 1 in appoggi[nome]:
                sp = [pts[i][1:]] + appoggi[nome][i + 1] + [pts[i + 1][1:]]
                legs.append({"supportingPoints": [{"latitude": a, "longitude": b} for a, b in sp]})
            else:
                legs.append({})
        corpo = json.dumps({"legs": legs}).encode()
    dati = None
    for tentativo in range(3):
        try:
            if corpo and tentativo < 2:
                req = urllib.request.Request(url, data=corpo, headers={"Content-Type": "application/json"})
            else:  # senza appoggi, o ultimo tentativo dopo un rifiuto: richiesta normale
                req = url
            dati = json.load(urllib.request.urlopen(req, timeout=30)); break
        except Exception as e:
            print(f"{nome}: tentativo {tentativo + 1} fallito: {e}"); time.sleep(5)
    if not dati:
        continue
    for i, leg in enumerate(dati["routes"][0]["legs"]):
        s = leg["summary"]
        righe.append([f"{adesso:%Y-%m-%d}", oggi, f"{adesso:%H:%M:%S}", nome, i + 1,
                      f"{pts[i][0]} → {pts[i + 1][0]}", s["lengthInMeters"], s["travelTimeInSeconds"],
                      s.get("historicTrafficTravelTimeInSeconds", ""), s.get("noTrafficTravelTimeInSeconds", ""),
                      s.get("trafficDelayInSeconds", ""), s["departureTime"][11:19]])
    time.sleep(0.5)

with open(out, "a", newline="", encoding="utf-8") as f:
    w = csv.writer(f)
    if nuovo:
        w.writerow(["data", "giorno", "ora_misura", "corridoio", "n_pezzo", "pezzo", "metri",
                    "reale_s", "storico_s", "libero_s", "ritardo_incidenti_s", "ora_inizio_pezzo"])
    w.writerows(righe)
print(f"{len(righe)} righe aggiunte a {out}")

# allarme: se c'era da misurare ma TomTom non ha risposto per nessun corridoio, il giro finisce in errore
# (GitHub manda la mail); se ne manca solo qualcuno, lo segnala nel log e i dati raccolti si salvano
mancanti = [n for n in da_misurare if not any(r[3] == n for r in righe)]
if mancanti:
    print(f"ATTENZIONE: nessuna risposta per {mancanti}")
if not righe:
    sys.exit("ERRORE: nessuna misura riuscita in questo giro")
