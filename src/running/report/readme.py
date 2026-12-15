"""README.md from docs/README.template.md and the collected numbers.

The wordings follow the spec given with the template word for word. A verdict the spec does not cover
gets a wording of the same shape. Every {{key}} must be filled, or the report stops.
"""

import re
from datetime import date

from running import ROOT
from running.models.common import fmt_num, fmt_time
from running.models.corrected import REGISTERED_ON
from running.report.fiches import join, race_time

TEMPLATE = ROOT / "docs" / "README.template.md"
INDEX = ROOT / "docs" / "etudes" / "README.md"
FIGURE = "docs/img/etude1_indice.png"
LIMIT_EASY = 60
NORM_EXPONENT = 1.06
NORM_DRIFT = 5.0
MIN_EFFORTS = 8
MONTH_NAMES = ("janvier", "février", "mars", "avril", "mai", "juin", "juillet", "août", "septembre", "octobre",
               "novembre", "décembre")  # fmt: skip
DISTANCES = (("5000", "5 km"), ("10000", "10 km"), ("21097.5", "semi"))


def pct(x: float) -> str:
    return f"{fmt_num(x)} %"


def span(r: dict, digits: int = 1, unit: str = "") -> str:
    return f"[{fmt_num(r['low'], digits)}{unit} ; {fmt_num(r['high'], digits)}{unit}]"


def french_date(iso: str) -> str:
    return f"{date.fromisoformat(iso):%d/%m/%Y}"


def month_name(iso: str) -> str:
    d = date.fromisoformat(f"{iso}-01" if len(iso) == 7 else iso)
    return f"{MONTH_NAMES[d.month - 1]} {d.year}"


def efforts(n: int) -> str:
    return f"{n} effort{'s' if n > 1 else ''}"


def clear(r: dict) -> bool:
    return r["low"] is not None and (r["low"] > 0 or r["high"] < 0)


def headline_fitness(d: dict) -> str:
    s, ends = d["studies"]["1"], d["fitness_ends"]
    if s["index_validity"]["verdict"] != "validé":
        rho = fmt_num(s["index_validity"]["value"], 2)
        return (f"**Mon indice de forme ne suit pas assez mes vraies performances** (corrélation de {rho}, "
                "sous le seuil de 0,5) : je ne m'en sers pas pour conclure.")  # fmt: skip
    gain = s["progress"]
    start, end = race_time(ends["first"]["pace_s_per_km"]), race_time(ends["last"]["pace_s_per_km"])
    first, last = month_name(ends["first"]["from"]), month_name(ends["last"]["to"])
    if gain["verdict"] == "progression":
        return (f"**Je progresse, et c'est mesuré.** À 150 bpm, je suis passé de {start} à {end} /km (moyennes sur 3 mois) entre {first} et {last}, "
                f"soit {pct(gain['value'])} de vitesse pour le même effort cardiaque (intervalle à 95 % : {span(gain)}).")  # fmt: skip
    if gain["high"] < 0:
        return (f"**Je suis plus lent à effort égal.** À 150 bpm, mon allure est passée de {start} à {end} /km "
                f"(moyennes sur 3 mois) entre {first} et {last}, soit {pct(-gain['value'])} de vitesse en moins (intervalle à 95 % : {span(gain)}).")  # fmt: skip
    return (f"**Ma progression à effort égal n'est pas démontrée.** À 150 bpm, mon allure est passée de {start} à {end} /km "
            f"(moyennes sur 3 mois) entre {first} et {last}, mais l'intervalle à 95 % ({span(gain)}) contient zéro.")  # fmt: skip


def headline_intensity(d: dict) -> str:
    share = d["intensity_total"]
    lead = ("**Je cours trop souvent trop vite.**" if share["easy_pct"] < LIMIT_EASY
            else "**Ma répartition de l'intensité est proche du repère.**")  # fmt: skip
    return (f"{lead} Sur toute la période, {pct(share['easy_pct'])} de mon temps est en intensité facile, "
            f"{pct(share['moderate_pct'])} en modéré et {pct(share['hard_pct'])} en dur, "
            "contre environ 80 % en facile chez les coureurs d'endurance.")  # fmt: skip


def headline_endurance(d: dict) -> str:
    s = d["studies"]["3"]
    k, drift = s["fatigue_exponent"], s["recent_drift"]
    d_text = "aucune sortie longue récente" if drift["value"] is None else pct(drift["value"])
    if s["endurance_limits"]["verdict"] == "oui":
        proof = []
        if k["verdict"] == "condition remplie":
            proof.append(f"exposant de fatigue de {fmt_num(k['value'], 2)} (au-dessus de 1,06)")
        if drift["verdict"] == "condition remplie":
            proof.append(f"dérive cardiaque médiane de {d_text} sur mes sorties longues récentes")
        text = " et ".join(proof)
        return f"**L'endurance est mon facteur limitant.** {text[0].upper()}{text[1:]}."
    return (f"**L'endurance n'est pas un point faible démontré.** Mon exposant de fatigue est de {fmt_num(k['value'], 2)} "
            f"{span(k, 2)}, pas significativement au-dessus de la norme de 1,06, et la dérive cardiaque de mes sorties "
            f"longues récentes est de {d_text} (repère : 5 %).")  # fmt: skip


def headline_load(d: dict) -> str:
    s = d["studies"]["4"]
    tsb = s["effect_tsb"]
    has = {k: s[k]["verdict"] == "effet" for k in ("effect_tsb", "effect_rest", "effect_acwr")}
    parts = []
    if has["effect_tsb"]:
        if tsb["value"] < 0:
            ctl, atl = s["split_ctl"], s["split_atl"]
            if clear(atl) and abs(atl["value"]) > abs(ctl["value"]):
                origin = ("montre que l'effet vient surtout de la fatigue récente. Une explication possible : la fatigue "
                          "fait baisser le cardio, ce qui donne l'impression de courir plus vite au même cardio. "
                          "Mes données ne permettent pas de trancher.")  # fmt: skip
            elif clear(ctl) and abs(ctl["value"]) > abs(atl["value"]):
                origin = "montre que l'effet vient surtout de la forme de fond."
            else:
                origin = "ne permet pas de dire si l'effet vient de la forme de fond ou de la fatigue récente."
            parts.append(f"**Être reposé ne me rend pas plus rapide**, au contraire : à cardio égal, je cours "
                         f"{pct(-tsb['value'])} moins vite quand je suis frais (intervalle {span(tsb)}). "
                         f"C'est un lien, pas une cause. L'analyse complémentaire, faite après coup, {origin}")  # fmt: skip
        else:
            parts.append(f"**Être reposé me rend plus rapide** : à cardio égal, je cours {pct(tsb['value'])} plus vite "
                         f"quand je suis frais (intervalle {span(tsb)}). C'est un lien, pas une cause.")  # fmt: skip
    for key, subject in (("effect_rest", "Trois jours de repos ou plus"), ("effect_acwr", "Les pics de charge")):
        r = s[key]
        if has[key]:
            way = "plus vite" if r["value"] > 0 else "moins vite"
            parts.append(f"{subject} vont avec une course {pct(abs(r['value']))} {way} à cardio égal "
                         f"(intervalle {span(r)}). C'est un lien, pas une cause.")  # fmt: skip
    quiet = [name for key, name in (("effect_rest", "Les jours de repos"), ("effect_acwr", "les pics de charge")) if not has[key]]
    if len(quiet) == 2:
        parts.append("Les jours de repos et les pics de charge n'ont pas d'effet mesurable sur mes sorties.")
    elif quiet:
        parts.append(f"{quiet[0][0].upper()}{quiet[0][1:]} n'ont pas d'effet mesurable sur mes sorties.")
    if not any(has.values()):
        parts.insert(0, "**La fraîcheur n'a pas d'effet mesurable sur mes sorties.**")
    return " ".join(parts)


def headline_forecast(d: dict) -> str:
    s, s2b = d["studies"]["2"], d["studies"]["2b"]
    rows = {label: s[f"mae_{key}"] for key, label in DISTANCES}
    r2 = {e["distance"]: e["r2_s"] for e in d["past_errors_2"]}
    ok = [k for k, r in rows.items() if r["verdict"] == "validé"]
    failed = [k for k, r in rows.items() if r["verdict"] == "non validé"]
    parts = []
    if ok:
        parts.append(f"**Mes prévisions passent leur test sur {join(ok)}.** En rejouant le passé, la méthode enregistrée se trompait de "
                     + join([f"{race_time(rows[k]['value'])} sur {k}" for k in ok])
                     + ", moins que les deux règles simples.")  # fmt: skip
    elif failed:
        parts.append("**Mes prévisions n'ont pas passé leur test.**")
    else:
        parts.append("**Mes prévisions ne peuvent pas encore être testées** : trop peu d'efforts appuyés.")
    if failed:
        parts.append(("En rejouant le passé, la méthode enregistrée" if not ok else "Elle")
                     + " se trompait de " + join([f"{race_time(rows[k]['value'])} sur {k}" for k in failed])
                     + ", plus que la règle simple « mon dernier effort à fond » ("
                     + join([race_time(r2[k]) for k in failed]) + ").")  # fmt: skip
    official = {label: s2b[f"prospective_{key}"] for key, label in DISTANCES}
    since = REGISTERED_ON.strftime("%d/%m/%Y")
    if all(r["verdict"].startswith("en cours") for r in official.values()):
        n = min(r["n"] for r in official.values())
        parts.append(f"Une version corrigée est suivie en direct depuis le {since} : {efforts(n)} sur les {MIN_EFFORTS} "
                     "nécessaires pour la juger.")  # fmt: skip
    else:
        parts.append(f"La version corrigée, suivie en direct depuis le {since}, est "
                     + " ; ".join(f"{r['verdict']} sur {k}" for k, r in official.items()) + ".")  # fmt: skip
    return " ".join(parts)


def headline_marathon(d: dict) -> str:
    m = {r["scénario"]: fmt_time(r["marathon_s"]) for r in d["marathon"]}
    return (f"**Premier marathon : autour de {m['réaliste']}**, entre {m['optimiste']} et {m['prudent']} selon les hypothèses. "
            f"C'est une extrapolation : je n'ai jamais couru plus de {fmt_num(d['runs']['longest_km'])} km.")  # fmt: skip


def short_verdict(study: str, d: dict) -> str:
    s = d["studies"][study]
    if study == "1":
        if s["index_validity"]["verdict"] != "validé":
            return "Indice de forme non valide, pas de conclusion"
        g = s["progress"]
        return f"Progression validée, +{pct(g['value'])}" if g["verdict"] == "progression" else "Progression non démontrée"
    if study in ("2", "2b"):
        prefix = "mae" if study == "2" else "prospective"
        groups = {}
        for key, label in DISTANCES:
            groups.setdefault(s[f"{prefix}_{key}"]["verdict"], []).append(label)
        text = " ; ".join(f"{v} sur {join(labels)}" for v, labels in groups.items())
        if len(groups) == 1:
            text = f"{next(iter(groups))} sur les 3 distances"
        return text[0].upper() + text[1:]
    if study == "3":
        lead = "Endurance limitante" if s["endurance_limits"]["verdict"] == "oui" else "Endurance non démontrée comme limite"
        return f"{lead}, {pct(d['intensity_total']['easy_pct'])} du temps en facile"
    if study == "4":
        names = {"effect_tsb": "fraîcheur", "effect_rest": "repos", "effect_acwr": "pics de charge"}
        found = [f"{n} {'+' if s[k]['value'] > 0 else '-'}{pct(abs(s[k]['value']))} de vitesse"
                 for k, n in names.items() if s[k]["verdict"] == "effet"]  # fmt: skip
        quiet = [n for k, n in names.items() if s[k]["verdict"] != "effet"]
        text = "Effet : " + ", ".join(found) if found else "Aucun effet mesurable"
        return text + (f" ; rien de mesurable pour {join(quiet)}" if found and quiet else "")
    n = next(r["n"] for k, r in s.items() if k.startswith("late_"))
    return f"Exploratoire, {n} sorties longues"


def studies_table(d: dict) -> str:
    """Study, question and verdict, with the questions of docs/etudes/README.md."""
    lines = ["| Étude | Question | Verdict |", "|---|---|---|"]
    for row in re.findall(r"^\| (\w+) \| \[([^\]]+)\]\(([^)]+)\) \| ([^|]+) \|", INDEX.read_text(encoding="utf-8"), re.M):
        study, name, link, question = row
        lines.append(f"| {study}. [{name}](docs/etudes/{link}) | {question.strip()} | {short_verdict(study, d)} |")
    return "\n".join(lines)


def action_forecast(d: dict) -> str:
    n = d["hard_efforts"]["21097.5"]
    lead = "**Courir à fond plus souvent sur 10 km et semi.**"
    if d["studies"]["2"]["mae_21097.5"]["verdict"] == "données insuffisantes":
        return f"{lead} Avec seulement {n} efforts appuyés sur semi, aucune prévision ne peut y être validée."
    return f"{lead} Avec {n} efforts appuyés sur semi, les prévisions y sont testées, mais l'échantillon reste petit."


def device_change(r: dict) -> str:
    """Change of the index at the device switch, told by its direction."""
    if r["value"] < 0:
        return (f"baisse de {pct(-r['value'])} [{fmt_num(-r['high'])} ; {fmt_num(-r['low'])}] : cette baisse va contre "
                "la progression mesurée, elle ne l'explique donc pas")  # fmt: skip
    return (f"monte de {pct(r['value'])} {span(r)} : une partie de la progression mesurée "
            "pourrait venir du changement de capteur")  # fmt: skip


def records_table(d: dict) -> str:
    lines = ["| Distance | Temps | Allure | Date |", "|---|---|---|---|"]
    for r in d["records"]:
        label = "semi" if r["target_m"] == 21097.5 else f"{r['target_m'] / 1000:g} km"
        pace = race_time(r["time_s"] / (r["target_m"] / 1000))
        lines.append(f"| {label} | {race_time(r['time_s'])} | {pace} /km | {french_date(r['run_date'])} |")
    return "\n".join(lines)


def limits(d: dict) -> str:
    switch = d["studies"]["1"]["device_switch"]
    s3, s2 = d["studies"]["3"], d["studies"]["2"]
    stride = next(r["n"] for k, r in d["studies"]["5"].items() if k.startswith("late_"))
    return "\n".join([
        "- Les efforts sont mesurés à l'entraînement et non en compétition, pauses comprises.",
        f"- Le cardio vient d'une Apple Watch SE 3 à partir de {month_name(d['runs']['first_hr'])}, puis d'une montre Garmin "
        "à partir d'août 2026, deux capteurs au poignet. Les premières sorties, avant la montre, n'ont pas de cardio. "
        f"Au changement de montre, l'indice de forme {device_change(switch)}.",
        f"- {d['runs']['no_hr']} sorties n'ont pas de cardio : leur charge est estimée par la durée et l'allure.",
        "- Ce sont des études d'observation : un lien n'est pas une cause.",
        f"- Certains échantillons sont petits : {s3['recent_drift']['n']} sorties longues pour la dérive récente, "
        f"{stride} pour la foulée, {s2['mae_21097.5']['n']} efforts appuyés testés sur semi.",
    ])  # fmt: skip


def values(d: dict) -> dict[str, str]:
    """Text of every key of the template."""
    return {
        "n_runs": str(d["runs"]["n"]),
        "km_total": f"{round(d['runs']['km']):,}".replace(",", " "),
        "first_run_date": french_date(d["runs"]["first"]),
        "last_run_date": french_date(d["data_until"]),
        "report_date": french_date(d["report_date"]),
        "preregistration_commit": d["preregistration"]["commit"],
        "preregistration_date": french_date(d["preregistration"]["date"]),
        "n_checks": str(d["n_checks"]),
        "n_tests": str(d["n_tests"]),
        "headline_fitness": headline_fitness(d),
        "headline_intensity": headline_intensity(d),
        "headline_endurance": headline_endurance(d),
        "headline_load": headline_load(d),
        "headline_forecast": headline_forecast(d),
        "headline_marathon": headline_marathon(d),
        "figure_fitness": f"![Indice de forme par mois, en allure à 150 bpm]({FIGURE})\n\n"
        "*Allure à 150 bpm, sur plat et à 15 °C, mois par mois. La bande est l'intervalle à 95 %. Plus haut : plus rapide.*",
        "studies_table": studies_table(d),
        "records_table": records_table(d),
        "action_intensity": "**Plus de footing facile.** Je passe à trois séances par semaine (fractionné, footing facile, "
        "sortie longue). L'objectif est de faire remonter la part d'intensité facile, et ce projet mesurera si ça marche.",
        "action_forecast": action_forecast(d),
        "limits": limits(d),
    }


def render(template: str, d: dict) -> str:
    """Template with every key filled. Stops on a key that has no value or a brace left over."""
    filled = values(d)
    missing = sorted(set(re.findall(r"\{\{(\w+)\}\}", template)) - filled.keys())
    if missing:
        raise SystemExit(f"README template keys without a value: {', '.join(missing)}")
    text = re.sub(r"\{\{(\w+)\}\}", lambda m: filled[m.group(1)], template)
    if "{{" in text or "}}" in text:
        raise SystemExit("README still has {{ or }} after rendering.")
    return text
