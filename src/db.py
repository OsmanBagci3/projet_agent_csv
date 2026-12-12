"""Accès DuckDB au CSV de ventes."""

from pathlib import Path

import duckdb

CSV = (Path(__file__).parent.parent / "fixtures" / "ventes.csv").as_posix()
TABLE = f"'{CSV}'"
MAX_ROWS = 50

SCHEMA_DESCRIPTION = f"""\
Table unique, interrogeable directement : {TABLE}
Dialecte SQL : DuckDB.

Colonnes :
- id_vente      BIGINT   identifiant unique de la ligne
- date_vente    DATE     entre 2024-01-01 et 2025-12-31
- region        VARCHAR  'Nord' | 'Sud' | 'Est' | 'Ouest' | 'Ile-de-France'
- canal         VARCHAR  'Web' | 'Magasin' | 'Telephone'
- produit       VARCHAR  'Clavier K1' | 'Souris M2' | 'Casque H3' | 'Enceinte E4' | 'Ecran S5' | 'Dock D6'
- categorie     VARCHAR  'Peripherique' | 'Audio' | 'Affichage' | 'Connectique'
- quantite      BIGINT   1 a 20
- prix_unitaire DOUBLE   prix catalogue du produit
- remise_pct    BIGINT   0, 5, 10, 15 ou 20

Regle metier IMPORTANTE : le chiffre d'affaires (CA) d'une ligne vaut
  quantite * prix_unitaire * (1 - remise_pct/100.0)
Il n'existe pas de colonne de CA : il faut toujours le calculer.
"""


class SqlError(RuntimeError):
    """Erreur d'execution SQL, destinee a etre renvoyee au LLM pour reparation."""


def run_sql(sql: str) -> list[dict]:
    """Execute une requete SELECT et renvoie au plus MAX_ROWS lignes.

    Leve SqlError avec le message de DuckDB si la requete echoue
    """
    if not sql or not sql.strip():
        raise SqlError("requete vide")
    low = sql.strip().lower()
    if not (low.startswith("select") or low.startswith("with")):
        raise SqlError("seules les requetes SELECT / WITH sont autorisees")
    try:
        with duckdb.connect() as con:
            rel = con.sql(sql).limit(MAX_ROWS)
            cols = rel.columns
            rows = rel.fetchall()
    except Exception as exc:
        raise SqlError(str(exc).strip().splitlines()[0]) from exc
    return [dict(zip(cols, r)) for r in rows]


def format_result(rows: list[dict]) -> str:
    """Rend un resultat lisible pour un LLM (et pour toi, dans les traces)."""
    if not rows:
        return "(aucune ligne)"
    cols = list(rows[0])
    out = [" | ".join(cols)]
    for r in rows:
        out.append(" | ".join("" if r[c] is None else str(r[c]) for c in cols))
    return "\n".join(out)
