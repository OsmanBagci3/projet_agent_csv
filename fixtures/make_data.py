"""Génère fixtures/ventes.csv de façon déterministe.

Lancer : make data   (ou  uv run python fixtures/make_data.py)
Le CSV généré est VERSIONNÉ dans git : la reproductibilité vient du fichier
committé, pas du RNG. Ne régénère pas sans raison.
"""

import csv
import random
from datetime import date, timedelta
from pathlib import Path

SEED = 42
N_ROWS = 5000
DATE_DEBUT = date(2024, 1, 1)
DATE_FIN = date(2025, 12, 31)
OUT = Path(__file__).parent / "ventes.csv"

REGIONS = ["Nord", "Sud", "Est", "Ouest", "Ile-de-France"]
CANAUX = ["Web", "Magasin", "Telephone"]
REMISES = [0, 0, 0, 5, 5, 10, 10, 15, 20]  # pondéré vers 0

# produit -> (categorie, prix_unitaire)
PRODUITS = {
    "Clavier K1": ("Peripherique", 49.90),
    "Souris M2": ("Peripherique", 24.50),
    "Casque H3": ("Audio", 89.00),
    "Enceinte E4": ("Audio", 129.00),
    "Ecran S5": ("Affichage", 219.00),
    "Dock D6": ("Connectique", 74.90),
}

# poids par région pour que les agrégats ne soient pas tous identiques
POIDS_REGION = [0.28, 0.18, 0.14, 0.15, 0.25]
POIDS_CANAL = [0.55, 0.33, 0.12]


def main() -> None:
    rng = random.Random(SEED)
    n_jours = (DATE_FIN - DATE_DEBUT).days
    noms_produits = list(PRODUITS)

    lignes = []
    for i in range(1, N_ROWS + 1):
        d = DATE_DEBUT + timedelta(days=rng.randint(0, n_jours))
        produit = rng.choice(noms_produits)
        categorie, prix = PRODUITS[produit]
        lignes.append(
            {
                "id_vente": i,
                "date_vente": d.isoformat(),
                "region": rng.choices(REGIONS, weights=POIDS_REGION)[0],
                "canal": rng.choices(CANAUX, weights=POIDS_CANAL)[0],
                "produit": produit,
                "categorie": categorie,
                "quantite": rng.randint(1, 20),
                "prix_unitaire": prix,
                "remise_pct": rng.choice(REMISES),
            }
        )

    lignes.sort(key=lambda r: (r["date_vente"], r["id_vente"]))
    for n, r in enumerate(lignes, start=1):
        r["id_vente"] = n

    with OUT.open("w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=list(lignes[0]))
        w.writeheader()
        w.writerows(lignes)

    print(f"{OUT} : {len(lignes)} lignes, {len(lignes[0])} colonnes")


if __name__ == "__main__":
    main()
