"""Finance et nouvelles, à chaque passage : chaque chiffre garde l'heure de SA source. Gratuit, sans clé, sans compte.
Si une source tombe, l'ancienne valeur reste avec son ancienne heure : la page la montre en retard, rien n'est maquillé."""
import datetime, email.utils, html, json, os, re, statistics, time, urllib.parse, urllib.request
import xml.etree.ElementTree as ET
from concurrent.futures import ThreadPoolExecutor

F = "data/finance.json"
BOURSE = [("or", "Or", "GC=F", "$"), ("petrole", "Pétrole", "CL=F", "$"), ("nasdaq", "Nasdaq", "^IXIC", ""), ("sp500", "Bourse américaine (S&P 500)", "^GSPC", ""),
          ("dollar", "Dollar américain (indice)", "DX-Y.NYB", ""), ("cad", "Un dollar US en canadien", "CAD=X", "$"), ("vix", "Nervosité de la bourse (VIX)", "^VIX", ""), ("taux10", "Taux américain 10 ans", "^TNX", "%")]
FLUX = [("Cointelegraph", "https://fr.cointelegraph.com/rss"), ("Cryptoast", "https://cryptoast.fr/feed/"), ("Journal du Coin", "https://journalducoin.com/feed/"),
        ("La Presse Affaires", "https://www.lapresse.ca/affaires/rss"), ("Réserve fédérale", "https://www.federalreserve.gov/feeds/press_monetary.xml"), ("Banque du Canada", "https://www.banqueducanada.ca/feed/")]
PRIX = [("Coinbase", "https://api.exchange.coinbase.com/products/BTC-USD/ticker", lambda d: d["price"]), ("Kraken", "https://api.kraken.com/0/public/Ticker?pair=XBTUSD", lambda d: next(iter(d["result"].values()))["c"][0]),
        ("Bitstamp", "https://www.bitstamp.net/api/v2/ticker/btcusd/", lambda d: d["last"]), ("Binance", "https://data-api.binance.vision/api/v3/ticker/price?symbol=BTCUSDT", lambda d: d["price"])]


def brut(u):
    with urllib.request.urlopen(urllib.request.Request(u, headers={"User-Agent": "Mozilla/5.0"}), timeout=20) as r:
        return r.read(3_000_000)


def lire(u):
    return json.loads(brut(u))


def iso(t):
    return datetime.datetime.fromtimestamp(t, datetime.timezone.utc).isoformat(timespec="minutes")


def bourse(x):
    cle, nom, sym, u = x
    m = lire(f"https://query1.finance.yahoo.com/v8/finance/chart/{urllib.parse.quote(sym)}?interval=1d&range=10d")["chart"]["result"][0]
    R, m = m, m["meta"]
    # la veille : dernière clôture d'un jour plus ancien (le champ tout fait de Yahoo répète parfois le prix du jour)
    jour = lambda t: int((t + m.get("gmtoffset", 0)) // 86400)
    avant = [c for t, c in zip(R.get("timestamp") or [], R["indicators"]["quote"][0].get("close") or []) if c and jour(t) < jour(m["regularMarketTime"])]
    v, a = float(m["regularMarketPrice"]), avant[-1] if avant else None
    return {cle: {"nom": nom, "v": v, "u": u, "var": round(100 * (v / a - 1), 2) if a else None, "heure": iso(m["regularMarketTime"]), "bourse": True}}


def peur(_):
    a, b = lire("https://api.alternative.me/fng/?limit=2")["data"]
    return {"peur": {"nom": "Peur et avidité (sur 100)", "v": int(a["value"]), "u": "", "hier": int(b["value"]), "heure": iso(int(a["timestamp"])), "jour": True}}


def financement(_):
    d = lire("https://www.okx.com/api/v5/public/funding-rate?instId=BTC-USDT-SWAP")["data"][0]
    return {"financement": {"nom": "Coût des paris à la hausse (financement)", "v": round(100 * float(d["fundingRate"]), 4), "u": "%", "heure": iso(time.time())}}


def paris(_):
    d = lire("https://www.okx.com/api/v5/public/open-interest?instType=SWAP&instId=BTC-USDT-SWAP")["data"][0]
    return {"ouverts": {"nom": "Paris ouverts sur OKX (millions)", "v": round(float(d["oiUsd"]) / 1e6), "u": "$", "heure": iso(int(d["ts"]) / 1000)}}


def flux(x):
    nom, u = x
    L = []
    for it in (e for e in ET.fromstring(brut(u)).iter() if e.tag.split("}")[-1] == "item"):
        c = {e.tag.split("}")[-1]: (e.text or "").strip() for e in it}
        d = c.get("pubDate") or c.get("date")
        try:
            t = email.utils.parsedate_to_datetime(d) if "," in d else datetime.datetime.fromisoformat(d.replace("Z", "+00:00"))
            t = t.timestamp()
        except (TypeError, ValueError):
            continue
        titre = re.sub(r"\s+", " ", re.sub(r"<[^>]+>", "", html.unescape(c.get("title", "")))).strip()[:180]
        if titre and c.get("link", "").startswith("https://") and t <= time.time() + 300:
            L.append([iso(t), nom, titre, c["link"]])
    return sorted(L, reverse=True)[:12]


def agenda():
    J = [[datetime.datetime.fromisoformat(x["date"]).astimezone(datetime.timezone.utc).isoformat(timespec="minutes"), x["country"], x["title"], x["impact"], x["forecast"], x["previous"]]
         for x in lire("https://nfs.faireconomy.media/ff_calendar_thisweek.json") if x["country"] in ("USD", "CAD", "EUR") and x["impact"] in ("High", "Medium")]
    return sorted(J)


def main():
    T = json.load(open(F, encoding="utf-8")) if os.path.exists(F) else {"mesures": {}, "flux": {}, "agenda": [], "prix": {}}
    erreurs = []

    def tente(nom, f, *a):
        for essai in range(2):
            try:
                return f(*a)
            except Exception as e:
                if essai:
                    erreurs.append([nom, type(e).__name__])
                time.sleep(2)

    with ThreadPoolExecutor(6) as ex:
        M = [ex.submit(tente, x[1], bourse, x) for x in BOURSE] + [ex.submit(tente, f.__name__, f, 0) for f in (peur, financement, paris)]
        N = {x[0]: ex.submit(tente, x[0], flux, x) for x in FLUX}
        P = {n: ex.submit(tente, n, lambda u=u, g=g: float(g(lire(u)))) for n, u, g in PRIX}
        A = ex.submit(tente, "agenda", agenda)
    for m in M:
        T["mesures"] |= m.result() or {}
    for n, r in N.items():
        if r.result():
            T["flux"][n] = r.result()
    T["prix"] = {n: r.result() for n, r in P.items() if r.result()}
    if T["prix"]:
        med = statistics.median(T["prix"].values())
        T["prix_ecart"] = round(100 * max(abs(v / med - 1) for v in T["prix"].values()), 2)
    if A.result():
        T["agenda"], T["agenda_lu"] = A.result(), iso(time.time())
    vus, L = set(), []
    for x in sorted((x for f in T["flux"].values() for x in f), reverse=True):
        if x[2].lower() not in vus and sum(y[1] == x[1] for y in L) < 6:
            vus.add(x[2].lower()); L.append(x)
    T |= {"maj": iso(time.time()), "nouvelles": L[:24], "erreurs": erreurs}
    with open(F, "w", encoding="utf-8") as f:
        json.dump(T, f, ensure_ascii=False, separators=(",", ":"))
    return T


if __name__ == "__main__":
    T = main()
    print(T["maj"], "erreurs :", T["erreurs"], "écart des prix :", T.get("prix_ecart"), "%")
    for m in T["mesures"].values():
        print(m)
    for x in T["nouvelles"][:8]:
        print(x[:3])
    print(len(T["agenda"]), T["agenda"][-3:])
