"""Lab: testet die Scout-Regel an vergangenen Kursen. Handelt NIE."""
from bisect import bisect_right
from datetime import datetime
from scout import regeln, kerzen, pruefe, melde

SLIPPAGE = 0.0005   # SCHÄTZUNG: 0,05 % schlechterer Kurs bei Einstieg und Stop

def teste(std, m15, r, variante):
    trades, offen = [], None
    zeiten = [x["t"] for x in std]
    for i in range(96, len(m15)):
        x = m15[i]
        if offen:
            e, stop, ziel, groesse = offen
            aus = None
            if x["l"] <= stop:              # bei Stop UND Ziel in einer Kerze zählt der Stop
                aus = min(stop, x["h"]) * (1 - SLIPPAGE)
            elif x["h"] >= ziel:
                aus = ziel
            if aus:
                trades.append((x["t"], groesse * (aus / e - 1 - r["gebuehren_prozent"] / 100)))
                offen = None
            continue
        h = std[:bisect_right(zeiten, x["t"])][-80:]   # nur damals bekannte Kerzen
        s = pruefe(h, m15[i-95:i+1], r)
        if s:
            e, stop = s[0] * (1 + SLIPPAGE), s[1]
            ziel = e * (1 + r["ziel_a_prozent"] / 100) if variante == "A" else e + r["ziel_b_faktor"] * (e - stop)
            abstand = (e - stop) / e * 100
            risiko = r["spielgeld_konto"] * r["risiko_prozent"] / 100
            groesse = min(risiko / ((abstand + r["gebuehren_prozent"]) / 100),
                          r["spielgeld_konto"] * r["max_hebel"])
            offen = (e, stop, ziel, groesse)
    return trades

def bericht(name, trades):
    summe = spitze = rueckgang = serie = laengste = 0
    for _, p in sorted(trades):
        summe += p
        spitze = max(spitze, summe)
        rueckgang = max(rueckgang, spitze - summe)
        serie = serie + 1 if p <= 0 else 0
        laengste = max(laengste, serie)
    gewinner = sum(p > 0 for _, p in trades)
    quote = f"{100 * gewinner / len(trades):.0f} %" if trades else "-"
    return (f"**Ziel {name}:** {len(trades)} Trades, Trefferquote {quote}, Ergebnis {summe:+.2f}, "
            f"größter Rückgang {rueckgang:.2f}, längste Verlustserie {laengste}")

def main():
    r = regeln()
    daten = {c.strip(): (kerzen(c.strip(), "1h", 60, 5000), kerzen(c.strip(), "15m", 15, 5000))
             for c in r["coins"].split(",")}
    tag = lambda t: datetime.fromtimestamp(t / 1000).strftime("%d.%m.%Y")
    m = next(iter(daten.values()))[1]
    zeilen = [f"🧪 LAB: {', '.join(daten)}, {tag(m[0]['t'])} bis {tag(m[-1]['t'])} (Quelle Hyperliquid)",
              f"Spielgeld {r['spielgeld_konto']:.0f}, mit geschätzten Gebühren und Slippage, ohne Funding"]
    for v in "AB":
        zeilen.append(bericht(v, [t for std, m15 in daten.values() for t in teste(std, m15, r, v)]))
    zeilen.append("Unter 30 Trades ist das Ergebnis nicht aussagekräftig.")
    melde("\n".join(zeilen))

if __name__ == "__main__":
    main()
