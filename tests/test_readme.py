"""README rendering on fake results, one case per verdict branch. All data are synthetic."""

import copy

import pytest

from running.report import readme


def r(value, low=None, high=None, verdict="", n=10, **extra):
    return {"value": value, "low": low, "high": high, "verdict": verdict, "n": n, **extra}


def fake() -> dict:
    late = {f"late_{m}": r(1.0, 0.5, 1.5, "exploratoire", 4) for m in ("cadence", "power_w")}
    return {
        "data_until": "2026-12-14", "report_date": "2026-12-15",
        "runs": {"n": 144, "km": 1283.6, "first": "2025-09", "longest_km": 30.11, "no_hr": 11, "first_hr": "2025-11-03"},
        "preregistration": {"commit": "abc1234", "date": "2026-12-10"}, "n_checks": 85, "n_tests": 60,
        "past_errors_2": [{"distance": "5 km", "r2_s": 37.3}, {"distance": "10 km", "r2_s": 191.0},
                          {"distance": "semi", "r2_s": 163.6}],
        "records": [{"target_m": 5000.0, "time_s": 1167.0, "run_date": "2026-12-07"},
                    {"target_m": 21097.5, "time_s": 6691.0, "run_date": "2026-05-15"}],
        "hard_efforts": {"5000": 29, "10000": 20, "21097.5": 6},
        "intensity_total": {"easy_pct": 29.9, "moderate_pct": 36.8, "hard_pct": 33.3},
        "fitness_ends": {"first": {"from": "2025-11", "to": "2026-01", "pace_s_per_km": 449.0},
                         "last": {"from": "2026-09", "to": "2026-11", "pace_s_per_km": 389.0}},
        "marathon": [{"scénario": "optimiste", "marathon_s": 11640}, {"scénario": "réaliste", "marathon_s": 13728},
                     {"scénario": "prudent", "marathon_s": 15486}],
        "studies": {
            "1": {"index_validity": r(0.87, 0.45, 0.93, "validé"), "progress": r(15.4, 5.0, 25.0, "progression"),
                  "device_switch": r(-8.1, -14.3, -0.2, "pas de rupture")},
            "2": {"mae_5000": r(176.1, verdict="non validé"), "mae_10000": r(376.0, verdict="non validé"),
                  "mae_21097.5": r(411.2, verdict="données insuffisantes", n=3)},
            "2b": {f"prospective_{k}": r(None, verdict="en cours, 0 effort sur 8", n=0) for k in ("5000", "10000", "21097.5")},
            "3": {"fatigue_exponent": r(1.08, 1.04, 1.11, "condition non remplie"),
                  "recent_drift": r(4.2, 0.5, 6.9, "condition non remplie", 4), "endurance_limits": r(None, verdict="non démontré")},
            "4": {"effect_tsb": r(-5.1, -7.4, -2.3, "effet"), "effect_rest": r(-1.0, -4.5, 2.7, "pas d'effet"),
                  "effect_acwr": r(-0.9, -2.0, 0.4, "pas d'effet"), "split_ctl": r(-2.8, -5.5, -0.2), "split_atl": r(6.2, 3.3, 8.9)},
            "5": late,
        },
    }  # fmt: skip


def set_(path: str, **fields):
    """Change of the fake results, given by a dotted path."""

    def change(d):
        node = d
        for key in path.split(".", 2):
            node = node[key]
        node.update(fields)

    return change


CASES = {
    "today": ([], ["Je progresse, et c'est mesuré", "Je cours trop souvent trop vite", "n'est pas un point faible démontré",
                   "vient surtout de la fatigue récente. Une explication possible", "(moyennes sur 3 mois)",
                   "| semi | 1:51:31 | 5:17 /km | 15/05/2026 |", "Apple Watch SE 3 à partir de novembre 2025", "baisse de 8,1 % [0,2 ; 14,3]", "ce projet mesurera", "n'ont pas passé leur test", "0 effort sur les 8 nécessaires",
                   "Avec seulement 6 efforts appuyés sur semi"]),
    "index not valid": ([set_("studies.1.index_validity", verdict="non validé", value=0.3)], ["ne suit pas assez"]),
    "no progress": ([set_("studies.1.progress", verdict="progression non démontrée", low=-2.0)], ["contient zéro", "(moyennes sur 3 mois)"]),
    "slower": ([set_("studies.1.progress", verdict="progression non démontrée", value=-6.0, low=-9.0, high=-2.0)],
               ["plus lent à effort égal", "(moyennes sur 3 mois)"]),
    "easy enough": ([set_("intensity_total", easy_pct=75.0)], ["proche du repère"]),
    "endurance limits": ([set_("studies.3.endurance_limits", verdict="oui"),
                          set_("studies.3.fatigue_exponent", verdict="condition remplie"),
                          set_("studies.3.recent_drift", verdict="condition remplie")], ["est mon facteur limitant"]),
    "no long run": ([set_("studies.3.recent_drift", value=None, verdict="aucune sortie")], ["aucune sortie longue récente"]),
    "fitness drives it": ([set_("studies.4.split_ctl", value=-8.0, low=-10.0, high=-6.0)], ["surtout de la forme de fond"]),
    "split unclear": ([set_("studies.4.split_atl", low=-1.0)], ["ne permet pas de dire"]),
    "rest helps": ([set_("studies.4.effect_tsb", value=4.0, low=2.0, high=6.0),
                    set_("studies.4.effect_rest", verdict="effet", value=3.0, low=1.0, high=5.0)],
                   ["me rend plus rapide", "Trois jours de repos ou plus", "Les pics de charge n'ont pas"]),
    "no effect": ([set_("studies.4.effect_tsb", verdict="pas d'effet")], ["n'a pas d'effet mesurable"]),
    "5 km validated": ([set_("studies.2.mae_5000", verdict="validé", value=30.0)], ["passent leur test sur 5 km", "Elle se trompait"]),
    "nothing testable": ([set_(f"studies.2.mae_{k}", verdict="données insuffisantes") for k in ("5000", "10000")],
                         ["ne peuvent pas encore être testées"]),
    "2b decided": ([set_("studies.2b.prospective_10000", verdict="validé", n=9)], ["validé sur 10 km"]),
    "index up at the switch": ([set_("studies.1.device_switch", value=3.0, low=1.0, high=5.0)], ["monte de 3,0 %"]),
    "2b three efforts": ([set_(f"studies.2b.prospective_{k}", n=3, verdict="en cours, 3 efforts sur 8") for k in ("5000", "10000", "21097.5")],
                         ["3 efforts sur les 8 nécessaires"]),
    "half tested": ([set_("studies.2.mae_21097.5", verdict="non validé", n=9)], ["les prévisions y sont testées"]),
}  # fmt: skip


@pytest.mark.parametrize("name", CASES)
def test_every_branch_fills_the_template(name):
    changes, expected = CASES[name]
    data = copy.deepcopy(fake())
    for change in changes:
        change(data)
    text = readme.render(readme.TEMPLATE.read_text(encoding="utf-8"), data)
    assert "{{" not in text and "}}" not in text
    assert "None" not in text and "nan" not in text
    for phrase in expected:
        assert phrase in text, phrase


def test_unknown_key_stops_the_report():
    with pytest.raises(SystemExit):
        readme.render("{{n_runs}} {{unknown}}", fake())
