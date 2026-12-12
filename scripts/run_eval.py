"""Harness d'eval

  uv run python scripts/run_eval.py
  uv run python scripts/run_eval.py --target src.prebuilt:answer --tag prebuilt
  uv run python scripts/run_eval.py --limit 3          # debug rapide

Sort 4 chiffres : exactitude reponse, exactitude routage, latence p50/p95, cout/question.
"""

from __future__ import annotations

import argparse
import csv
import importlib
import json
import re
import statistics
import sys
import time

from pathlib import Path

ROOT = Path(__file__).parent.parent
sys.path.insert(0, str(ROOT))

from langchain_core.callbacks.usage import get_usage_metadata_callback  # noqa: E402

EVALSET = ROOT / "evalset" / "evalset.csv"
RESULTS_DIR = ROOT / "results"

# $ / million de tokens. Haiku 5.5, prompts < 100k tokens.
PRICES = {"input": 0.10, "output": 0.50}

NUM_RE = re.compile(r"-?\d[\d  .,]*\d|-?\d")


def to_float(s: str) -> float | None:
    s = str(s).strip().replace(" ", "").replace(" ", "").replace("%", "").replace("EUR", "")
    s = s.replace("€", "")
    if not s:
        return None
    # 1.234,56 (fr)  vs  1,234.56 (en)  vs  1234.56
    if "," in s and "." in s:
        s = s.replace(".", "").replace(",", ".") if s.rfind(",") > s.rfind(".") else s.replace(",", "")
    elif "," in s:
        s = s.replace(",", ".") if len(s.split(",")[-1]) != 3 else s.replace(",", "")
    try:
        return float(s)
    except ValueError:
        return None


def normalise_texte(s: str) -> str:
    return re.sub(r"[^a-z0-9]+", "", str(s).lower())


def score_reponse(attendu: str, obtenu: str, tol_abs: float = 0.01, tol_rel: float = 1e-6) -> bool:
    """Exact-match tolerant.

    Si l'attendu est un nombre, on accepte si UN des nombres presents dans la
    reponse tombe dans la tolerance. Choix assume : ca pardonne le formatage
    ("2 373 957,52 EUR"), mais ca cree des faux positifs quand la reponse
    contient plusieurs nombres.
    """
    cible = to_float(attendu)
    if cible is not None:
        for brut in NUM_RE.findall(str(obtenu)):
            val = to_float(brut)
            if val is None:
                continue
            if abs(val - cible) <= max(tol_abs, abs(cible) * tol_rel):
                return True
        return False
    att, obt = normalise_texte(attendu), normalise_texte(obtenu)
    return bool(att) and (att == obt or att in obt)


def charger_evalset(limit: int | None) -> list[dict]:
    if not EVALSET.exists():
        sys.exit(f"{EVALSET} absent. S3 : ecris tes 25 exemples.")
    with EVALSET.open(encoding="utf-8") as fh:
        lignes = [r for r in csv.DictReader(fh) if r.get("question", "").strip()]
    if not lignes:
        sys.exit("evalset vide.")
    return lignes[:limit] if limit else lignes


def charger_cible(spec: str):
    mod_name, _, fn_name = spec.partition(":")
    if not fn_name:
        sys.exit("--target attend la forme module:fonction")
    return getattr(importlib.import_module(mod_name), fn_name)


def pct(x: float) -> str:
    return f"{100 * x:5.1f}%"


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--target", default="src.graph:answer")
    ap.add_argument("--tag", default="graph")
    ap.add_argument("--limit", type=int, default=None)
    args = ap.parse_args()

    exemples = charger_evalset(args.limit)
    cible = charger_cible(args.target)

    lignes, latences = [], []
    tok_in = tok_out = 0

    print(f"\n{len(exemples)} exemples | cible={args.target}\n" + "-" * 72)
    for ex in exemples:
        t0 = time.perf_counter()
        err, out = "", {}
        with get_usage_metadata_callback() as cb:
            try:
                out = cible(ex["question"]) or {}
            except Exception as exc:
                err = f"{type(exc).__name__}: {exc}".strip().splitlines()[0]
            for usage in cb.usage_metadata.values():
                tok_in += usage.get("input_tokens", 0)
                tok_out += usage.get("output_tokens", 0)
        dt = time.perf_counter() - t0
        latences.append(dt)

        reponse = str(out.get("reponse", ""))
        route = str(out.get("route", ""))
        ok_rep = False if err else score_reponse(ex["reponse_attendue"], reponse)
        ok_route = False if err else normalise_texte(route) == normalise_texte(ex["route_attendue"])

        marque = "OK " if ok_rep else "KO "
        print(f"{marque}[{ex['id']:>3}] {dt:5.1f}s route={route or '-':<8} {ex['question'][:46]}")
        if err:
            print(f"      ERREUR {err[:100]}")
        elif not ok_rep:
            print(f"      attendu={ex['reponse_attendue'][:40]!r} obtenu={reponse[:60]!r}")

        lignes.append(
            {**ex, "reponse_obtenue": reponse, "route_obtenue": route,
             "sql": str(out.get("sql", "")), "ok_reponse": ok_rep,
             "ok_route": ok_route, "latence_s": round(dt, 3), "erreur": err}
        )

    n = len(lignes)
    acc = sum(r["ok_reponse"] for r in lignes) / n
    acc_route = sum(r["ok_route"] for r in lignes) / n
    cout = tok_in / 1e6 * PRICES["input"] + tok_out / 1e6 * PRICES["output"]
    tri = sorted(latences)
    p50 = statistics.median(tri)
    p95 = tri[max(0, min(n - 1, int(round(0.95 * n)) - 1))]

    print("-" * 72)
    print(f"  reponse exacte  {sum(r['ok_reponse'] for r in lignes):>3}/{n}   {pct(acc)}")
    print(f"  routage correct {sum(r['ok_route'] for r in lignes):>3}/{n}   {pct(acc_route)}")
    print(f"  latence         p50 {p50:.1f}s   p95 {p95:.1f}s")
    print(f"  tokens          in {tok_in}  out {tok_out}")
    print(f"  cout            {cout:.4f} $ total   {cout / n:.5f} $ / question")
    if tok_in == 0:
        print("  (aucun token compte : cible sans appel LLM, ou usage_metadata absent)")
    print("-" * 72 + "\n")

    RESULTS_DIR.mkdir(exist_ok=True)
    stamp = time.strftime("%Y%m%d-%H%M%S")
    (RESULTS_DIR / f"{stamp}-{args.tag}.json").write_text(
        json.dumps(
            {"tag": args.tag, "target": args.target, "n": n, "acc_reponse": acc,
             "acc_route": acc_route, "p50_s": p50, "p95_s": p95, "tokens_in": tok_in,
             "tokens_out": tok_out, "cout_total_usd": cout, "cout_par_question_usd": cout / n,
             "lignes": lignes},
            ensure_ascii=False, indent=2, default=str),
        encoding="utf-8",
    )
    print(f"detail -> results/{stamp}-{args.tag}.json")


if __name__ == "__main__":
    main()
