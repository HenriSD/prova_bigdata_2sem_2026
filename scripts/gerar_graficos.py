"""Gera os dois gráficos de docs/visualizacao.md a partir dos resultados em escala.

Uso (na raiz do repositório, depois de rodar os estágios em escala):
    python scripts/gerar_graficos.py [receita_csv] [resumo_json] [pasta_saida]
Padrões: saida/rbc_escala.csv  saida/resumo_escala.json  docs/img
Requer matplotlib (não faz parte do requirements.txt da prova).
"""
import csv
import json
import sys
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

RECEITA_CSV = Path(sys.argv[1]) if len(sys.argv) > 1 else Path("saida/rbc_escala.csv")
RESUMO_JSON = Path(sys.argv[2]) if len(sys.argv) > 2 else Path("saida/resumo_escala.json")
OUT = Path(sys.argv[3]) if len(sys.argv) > 3 else Path("docs/img")
OUT.mkdir(parents=True, exist_ok=True)

SURFACE, INK, INK2 = "#ffffff", "#191919", "#666666"
GRID, BASE = "#e7e7e7", "#c2c2c2"
BLUE = "#257de0"
FUNIL = ["#84b9f3", "#338ced", "#1757ac"]  # rampa ordinal (passos 250, 400, 600)
plt.rcParams["font.family"] = "DejaVu Sans"


def br(x, casas=0):
    """Formata no padrão pt-BR (milhar com ponto, decimal com vírgula)."""
    s = f"{x:,.{casas}f}"
    return s.replace(",", "X").replace(".", ",").replace("X", ".")


def base(fig, ax, titulo, subtitulo):
    fig.patch.set_facecolor(SURFACE)
    ax.set_facecolor(SURFACE)
    for lado in ("top", "right", "left"):
        ax.spines[lado].set_visible(False)
    ax.spines["bottom"].set_color(BASE)
    ax.tick_params(axis="both", length=0, colors=INK2, labelsize=10)
    fig.text(0.04, 0.95, titulo, fontsize=14, fontweight="bold", color=INK, ha="left", va="top")
    fig.text(0.04, 0.885, subtitulo, fontsize=10, color=INK2, ha="left", va="top")


# ---------------------------------------------------------------- gráfico 1
with open(RECEITA_CSV, encoding="utf-8", newline="") as f:  # saída do estágio sql (escala)
    receita = {r["category"]: float(r["revenue"]) for r in csv.DictReader(f)}
total = sum(receita.values())
itens = sorted(receita.items(), key=lambda kv: -kv[1])
nomes = [k for k, _ in itens][::-1]
vals = [v for _, v in itens][::-1]

fig, ax = plt.subplots(figsize=(9, 4.6))
fig.subplots_adjust(left=0.16, right=0.96, top=0.78, bottom=0.16)
base(fig, ax,
     "Receita equilibrada: cada categoria tem entre 19,7% e 20,2% do total",
     f"Receita por categoria (soma dos eventos de compra), dataset em escala. Total: {br(total / 1e6, 2)} milhões")
ax.barh(nomes, vals, height=0.5, color=BLUE)
ax.set_xlim(0, 30e6)
ax.set_xticks([0, 10e6, 20e6, 30e6])
ax.set_xticklabels(["0", "10 mi", "20 mi", "30 mi"])
ax.xaxis.grid(True, color=GRID, linewidth=0.8)
ax.set_axisbelow(True)
for i, v in enumerate(vals):
    ax.text(v + 0.4e6, i, f"{br(v / 1e6, 2)} mi · {br(v / total * 100, 1)}%",
            va="center", ha="left", fontsize=10, color=INK)
ax.set_xlabel("Receita (milhões, unidade monetária do dataset)", fontsize=10, color=INK2, labelpad=8)
fig.savefig(OUT / "receita_por_categoria.png", dpi=150)
plt.close(fig)

# ---------------------------------------------------------------- gráfico 2
with open(RESUMO_JSON, encoding="utf-8") as f:  # saída do estágio pipeline (escala)
    contagens = json.load(f)["event_counts"]
funil = [("Visualizações", contagens["view"]),
         ("Adições ao carrinho", contagens["add_to_cart"]),
         ("Compras", contagens["purchase"])]
nomes2 = [n for n, _ in funil][::-1]
vals2 = [v for _, v in funil][::-1]
cores = FUNIL[::-1]
v_view, v_cart, v_buy = (v for _, v in funil)

fig, ax = plt.subplots(figsize=(9, 4.2))
fig.subplots_adjust(left=0.20, right=0.96, top=0.76, bottom=0.14)
base(fig, ax,
     "Metade das visualizações vira carrinho e um terço dos carrinhos vira compra",
     "Funil de eventos, dataset em escala (5.000.000 de eventos)")
ax.barh(nomes2, vals2, height=0.5, color=cores)
ax.set_xlim(0, 4.6e6)
ax.set_xticks([0, 1e6, 2e6, 3e6, 4e6])
ax.set_xticklabels(["0", "1 mi", "2 mi", "3 mi", "4 mi"])
ax.xaxis.grid(True, color=GRID, linewidth=0.8)
ax.set_axisbelow(True)
notas = {
    "Visualizações": "",
    "Adições ao carrinho": f"  ·  {br(v_cart / v_view * 100, 1)}% das visualizações",
    "Compras": f"  ·  {br(v_buy / v_cart * 100, 1)}% dos carrinhos ({br(v_buy / v_view * 100, 1)}% das visualizações)",
}
for i, (n, v) in enumerate(zip(nomes2, vals2)):
    ax.text(v + 0.06e6, i, br(v) + notas[n], va="center", ha="left", fontsize=10, color=INK)
ax.set_xlabel("Número de eventos", fontsize=10, color=INK2, labelpad=8)
fig.savefig(OUT / "funil_conversao.png", dpi=150)
plt.close(fig)
print("ok", sorted(p.name for p in OUT.iterdir()))