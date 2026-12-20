"""Result section of each study sheet, in plain French. Every number comes from collect()."""

from collections.abc import Callable
from datetime import date

from running import ROOT
from running.models.common import dist_label, fmt_num, fmt_time

MARKER = "<!-- généré par make report -->"
FOLDER = ROOT / "docs" / "etudes"
TARGETS = (5000, 10000, 21097.5)


def french_date(iso: str) -> str:
    return f"{date.fromisoformat(iso):%d/%m/%Y}"


def month(text: str) -> str:
    return f"{text[5:7]}/{text[:4]}"


def race_time(seconds: float) -> str:
    """m:ss under one hour, h:mm:ss above."""
    s = int(round(seconds))
    return f"{s // 60}:{s % 60:02d}" if s < 3600 else fmt_time(s)


def digits(r: dict) -> int:
    return 2 if r["unit"] in ("k", "rho", "points par mois") else 1


def number(r: dict) -> str:
    """Value, unit and 95 % interval of one result."""
    if r["value"] is None:
        return "–"
    d = digits(r)
    unit = r["unit"] if r["unit"] not in (None, "k", "rho") else ""
    text = f"{fmt_num(r['value'], d)} {unit}".strip()
    return text if r["low"] is None else f"{text} [{fmt_num(r['low'], d)} ; {fmt_num(r['high'], d)}]"


def table(rows: list[dict]) -> str:
    lines = ["| Mesure | Valeur [intervalle à 95 %] | Critère | Verdict | Détail |", "|---|---|---|---|---|"]
    lines += [f"| {r['label']} | {number(r)} | {r['criterion'] or '–'} | {r['verdict']} | {r['note'] or '–'} |" for r in rows]
    return "\n".join(lines)


def on(distance: str) -> str:
    return "le semi" if distance == "semi" else f"le {distance}"


def join(words: list[str]) -> str:
    return words[0] if len(words) == 1 else f"{', '.join(words[:-1])} et {words[-1]}"


def clear(r: dict) -> bool:
    """True when the interval leaves out zero."""
    return r["low"] is not None and (r["low"] > 0 or r["high"] < 0)


def picture(name: str, text: str) -> str:
    return f"![{text}](../img/{name}.png)"


def study_1(data: dict) -> list[str]:
    s, ends = data["studies"]["1"], data["fitness_ends"]
    gain, switch = s["progress"], s["device_switch"]
    if gain["verdict"] == "progression":
        verdict = f"Oui, je progresse : à effort cardiaque égal, je cours {fmt_num(gain['value'])} % plus vite qu'au début."
    else:
        verdict = "Mes données ne montrent pas de progression nette à effort cardiaque égal."
    valid = s["index_validity"]["verdict"] == "validé"
    lines = [
        verdict,
        f"À 150 bpm sur terrain plat, mon allure est passée de **{race_time(ends['first']['pace_s_per_km'])} /km** "
        f"({month(ends['first']['from'])} à {month(ends['first']['to'])}) à **{race_time(ends['last']['pace_s_per_km'])} /km** "
        f"({month(ends['last']['from'])} à {month(ends['last']['to'])}). "
        + ("L'indice suit bien mes performances à fond, donc il peut servir à l'étude 2." if valid
           else "L'indice ne suit pas assez mes performances à fond, donc il ne sert pas à l'étude 2."),
        picture("etude1_indice", "Indice de forme par mois, en allure à 150 bpm"),
        table(list(s.values())),
        "**À savoir**\n\n"
        f"- L'indice commence en {month(data['fitness_index'][0]['month'])} : avant, aucun segment n'a un cardio utilisable.\n"
        f"- Au passage de l'Apple Watch SE 3 à la montre Garmin, en août 2026, l'indice change de {fmt_num(switch['value'])} %. "
        f"Verdict de la règle fixée : {switch['verdict']}."
        + f" Précision : {switch['note']}."
        + (" Une baisse joue contre la progression mesurée, elle ne peut pas l'expliquer." if switch["value"] < 0 else ""),
    ]  # fmt: skip
    return lines


def study_2(data: dict) -> list[str]:
    s = data["studies"]["2"]
    groups = {}
    for t in TARGETS:
        groups.setdefault(s[f"mae_{t:g}"]["verdict"], []).append(on(dist_label(t)))
    parts = []
    if "validé" in groups:
        parts.append(f"la méthode bat les deux règles simples sur {join(groups['validé'])}")
    if "non validé" in groups:
        parts.append(f"la méthode fait moins bien qu'une règle simple sur {join(groups['non validé'])}")
    if "données insuffisantes" in groups:
        parts.append(f"les données manquent pour conclure sur {join(groups['données insuffisantes'])}")
    estimates = [f for f in data["performance_forecasts"]]
    rows = "\n".join(
        f"| {f['distance_label']} | {f['kind']} | {month(f['month'])} | {race_time(f['time_s'])} | ± {race_time(f['margin_s'])} |"
        for f in estimates
    )
    marathon = {m["scénario"]: m for m in data["marathon"]}
    return [
        ("Je ne sais pas encore prévoir mes temps : " if "validé" not in groups else "Bilan des prévisions : ")
        + ", et ".join(parts) + ".",
        picture("etude2_erreurs", "Erreur moyenne de la méthode et des deux règles simples, par distance"),
        table(list(s.values())),
        "R1 est le record à date, R2 le dernier effort appuyé. L'écart est l'erreur de la méthode moins celle de la règle : "
        "positif, la méthode fait moins bien.",
        "**Si je courais à fond aujourd'hui**\n\n"
        "Une distance non validée n'a pas de prévision, seulement une estimation du jour, avec la marge d'erreur du 10 km "
        "appliquée en pourcentage. Le dernier effort appuyé est donné avec l'erreur de la règle R2 : c'est la meilleure "
        "règle sur le passé, et le chiffre principal de Power BI.\n\n"
        f"| Distance | Type | Mois | Temps | Marge |\n|---|---|---|---|---|\n{rows}",
        "**Marathon** (aucune validation possible, je n'en ai pas couru) : "
        + ", ".join(f"{fmt_time(m['marathon_s'])} ({name})" for name, m in marathon.items())
        + f". Contrôle de Riegel avec mon exposant personnel : {fmt_time(data['marathon'][0]['riegel_perso_s'])}.",
        "**À savoir** : la méthode a un défaut, décrit et corrigé dans l'[étude 2b](02b_previsions_corrigees.md). "
        "Le résultat ci-dessus reste celui de la méthode fixée au départ.",
    ]  # fmt: skip


def study_2b(data: dict) -> list[str]:
    s = data["studies"]["2b"]
    official = [s[f"prospective_{t:g}"] for t in TARGETS]
    each = " ; ".join(f"{dist_label(t)} : {r['verdict']}" for t, r in zip(TARGETS, official))
    waiting = all(r["verdict"].startswith("en cours") for r in official)
    same = len({r["verdict"] for r in official}) == 1
    status = f"{official[0]['verdict']} pour chaque distance" if same else each
    better, worse = [], []
    for e in data["past_errors_2b"]:
        (better if e["method_s"] < min(e["r1_s"], e["r2_s"]) else worse).append(on(e["distance"]))
    before = {e["distance"]: e["method_s"] for e in data["past_errors_2"]}
    change = ", ".join(f"de {fmt_num(before[e['distance']], 0)} à {fmt_num(e['method_s'], 0)} s sur {on(e['distance'])}"
                       for e in data["past_errors_2b"])  # fmt: skip
    seen = []
    if better:
        seen.append(f"La méthode corrigée y fait mieux que les deux règles simples sur {join(better)}")
    if worse:
        seen.append(f"{'elle' if better else 'La méthode corrigée'} y fait encore moins bien qu'une règle simple sur {join(worse)}")
    return [
        f"{'Trop tôt pour dire si la correction marche' if waiting else 'Verdict officiel'} ({status}).",
        f"Le journal contient {data['forecast_log_rows']} prévisions."
        + (" Les premiers efforts testés seront ceux de janvier 2027." if not any(r["n"] for r in official) else ""),
        table(official),
        "### Sur le passé : exploratoire, après coup\n\n"
        "Ce résultat **ne valide rien**, car la correction a été trouvée sur ces mêmes données.",
        f"L'erreur passe {change}. {', mais '.join(seen)}.",
        picture("etude2b_passe", "Erreur moyenne de la méthode corrigée sur le passé, par distance"),
        table([s[f"past_{t:g}"] for t in TARGETS]),
    ]  # fmt: skip


def study_3(data: dict) -> list[str]:
    s = data["studies"]["3"]
    limits, trend, easy = s["endurance_limits"], s["drift_trend"], s["easy_share"]
    first = (f"Oui, l'endurance est mon facteur limitant ({limits['note']})" if limits["verdict"] == "oui"
             else "Mes données ne démontrent pas que l'endurance est mon facteur limitant")  # fmt: skip
    second = "et elle progresse" if trend["verdict"] == "l'endurance progresse" else "ni qu'elle progresse"
    if limits["verdict"] == "oui" and second.startswith("ni"):
        second = "sans progression démontrée"
    return [
        f"{first}, {second}." if not second.startswith("ni") else f"{first}, {second}.",
        f"La piste d'action est ailleurs : je passe **{fmt_num(easy['value'], 0)} % de mon temps en facile**, "
        "contre environ 80 % dans le modèle de référence.",
        picture("etude3_intensite", "Part du temps en facile, modéré et intense, par mois"),
        table(list(s.values())),
        f"**À savoir** : la dérive récente repose sur {s['recent_drift']['n']} sorties seulement. "
        "La répartition de l'intensité est descriptive, sans critère.",
    ]  # fmt: skip


def study_4(data: dict) -> list[str]:
    s = data["studies"]["4"]
    names = {"effect_tsb": "la fraîcheur", "effect_rest": "les jours de repos", "effect_acwr": "le rapport aigu sur chronique"}
    found = [k for k in names if s[k]["verdict"] == "effet"]
    quiet = [names[k] for k in names if k not in found]
    parts = [f"{names[k]} va avec une vitesse {'plus haute' if s[k]['value'] > 0 else 'plus basse'} "
             f"de {fmt_num(abs(s[k]['value']))} % au même cardio" for k in found]  # fmt: skip
    if quiet:
        parts.append(f"aucun effet mesurable pour {join(quiet)}")
    sentence = " ; ".join(parts)
    ctl, atl = s["split_ctl"], s["split_atl"]
    lines = [
        f"{sentence[0].upper()}{sentence[1:]}.",
        picture("etude4_effets", "Effet de chaque facteur sur la vitesse au même cardio"),
        table([s[k] for k in names]),
        "### Complément : exploratoire, après coup\n\n"
        "Même régression, avec la forme de fond (CTL) et la fatigue (ATL) séparées au lieu de leur différence.",
        table([ctl, atl]),
    ]  # fmt: skip
    if atl["low"] > 0:
        lines.append(
            "C'est surtout la fatigue récente qui compte, et dans un sens inattendu : après une semaine chargée, "
            "je cours plus vite au même cardio. Une explication possible est que la fatigue freine le cardio, "
            "ce qui gonfle la qualité mesurée. Mes données ne permettent pas de trancher."
        )
    lines += [
        "**Mesure secondaire** (descriptive)\n\n" + table([s["rpe"], s["feel"]]),
        "**À savoir** : c'est une étude d'observation. Le résultat dit « va avec », pas « cause ».",
    ]
    return lines


def study_5(data: dict) -> list[str]:
    s = data["studies"]["5"]
    late = [r for k, r in s.items() if k.startswith("late_")]
    shoes = [r for k, r in s.items() if k.startswith("shoe_")]

    def named(sign: int) -> list[str]:
        return [r["label"].split(",")[0].lower() for r in late if clear(r) and r["value"] * sign > 0]

    moves = [f"{text} : {join(names)}" for text, names in (("en hausse", named(1)), ("en baisse", named(-1))) if names]
    stride = f"en fin de sortie longue, ma foulée change ({' ; '.join(moves)})" if moves else "ma foulée ne change pas nettement"
    shoe = ("une paire se détache des autres" if any(clear(r) for r in shoes)
            else "aucune paire de chaussures ne se détache nettement")  # fmt: skip
    return [
        f"Piste à confirmer, sans conclusion : {stride}, et {shoe}.",
        picture("etude5_foulee", "Changement de la foulée entre le premier et le dernier quart des sorties longues"),
        table(late + shoes),
        f"**À savoir** : la foulée repose sur {late[0]['n']} sorties longues. Les intervalles sont donc fragiles.",
    ]


SHEETS: dict[str, Callable[[dict], list[str]]] = {
    "01_forme.md": study_1, "02_previsions.md": study_2, "02b_previsions_corrigees.md": study_2b,
    "03_endurance.md": study_3, "04_charge_recuperation.md": study_4, "05_foulee_chaussures.md": study_5,
}  # fmt: skip


def fill(sheet: str, sections: list[str], until: str) -> str:
    """The sheet with a new result section. Everything above the marker stays as it is."""
    head, marker, _ = sheet.partition(MARKER)
    if not marker:
        raise SystemExit(f"No marker in the study sheet: {MARKER}")
    verdict, *rest = sections
    return "\n\n".join([f"{head}{MARKER}", f"**{verdict}**", *rest, f"*Données au {french_date(until)}.*"]) + "\n"
