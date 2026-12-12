"""
Graph for handling SQL queries and schema information.
"""

import re

from typing import TypedDict

from functools import cache

from langgraph.graph import END, START, StateGraph, MessagesState
from langchain.messages import HumanMessage

from src.db import SCHEMA_DESCRIPTION, SqlError, format_result, run_sql
from src.model import get_model

FENCE = re.compile(r"^\s*````(?:sql)?\s*|\s*````\s*$", re.I)

@cache
def _llm():
    return get_model()

class Etat(MessagesState):
    """
    En S5 tu remplaceras `question`/`sql`/`resultat` par un canal `messages`
    avec un reducer. Pour l'instant, trois cles plates suffisent.
    """
    sql: str
    resultat: str
    reponse: str
    route: str
    


# --------------------------------------------------------------------------
# NOEUDS
# --------------------------------------------------------------------------

def _extraire_sql(brut: str) -> str:
    """Nettoie la sortie LLM. Pure, déterministe, testable sans appel API."""
    return FENCE.sub("", brut).strip()


def noeud_write_sql(state: Etat) -> dict:
    question = state["messages"][-1].text
    consigne = "Tu es un expert en SQL. Ecris UNIQUEMENT la requete SQL, " \
                   "SANS EXPLICATION ET SANS MARKDOWN."
    prompt = f"{consigne}\n{SCHEMA_DESCRIPTION}\nQuestion: {question}"
    llm = _llm()
    reponse = llm.invoke(prompt)
    
    sql = _extraire_sql(reponse.text)
    
    return {"sql": sql, "messages": [reponse]}


def noeud_run_sql(state: Etat) -> dict:
    """Execute state['sql'] via src.db.run_sql et renvoie {"resultat": ...}.

    Utilise format_result() pour la lisibilite. En S2, si ca leve SqlError,
    laisse exploser : la reparation est le sujet de S7, pas de S2.
    """
    rows = run_sql(state["sql"])

    return {"resultat": format_result(rows)}

def noeud_repondre(state: Etat) -> dict:
    """OPTIONNEL en S2. Reformule state['resultat'] en une reponse courte.

    Commence SANS ce noeud : fais passer resultat directement en reponse.
    Tu l'ajouteras quand l'eval te montrera que le formatage te coute des points.
    """
    raise NotImplementedError("pas encore necessaire")

def noeud_routeur(state: Etat) -> dict:
    """
    Définition du routeur : sql, schéma, refus
    """
    consigne = "Grâce à la question formulé, tu sais reconnaître si la question nécessite"\
                        " d'écrire une requête SQL (renvoyer 'write_sql') "\
                        "OU si c'est une question lié au SCHEMA de la base (renvoyer 'schema')"\
                        " OU si c'est une question hors périmètre (renvoyer 'refus')."\
                        "Ecris UNIQUEMENT le résultat en un seul mot (sql OU schema OU refus)!"\
                        "SANS EXPLICATION ET SANS MARKDOWN. "
    msg = state["messages"][-1].text
    
    prompt = f"{consigne}\nMessage:{msg}"
    llm = _llm()
    reponse = llm.invoke(prompt)
    
    return{"route": reponse.text}

def aiguillage(state: Etat) -> str:
    
    """
    Return: nom du prochain noeud.
    """
    if noeud_routeur(Etat) == 'sql':
        return "write_sql"
    elif noeud_routeur(Etat) == 'schema':
        return "schema"
    else:
        return "refus"

def noeud_schema(state: Etat) -> dict:
    
def noeud_refus(state:Etat) -> dict:
### nœud refus doit émettre le mot REFUS dans sa sortie

# --------------------------------------------------------------------------
# GRAPHE
# --------------------------------------------------------------------------

def build_graph():
    """Cable et compile le graphe.

    En S2 tu as besoin de exactement 5 appels :
      - StateGraph(Etat)
      - .add_node(...)      x2
      - .add_edge(START, ...) puis .add_edge(..., ...) puis .add_edge(..., END)
      - .compile()

    Signature attendue : renvoie un graphe compile (invocable avec .invoke()).
    Indice si tu bloques : le compile() renvoie le meme type d'objet que
    create_agent() te rendra en S11. Ce n'est pas un hasard.
    """

    graph = StateGraph(Etat)
    graph.add_node("write_sql", noeud_write_sql)
    graph.add_node("run_sql", noeud_run_sql)
    graph.add_node("schema", noeud_schema)
    graph.add_node("refus", noeud_refus)
    graph.add_node("routeur", noeud_routeur)
    graph.add_edge(START, "routeur")
    graph.add_conditional_edges("routeur", aiguillage, 
                {"sql": "write_sql", "schema": "schema", "refus":"refus"})
    graph.add_edge("schema", END)
    graph.add_edge("refus", END)
    graph.add_edge(START, "write_sql")
    graph.add_edge("write_sql", "run_sql")
    graph.add_edge("run_sql", END)
    return graph.compile()


# --------------------------------------------------------------------------
# CONTRAT AVEC LE HARNESS — plomberie, ne touche pas
# --------------------------------------------------------------------------

_GRAPH = None


def answer(question: str) -> dict:
    """Interface stable utilisee par scripts/run_eval.py et par make run.

    Renvoie toujours {"reponse": str, "route": str, "sql": str}.
    Tant que le routeur n'existe pas (avant S6), route vaut "sql".
    """
    global _GRAPH
    if _GRAPH is None:
        _GRAPH = build_graph()
    out = _GRAPH.invoke({"messages": HumanMessage(question)})
    return {
        "reponse": str(out.get("reponse") or out.get("resultat") or ""),
        "route": str(out.get("route") or "sql"),
        "sql": str(out.get("sql") or ""),
    }
