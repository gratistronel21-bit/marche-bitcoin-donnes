"""Collecte horaire de données publiques Bitcoin (sans clé, sans compte)."""
import json, datetime, urllib.request

SOURCES = {
    "coinbase_prix": "https://api.exchange.coinbase.com/products/BTC-USD/ticker",
    "kraken": "https://api.kraken.com/0/public/Ticker?pair=XBTUSD",
    "peur_avidite": "https://api.alternative.me/fng/?limit=1",
    "hashrate": "https://mempool.space/api/v1/mining/hashrate/3m",
    "coinmetrics": "https://community-api.coinmetrics.io/v4/timeseries/asset-metrics?assets=btc&metrics=PriceUSD,CapMVRVCur&limit_per_asset=1",
    "deribit_options": "https://www.deribit.com/api/v2/public/get_book_summary_by_currency?currency=BTC&kind=option",
    "okx_financement": "https://www.okx.com/api/v5/public/funding-rate?instId=BTC-USD-SWAP",
    "stablecoins": "https://stablecoins.llama.fi/stablecoins",
    "mineurs_revenus": "https://api.blockchain.info/charts/miners-revenue?timespan=2days&format=json",
    "coinbase_carnet": "https://api.exchange.coinbase.com/products/BTC-USD/book?level=2",
    "or": "https://query1.finance.yahoo.com/v8/finance/chart/GC=F?interval=1d&range=5d",
    "dollar": "https://query1.finance.yahoo.com/v8/finance/chart/DX-Y.NYB?interval=1d&range=5d",
    "nasdaq": "https://query1.finance.yahoo.com/v8/finance/chart/%5EIXIC?interval=1d&range=5d",
    "mempool_frais": "https://mempool.space/api/v1/fees/recommended",
    "mempool_ajustement_difficulte": "https://mempool.space/api/v1/difficulty-adjustment",
    "mempool_file_attente": "https://mempool.space/api/mempool",
    "mempool_hauteur_bloc": "https://mempool.space/api/blocks/tip/height",
    "petrole": "https://query1.finance.yahoo.com/v8/finance/chart/CL=F?interval=1d&range=5d",
}

def lire(url):
    req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
    with urllib.request.urlopen(req, timeout=30) as r:
        return json.loads(r.read().decode("utf-8"))

def main():
    maintenant = datetime.datetime.now(datetime.timezone.utc).replace(minute=0, second=0, microsecond=0)
    entree = {"heure": maintenant.isoformat(), "donnees": {}, "erreurs": []}
    for nom, url in SOURCES.items():
        try:
            entree["donnees"][nom] = lire(url)
        except Exception as e:
            entree["erreurs"].append({"source": nom, "erreur": str(e)[:200]})
    nom_fichier = maintenant.strftime("data/horaire/%Y-%m-%d-%H.json")
    import os
    os.makedirs("data/horaire", exist_ok=True)
    with open(nom_fichier, "w", encoding="utf-8") as f:
        json.dump(entree, f, ensure_ascii=False, indent=1)
    with open("data/latest.json", "w", encoding="utf-8") as f:
        json.dump(entree, f, ensure_ascii=False, indent=1)
    print(nom_fichier, "erreurs:", len(entree["erreurs"]))

if __name__ == "__main__":
    main()
