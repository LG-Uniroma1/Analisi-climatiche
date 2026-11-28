"""Rimuove dal repository le funzioni (e costanti) non usate, usando l'AST: nessuna riscrittura manuale dei file.

Uso (dalla radice del repository):
    python tools/rimuovi_funzioni_non_usate.py            # prova: elenca cosa verrebbe rimosso, non modifica nulla
    python tools/rimuovi_funzioni_non_usate.py --applica  # rimuove le definizioni sicure
    python tools/rimuovi_funzioni_non_usate.py --applica --forza   # rimuove anche quelle ancora citate altrove (sconsigliato)

Una definizione viene rimossa solo se non e citata fuori dai blocchi che si stanno rimuovendo in nessun file .py o .ipynb
(test inclusi). Le citazioni nei .md sono segnalate ma non bloccano. Dopo la rimozione elenca le definizioni di livello
modulo dei file toccati che non hanno piu riferimenti (candidate a una seconda passata, non rimosse). Poi lanciare pytest.
Elenco ricavato dalla lettura del codice (docs/VERIFICHE_E_CANDIDATI.md); i moduli non letti e i test potrebbero citare altri nomi.
"""
import ast
import re
import sys
from pathlib import Path

TARGETS = {
    "edh_climate.py": ["plot_monthly_comparison", "plot_hour_month_heatmap", "plot_duration_curve", "plot_windrose", "plot_delta_bars",
                       "geom_from_points", "geom_from_leafmap", "draw_map", "compute_risk", "sensitivity"],
    "edh_risk_sun.py": ["run_sun_analysis", "compute_risk_sun", "shade_scenarios", "sensitivity_sun"],
    "edh_risk_norm.py": ["shade_scenarios_abs"],
    "edh_report.py": ["FIG_SECTIONS"],
    "edh_report_methods.py": ["add_method_sections", "add_graphic_outputs"],
}
SCAN = (".py", ".ipynb")
DOCS = (".md",)


def find_file(root, name):
    c = [p for p in root.rglob(name) if ".git" not in p.parts]
    return c[0] if c else None


def top_level(tree):
    """Nome -> (riga iniziale, riga finale) delle funzioni, classi e assegnazioni di livello modulo."""
    out = {}
    for n in tree.body:
        if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
            start = min([n.lineno] + [d.lineno for d in n.decorator_list])
            out[n.name] = (start, n.end_lineno)
        elif isinstance(n, ast.Assign):
            for t in n.targets:
                if isinstance(t, ast.Name):
                    out[t.id] = (n.lineno, n.end_lineno)
    return out


def refs(text, name):
    return [m.start() for m in re.finditer(r'(?<![\w"\'])' + re.escape(name) + r'(?![\w"\'])', text)]


def line_of(text, pos):
    return text.count("\n", 0, pos) + 1


def main():
    apply, force = "--applica" in sys.argv, "--forza" in sys.argv
    root = Path.cwd()
    files = {}
    for t in TARGETS:
        p = find_file(root, t)
        if p is None:
            print(f"AVVISO: {t} non trovato"); continue
        files[t] = p
    ranges = {}
    for t, p in files.items():
        tl = top_level(ast.parse(p.read_text(encoding="utf-8")))
        ranges[t] = {}
        for name in TARGETS[t]:
            if name in tl:
                ranges[t][name] = tl[name]
            else:
                print(f"AVVISO: {name} non trovato in {t}")
    removed_lines = {t: {l for (a, b) in r.values() for l in range(a, b + 1)} for t, r in ranges.items()}
    texts = {p: p.read_text(encoding="utf-8", errors="ignore") for p in root.rglob("*") if p.is_file() and p.suffix in SCAN + DOCS and ".git" not in p.parts}
    safe, blocked = {}, {}
    for t, r in ranges.items():
        for name in r:
            hits, docs = [], []
            for p, txt in texts.items():
                for pos in refs(txt, name):
                    ln = line_of(txt, pos)
                    if p == files[t] and (r[name][0] <= ln <= r[name][1]):
                        continue
                    if any(p == files[t2] and ln in removed_lines[t2] for t2 in files):
                        continue
                    (docs if p.suffix in DOCS else hits).append(f"{p.relative_to(root)}:{ln}")
            (blocked if hits else safe).setdefault(t, {})[name] = (hits, docs)
    for t, d in safe.items():
        for name, (_, docs) in d.items():
            print(f"RIMOVIBILE  {t}:{name}" + (f"   (citata in documenti: {', '.join(docs[:3])})" if docs else ""))
    for t, d in blocked.items():
        for name, (hits, _) in d.items():
            print(f"BLOCCATA    {t}:{name}   citata in: {', '.join(hits[:5])}")
    if not apply:
        print("\nProva: nessun file modificato. Usa --applica per rimuovere le definizioni RIMOVIBILI.")
        return
    for t, p in files.items():
        names = list(safe.get(t, {})) + (list(blocked.get(t, {})) if force else [])
        if not names:
            continue
        lines = p.read_text(encoding="utf-8").split("\n")
        kill = {l for n in names for l in range(ranges[t][n][0], ranges[t][n][1] + 1)}
        new = [x for i, x in enumerate(lines, 1) if i not in kill]
        txt = re.sub(r"\n{4,}", "\n\n\n", "\n".join(new))
        ast.parse(txt)
        p.write_text(txt, encoding="utf-8")
        print(f"MODIFICATO  {t}: rimosse {', '.join(names)}")
    print("\nDefinizioni di livello modulo senza piu riferimenti nei file toccati (candidate, NON rimosse):")
    texts = {p: p.read_text(encoding="utf-8", errors="ignore") for p in root.rglob("*") if p.is_file() and p.suffix in SCAN and ".git" not in p.parts}
    for t, p in files.items():
        tree_ = top_level(ast.parse(p.read_text(encoding="utf-8")))
        for name, (a, b) in tree_.items():
            n_ref = sum(1 for q, txt in texts.items() for pos in refs(txt, name) if not (q == p and a <= line_of(txt, pos) <= b))
            if n_ref == 0 and not name.startswith("__"):
                print(f"  {t}:{name}")
    print("\nOra lanciare: pytest")


if __name__ == "__main__":
    main()
