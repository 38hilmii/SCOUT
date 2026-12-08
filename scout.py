"""Scout: beobachtet und meldet. Er handelt NIE und kennt keine Börsenschlüssel."""
import json, os, sys, time, urllib.request
from datetime import datetime
from zoneinfo import ZoneInfo

def regeln():
    r = {}
    for z in open("regeln.txt", encoding="utf-8"):
        z = z.split("#")[0].strip()
        if "=" in z:
            k, v = [x.strip() for x in z.split("=", 1)]
            r[k] = v if k == "coins" else float(v)
    return r

def post(url, daten):
    req = urllib.request.Request(url, json.dumps(daten).encode(),
          {"Content-Type": "application/json", "User-Agent": "Scout/1.0"})
    with urllib.request.urlopen(req, timeout=20) as a:
        return a.read()

def melde(text):
    print(text)
    post(os.environ["DISCORD_WEBHOOK"], {"content": text})

def kerzen(coin, intervall, minuten, anzahl):
    jetzt = int(time.time() * 1000)
    roh = json.loads(post("https://api.hyperliquid.xyz/info", {"type": "candleSnapshot",
        "req": {"coin": coin, "interval": intervall,
                "startTime": jetzt - anzahl * minuten * 60000, "endTime": jetzt}}))
    k = [{"t": x["T"], "h": float(x["h"]), "l": float(x["l"]), "c": float(x["c"])}
         for x in roh if x["T"] < jetzt]          # nur abgeschlossene Kerzen
    if not k or jetzt - k[-1]["t"] > (minuten + 5) * 60000:
        raise RuntimeError(f"{coin} {intervall}: Kursdaten veraltet oder leer")
    return k

def pruefe(std, m15, r):
    n = int(r["durchschnitt_kerzen"])
    c = [x["c"] for x in std]
    if len(c) < n + 3:
        return None
    sma, frueher = sum(c[-n:]) / n, sum(c[-n-3:-3]) / n
    if not (c[-1] > sma > frueher):
        return None
    k = m15[-96:]                                   # letzte 24 Stunden
    ih = max(range(len(k) - 1), key=lambda i: k[i]["h"])
    if ih == 0 or ih >= len(k) - 2:
        return None
    hoch, tief = k[ih]["h"], min(x["l"] for x in k[:ih])
    if (hoch / tief - 1) * 100 < r["mindest_anstieg_prozent"]:
        return None
    anteil = lambda j: (hoch - min(x["l"] for x in k[ih+1:j+1])) / (hoch - tief) * 100
    dreht = lambda j: k[j]["c"] > k[j-1]["h"]
    letzte = len(k) - 1
    if not dreht(letzte) or k[letzte]["c"] >= hoch:
        return None
    if not r["ruecksetzer_min_prozent"] <= anteil(letzte) <= r["ruecksetzer_max_prozent"]:
        return None
    if any(dreht(j) and anteil(j) >= r["ruecksetzer_min_prozent"] for j in range(ih+2, letzte)):
        return None                                 # nur das erste Signal
    einstieg = k[letzte]["c"]
    stop = min(x["l"] for x in k[ih+1:]) * (1 - r["stop_puffer_prozent"] / 100)
    return einstieg, stop, k[letzte]["t"]

def main():
    r = regeln()
    test = os.environ.get("TEST") == "workflow_dispatch"
    gesehen = json.load(open("stand.json")) if os.path.exists("stand.json") else {}
    fehler = False
    for coin in [x.strip() for x in r["coins"].split(",")]:
        try:
            std, m15 = kerzen(coin, "1h", 60, 80), kerzen(coin, "15m", 15, 110)
            s = pruefe(std, m15, r)
            zeit = datetime.fromtimestamp(m15[-1]["t"] / 1000, ZoneInfo("Europe/Berlin"))
            stand = f"{coin} {m15[-1]['c']} (Hyperliquid, {zeit:%d.%m. %H:%M} deutsche Zeit)"
            if s and gesehen.get(coin) != s[2]:
                e, stop, t = s
                abstand = (e - stop) / e * 100
                risiko = r["spielgeld_konto"] * r["risiko_prozent"] / 100
                groesse = min(risiko / ((abstand + r["gebuehren_prozent"]) / 100),
                              r["spielgeld_konto"] * r["max_hebel"])
                melde(f"🔎 TEST-SIGNAL (kein Trade) {stand}\nEinstieg ca. {e:.2f} | Stop {stop:.2f} ({abstand:.2f} %)\n"
                      f"Ziel A {e*(1+r['ziel_a_prozent']/100):.2f} | Ziel B {e+r['ziel_b_faktor']*(e-stop):.2f}\n"
                      f"Spielgeld-Positionsgröße {groesse:.0f}")
                gesehen[coin] = t
            elif test:
                melde(f"✅ Scout verbunden. {stand}. Gerade kein Setup.")
            else:
                print("Kein neues Signal:", stand)
        except Exception as ex:
            fehler = True
            melde(f"⚠️ Scout-Fehler bei {coin}: {type(ex).__name__}: {str(ex)[:150]}")
    json.dump(gesehen, open("stand.json", "w"))
    sys.exit(1 if fehler else 0)

if __name__ == "__main__":
    main()
