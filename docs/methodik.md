# Methodik

Stand v3, 25.10.2026. Maßgeblich sind die Schwellen im Regel-Register `src/fruehwarn/regeln.py` und
der Code in `src/fruehwarn/berechnung.py`; dieses Dokument fasst sie zusammen. Der Test
`tests/test_regeln.py` prüft, dass die Schwellen in den Tabellen unten mit dem Register übereinstimmen.

## Indikatoren und Ampelregeln

Jeder Indikator wird mit dem Veröffentlichungsverzug ausgewertet, mit dem er tatsächlich bekannt wird:
Sahm 37 Tage, Buffett 165, Margin Debt 50, EBP 35, OECD 45, Baugenehmigungen 48.

### Stabilität (Konjunktur und Finanzstress)

| Indikator | Rot | Gelb |
|---|---|---|
| Zinskurve 10J–3M (Monatsmittel) | < 0 | < 0,5 Pp. oder Inversion endete vor < 12 Monaten |
| Hochzins-Aufschlag | ≥ 6 % oder +1,5 Pp. ggü. 6-Monats-Tief | ≥ 4,5 % oder +0,75 Pp. |
| Sahm-Regel | ≥ 0,5 | ≥ 0,3 |
| Erstanträge (4-Wochen-Schnitt) | ≥ 15 % über 52-Wochen-Tief | ≥ 10 % darüber oder > 5 % über Vorjahr |
| NFCI | > 0 | > −0,3 oder +0,2 in 13 Wochen |
| S&P 500 ggü. 200-Tage-Linie | < −3 % | < 0 % |

### Überhitzung (Bewertung und Spekulation)

| Indikator | Rot | Gelb |
|---|---|---|
| Shiller-KGV | ≥ 30 | ≥ 20 |
| Buffett-Indikator | ≥ 150 % BIP | ≥ 100 % |
| Margin Debt ggü. Vorjahr | ≥ 40 % | ≥ 20 % |

### Ergänzend (nicht in der Ampel)

Excess Bond Premium (rot > 0,5, gelb > 0), Baugenehmigungen ggü. Vorjahr (rot ≤ −20 %, gelb ≤ −10 %),
OECD-Frühindikator (rot: unter 100 und fallend).

### Stimmung (Angst-und-Gier-Index, 0–100)

- Acht Bausteine: Momentum, VIX ggü. 50-Tage-Schnitt, VIX-Kurve, Junk-Nachfrage, sichere Häfen,
  Put-Call (10 Tage), Marktbreite (RSP/SPY, 13 Wochen) und AAII.
- Die ersten sieben gehen als Perzentilrang der letzten zwei Jahre ein. AAII wird skaliert: der
  langfristige Schnitt (+6) ergibt 50, ±30 Punkte ergeben 0 bzw. 100.
- Der Index ist der Mittelwert, sobald mindestens fünf Bausteine vorliegen.
- Status: rot > 75; gelb > 55 oder < 25.

### Säulen und Gesamtampel

- **Säule:** rot ab 2 roten Indikatoren; gelb bei 1 rotem oder mindestens 2 gelben.
- **Gesamt rot:** wenn die Stabilität rot ist, oder wenn mindestens ein Stressindikator rot ist und
  zugleich die Überhitzung rot oder die Stimmung über 75 liegt. Bewertung allein ergibt nie Rot.
- **Gesamt gelb:** wenn die Stabilität gelb ist, die Überhitzung rot ist oder die Stimmung extrem ist.

## Korrekturrisiko

- **Ziel:** Wahrscheinlichkeit, dass der S&P 500 (Monatsschnitte) binnen 12 Monaten um mindestens
  10 % bzw. 20 % fällt.
- **Zustand:** Anzahl roter Stressindikatoren auf Monatsbasis seit 1973 (0, 1, 2 oder 3+). Dafür
  werden die Stabilitätsregeln mit langen Ersatzreihen nachgebaut:
  - Zinskurve aus GS10 − TB3MS
  - Kredit aus Baa − GS10 bzw. BAA10Y, Anstieg ≥ 0,5 Pp. in 6 Monaten
- **Schätzung:** historische Häufigkeit eines Rückgangs je Zustand, mit 8 Pseudo-Monaten zum
  Gesamtdurchschnitt geglättet.
- **Echtzeit-Test ab 1985:** Jeder Monat wird nur mit Ergebnissen geschätzt, die damals schon
  feststanden (bis t − 12 Monate). 490 Testmonate:

| Ziel | AUC | Brier-Skill ggü. Durchschnitt | Urteil |
|---|---|---|---|
| Rückgang ≥ 20 % | 0,74 | +9 % | brauchbar |
| Rückgang ≥ 10 % | 0,54 | +4 % | knapp besser als der Durchschnitt |

- **Kalibrierung ≥ 10 %** (Prognose vs. eingetreten):

| Zustand | Prognose | Eingetreten |
|---|---|---|
| 0 rot | 11 % | 12 % |
| 1 rot | 22 % | 19 % |
| 2 rot | 21 % | 26 % |
| 3+ rot | 38 % | 44 % |

- **Verworfen:** eine logistische Regression mit allen Indikatoren als stetige Größen. Im
  Echtzeit-Test lag sie bei AUC 0,54 und Brier-Skill −9 %. CAPE und das Niveau der Zinskurve
  verschlechterten die Prognose wegen jahrzehntelanger Drift. Der Prototyp liegt in `research/modell.py`.
- **Bewertung nur als Hinweis:**
  - Ohne Stresssignal folgte bei Überhitzung in 27 % der Monate ein Rückgang ≥ 10 % (n = 66),
    sonst in 8 % (n = 200).
  - Im Echtzeit-Test war dieser Effekt nicht stabil. Er geht deshalb nicht in die Prozentzahl ein,
    das Dashboard nennt ihn aber.

## Bewährung der Indikatoren

Rücktest auf Monatsbasis gegen S&P-500-Einbrüche und NBER-Rezessionen (`research/backtest.py`), plus
Studienlage (`research/literatur.json`). Ergebnis in `research/ergebnisse/bewertung.json`:

- ★★★: Zinskurve 10J–3M
- ★★☆: Erstanträge, NFCI, EBP, Margin Debt, 200-Tage-Linie, Baugenehmigungen, Gesamtampel
- ★☆☆: Hochzins-Aufschlag, Sahm, CAPE, Buffett, VIX-Kurve, Put-Call, Marktbreite, OECD-CLI, AAII,
  Angst-und-Gier-Index
- Verworfen: 10J–2J, VIX > 30, VIX < 13, Konsumklima

## Grenzen

- Wenige unabhängige Krisen seit 1973. Alle Prozentwerte sind grobe historische Häufigkeiten.
- Rückgänge werden auf Monatsschnitten gemessen; intraday fallen sie größer aus.
- Rücktests nutzen revidierte Daten. Echte Echtzeitdaten sammelt die Datenbank erst ab jetzt
  (`beobachtung_revision`, `stand_*`).
- Nicht frei verfügbar: CNN Fear & Greed, Conference Board LEI, AAII-Historie vor Mai 2026,
  echte Marktbreite (Anteil der Aktien über der 200-Tage-Linie).
