# traffico-pavia
Monitoraggio dei tempi di percorrenza su alcune arterie tra Pavia e Milano, raccolti in tempo reale da TomTom nei giorni feriali.

## File
- `corridoi.csv` – i corridoi: ogni gruppo di righe con lo stesso nome è un corridoio, con i punti **in ordine di percorso**. Ogni coppia di punti consecutivi è un *pezzo*.
- `finestre.csv` – quando misurare ogni corridoio: giorni (`lun-ven`, `sab`, `lun,mer`…), ora di inizio e di fine **italiane**. Un corridoio può avere più righe.
- `pause.csv` – periodi in cui non si misura niente (date comprese, una riga per periodo), per esempio le feste.
- `appoggi.csv` – punti di appoggio dentro alcuni pezzi (corridoio, numero del pezzo, ordine, coordinate): obbligano TomTom a restare sulla strada misurata anche quando c'è coda. Non creano pezzi nuovi.
- `monitor.py` – il programma. Non va modificato per aggiungere tratti.
- `.github/workflows/raccolta.yml` – la sveglia: gira ogni 10 minuti nelle fasce di punta; è il programma a scegliere cosa misurare.
- `data/AAAA-MM.csv` – i dati raccolti, un file al mese.

## Corridoi
1 e 2 – due giri speculari a Pavia ovest (Stazione, Manzoni, Flarer, viale Abbiategrasso, biforcazione A53, Riviera);
3 – Golgi, Taramelli, Ferrata, A54, viale Abbiategrasso e ritorno; 4 – Golgi, Taramelli, A54, Cassinino e ritorno;
5 e 6 – SS35 Pavia – Cassinino – Borgarello – Certosa, nord e sud;
7 e 8 – Casarile – Binasco – A7 – Famagosta, nord e sud; 9 – accessi di Assago.

**Punti fissi:** coordinate, nomi e ordine dei 9 corridoi non si modificano. I corridoi nuovi si aggiungono solo in fondo ai file, con nomi nuovi.

## Note sui dati
- I pezzi che toccano un punto **[raccordo]** servono solo a chiudere l'anello: nelle analisi vanno scartati.
- Ogni misura è una richiesta TomTom per corridoio, qualunque sia il numero di pezzi. Le misure ripetute a meno di 11 minuti di distanza vengono saltate.
- La sveglia copre le fasce di punta sia con l'ora solare sia con la legale: non va toccata al cambio d'ora.
