# Marché Bitcoin, données publiques

Page : https://gratistronel21-bit.github.io/marche-bitcoin-donnes/

- `scripts/collecte.py` : relevé horaire de 19 sources et des ordres en attente de 6 plateformes publiques, sans clé ni compte.
- `scripts/moteur.py` : moteur de direction, calculé une fois par jour. Il choisit ses indicateurs avec le passé seulement, puis publie ce qui est arrivé dans des conditions semblables.
- `scripts/purge.py` : chaque heure, repère les liquidations massives (positions ouvertes de Binance, alerte rapide d'OKX).
- `scripts/gros.py` : une fois par nuit, qui achète la peur et qui achète l'euphorie (détenteurs patients : bitcoin-data.com; fonds : tftc.io; sociétés et États : CoinGecko). Montants publics seulement.
- `scripts/signal_app.py` et `signal.html` : l'app de signaux, avec le résultat de chaque signal envoyé.
- `bots/` : deux règles jouées en faux argent, toutes les 4 heures. Bot 2 (zones FVG) est un témoin qui perd ; bot 3 (tendance) est à l’essai. Aucun ordre réel, aucune clé.
- `terminal.html` : le terminal en direct, un mur de petites TV (chacune s'ouvre seule : `terminal.html#prix`, `#agents`, `#cerveau`, etc.).
- `scripts/previsions.py` : chaque jour, prévisions tirées de tout l'historique depuis 2010, écrites d'avance puis notées.
- `scripts/atelier.py` : à chaque passage, invente et teste des règles, garde la banque « à ne pas refaire », met les meilleures en stage de 90 jours en faux argent.
- `scripts/finance.py` : à chaque passage, or, pétrole, bourse, dollar, taux, peur, paris, annonces économiques et nouvelles ; chaque chiffre garde l'heure de sa source.
- `scripts/terminal.py` : trois comptes en faux argent.
- `index.html` : la page qui affiche tout.

Description de probabilités passées. Ni prix cible, ni conseil d'achat ou de vente.
