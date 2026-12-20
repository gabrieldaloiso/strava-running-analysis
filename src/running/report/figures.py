"""Figures of the study sheets, drawn from the collected numbers into docs/img/."""

from datetime import date

import matplotlib

matplotlib.use("Agg")

import matplotlib.pyplot as plt  # noqa: E402

from running import ROOT  # noqa: E402
from running.models.common import fmt_num  # noqa: E402

FOLDER = ROOT / "docs" / "img"
INK, SOFT, GRID, SURFACE = "#191919", "#666666", "#e4e4e4", "#ffffff"
BLUE, ORANGE, AQUA, GRAY = "#257de0", "#f47230", "#00b894", "#9c9c9c"
SHADES = ("#84b9f3", "#338ced", "#1757ac")  # easy, moderate, hard
MONTHS = ("janv.", "févr.", "mars", "avr.", "mai", "juin", "juil.", "août", "sept.", "oct.", "nov.", "déc.")

plt.rcParams.update({
    "font.family": "sans-serif", "font.sans-serif": ["Helvetica Neue", "Arial", "DejaVu Sans"], "font.size": 11,
    "text.color": INK, "axes.labelcolor": SOFT, "xtick.color": SOFT, "ytick.color": SOFT,
    "axes.spines.top": False, "axes.spines.right": False, "axes.spines.left": False, "axes.edgecolor": GRID,
    "axes.grid": True, "grid.color": GRID, "grid.linewidth": 0.8, "axes.axisbelow": True,
    "xtick.major.size": 0, "ytick.major.size": 0, "figure.facecolor": SURFACE, "axes.facecolor": SURFACE,
})  # fmt: skip


def canvas(title: str, subtitle: str, height: float = 4.4):
    fig, ax = plt.subplots(figsize=(9, height), layout="constrained")
    ax.set_title(f"{title}\n", loc="left", fontsize=14, fontweight="bold")
    ax.text(0, 1.03, subtitle, transform=ax.transAxes, color=SOFT, fontsize=10.5)
    return fig, ax


def save(fig, name: str) -> None:
    FOLDER.mkdir(parents=True, exist_ok=True)
    # No software or date in the file, so an unchanged figure gives an unchanged file.
    fig.savefig(FOLDER / f"{name}.png", dpi=160, metadata={"Software": None})
    plt.close(fig)


def month_label(iso: str) -> str:
    d = date.fromisoformat(iso)
    return f"{MONTHS[d.month - 1]}\n{d.year}" if d.month == 1 else MONTHS[d.month - 1]


def pace(seconds: float) -> str:
    return f"{int(round(seconds)) // 60}:{int(round(seconds)) % 60:02d}"


def legend(ax, n: int) -> None:
    ax.legend(loc="upper center", bbox_to_anchor=(0.5, -0.1), ncols=n, frameon=False, handlelength=1, labelcolor=INK)


def fitness(data: dict) -> None:
    rows = data["fitness_index"]
    x = range(len(rows))
    y = [r["pace_s_per_km"] if r["pace_s_per_km"] is not None else float("nan") for r in rows]
    low = [r["low_s_per_km"] if r["low_s_per_km"] is not None else float("nan") for r in rows]
    high = [r["high_s_per_km"] if r["high_s_per_km"] is not None else float("nan") for r in rows]
    fig, ax = canvas("À effort égal, mon allure au fil des mois",
                     "Allure à 150 bpm, sur plat, à 15 °C, 20 min après le départ. Bande : intervalle à 95 %")  # fmt: skip
    ax.fill_between(x, low, high, color=BLUE, alpha=0.12, linewidth=0)
    ax.plot(x, y, color=BLUE, linewidth=2, solid_capstyle="round")
    for i, r in enumerate(rows):
        ax.plot(i, y[i], "o", markersize=8, color=BLUE if r["is_complete"] else SURFACE,
                markeredgecolor=SURFACE if r["is_complete"] else BLUE, markeredgewidth=1.8)  # fmt: skip
    for i in (0, len(rows) - 1):
        ax.annotate(f"{pace(y[i])} /km", (i, y[i]), xytext=(0, 12), textcoords="offset points", ha="center", fontweight="bold")
    switch = next((i for i, r in enumerate(rows) if r["month"] == "2026-08-01"), None)
    if switch is not None:
        ax.axvline(switch, color=SOFT, linewidth=1.2, linestyle=(0, (6, 4)))
        ax.text(switch + 0.1, 0.96, "passage à la montre", transform=ax.get_xaxis_transform(), color=SOFT, fontsize=10)
    ax.set_xticks(list(x), [month_label(r["month"]) for r in rows])
    ax.yaxis.set_major_locator(plt.MultipleLocator(30))
    ax.yaxis.set_major_formatter(lambda v, _: pace(v))
    ax.invert_yaxis()  # faster is higher
    ax.grid(axis="x", visible=False)
    if not rows[-1]["is_complete"]:
        ax.set_xlabel("Le rond vide est le mois en cours. Plus haut : plus rapide.", fontsize=10)
    save(fig, "etude1_indice")


def errors(data: dict, study: str, name: str, title: str, subtitle: str) -> None:
    rows = data[f"past_errors_{study}"]
    fig, ax = canvas(title, subtitle)
    series = (("method_s", "Méthode", BLUE), ("r1_s", "R1 : record à date", ORANGE), ("r2_s", "R2 : dernier effort appuyé", AQUA))
    for k, (key, label, color) in enumerate(series):
        at = [i + (k - 1) * 0.22 for i in range(len(rows))]
        values = [r[key] for r in rows]
        ax.bar(at, values, width=0.2, color=color, label=label)
        for x, v in zip(at, values):
            ax.annotate(fmt_num(v, 0), (x, v), xytext=(0, 3), textcoords="offset points", ha="center", fontsize=10)
    ax.set_xticks(range(len(rows)), [r["distance"] for r in rows])
    ax.set_ylabel("Erreur moyenne (secondes)")
    ax.grid(axis="x", visible=False)
    legend(ax, 3)
    save(fig, name)


def intensity(data: dict) -> None:
    rows = [r for r in data["intensity_monthly"] if r["easy_pct"] is not None]
    fig, ax = canvas("Trop peu de temps en facile", "Part du temps de course par mois, en trois zones personnelles")
    base = [0.0] * len(rows)
    for key, label, color in zip(("easy_pct", "moderate_pct", "hard_pct"), ("Facile", "Modéré", "Intense"), SHADES):
        values = [r[key] for r in rows]
        ax.bar(range(len(rows)), values, bottom=base, width=0.62, color=color, label=label, edgecolor=SURFACE, linewidth=1.5)
        if key == "easy_pct":
            for i, v in enumerate(values):
                ax.text(i, v / 2, fmt_num(v, 0), ha="center", va="center", fontsize=10)
        base = [b + v for b, v in zip(base, values)]
    ax.axhline(80, color=INK, linewidth=1.5, linestyle=(0, (6, 4)))
    ax.text(len(rows) - 0.45, 81.5, "repère 80 %\nen facile", va="bottom", color=SOFT, fontsize=10)
    ax.set_xticks(range(len(rows)), [month_label(r["month"]) for r in rows])
    ax.set_xlim(-0.6, len(rows) + 0.6)
    ax.set_ylim(0, 100)
    ax.yaxis.set_major_formatter(lambda v, _: f"{v:.0f} %")
    ax.grid(axis="x", visible=False)
    ax.legend(loc="upper center", bbox_to_anchor=(0.5, -0.16), ncols=3, frameon=False, handlelength=1, labelcolor=INK)
    save(fig, "etude3_intensite")


def forest(rows: list[tuple[str, dict, str]], name: str, title: str, subtitle: str, label: str, band: float | None) -> None:
    """One line per effect: the estimate, its 95 % interval and the zero line."""
    fig, ax = canvas(title, subtitle, height=1.9 + 0.48 * len(rows))
    if band:
        ax.axvspan(-band, band, color=GRID, alpha=0.6, linewidth=0)
    ax.axvline(0, color=SOFT, linewidth=1.2)
    for i, (_, r, color) in enumerate(rows):
        ax.plot([r["low"], r["high"]], [i, i], color=color, linewidth=2, solid_capstyle="round")
        ax.plot(r["value"], i, "o", markersize=9, color=color, markeredgecolor=SURFACE, markeredgewidth=1.8)
        ax.annotate(f"{r['value']:+.1f} %".replace(".", ","), (r["value"], i), xytext=(0, 8), textcoords="offset points",
                    ha="center", fontsize=10, fontweight="bold")  # fmt: skip
    ax.set_yticks(range(len(rows)), [t for t, _, _ in rows])
    ax.tick_params(axis="y", labelcolor=INK)
    ax.set_ylim(len(rows) - 0.5, -0.7)
    ax.set_xlabel(label)
    ax.xaxis.set_major_formatter(lambda v, _: f"{v:+.0f} %" if v else "0")
    ax.grid(axis="y", visible=False)
    save(fig, name)


def draw(data: dict) -> None:
    fitness(data)
    errors(data, "2", "etude2_erreurs", "Étude 2 : erreur de la méthode et des règles simples",
           "Erreur moyenne des prévisions à 1, 2 et 3 mois. Plus bas : mieux")  # fmt: skip
    errors(data, "2b", "etude2b_passe", "Étude 2b : méthode corrigée, rejouée sur le passé",
           "Exploratoire, après coup : ce graphique ne valide rien. Plus bas : mieux")  # fmt: skip
    intensity(data)
    s = data["studies"]["4"]
    forest([("Fraîcheur (TSB)", s["effect_tsb"], BLUE), ("3 jours de repos ou plus, contre 1", s["effect_rest"], BLUE),
            ("Rapport aigu sur chronique", s["effect_acwr"], BLUE),
            ("Exploratoire : forme de fond (CTL)", s["split_ctl"], GRAY),
            ("Exploratoire : fatigue (ATL)", s["split_atl"], GRAY)],
           "etude4_effets", "Ce qui va avec ma vitesse au même cardio",
           "Trait : intervalle à 95 %. Zone grise : effet sous 1 %, trop petit pour compter",
           "Effet sur la vitesse, pour une variation réaliste du facteur", 1.0)  # fmt: skip
    s = data["studies"]["5"]
    late = [(r["label"].split(",")[0], r, BLUE) for k, r in s.items() if k.startswith("late_")]
    forest(late, "etude5_foulee", "Ma foulée en fin de sortie longue",
           f"Dernier quart contre premier, à vitesse égale. {late[0][1]['n']} sorties seulement, à confirmer",
           "Changement de la mesure", None)  # fmt: skip
