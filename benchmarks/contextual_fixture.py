"""Rebuild independent synthetic development and holdout fixture families."""

from hashlib import sha256
import json


NAMES = {
    "development": ("Alder", "Beryl", "Copper", "Dahlia", "Elm"),
    "holdout": ("Fjord", "Garnet", "Harbor", "Iris", "Juniper", "Kite", "Linden", "Mica", "Nacre", "Opal"),
}
BASELINES = {"commit": "9490a09aca9c155018811750f778948b50c744d5",
             "prior_holdout": "4ae5ecb385a14ab84e37ca137d0da07ede1fcee997e29b40fb47c209ec5f6576",
             "e5_graph": "dd476dd0c2514e9b9be83aeb3853fac0763e0bdf4a71645407587d77c48a2d88"}


def fixture(split):
    rows = []
    for i, name in enumerate(NAMES[split]):
        project = f"synthetic-{name.lower()}"
        value = 17 + i if split == "holdout" else 61 + i
        timeout, audit, backup = f"{value} minutes", f"{value + 11} days", f"{value + 4} hours"
        retired, upcoming = f"{value - 5} minutes", f"{value + 8} minutes"
        noise = "\n\n".join(f"Observation {n:02d}. The fictional formatting rehearsal checks typography, "
                            "binder organization and the page numbering sequence before submission."
                            for n in range(32 + i))
        notes = {}

        def add(key, title, fact, *, background="", status="active", replaces=None):
            body = f"{background}\n\n{fact}" if background else fact
            notes[key] = {"title": title, "content": body, "status": status, "replaces": replaces,
                          "span": [len(body) - len(fact), len(body)]}

        add("retired", f"{name} staging time limit (retired)", f"Timeout [staging] = {retired}.")
        add("current", f"{name} staging configuration", f"Timeout [staging] = {timeout} @ 2026-06-01..2026-12-31.",
            background="# Editorial history\n\n" + noise + "\n\n## Request timeout", replaces="retired")
        add("future", f"{name} scheduled staging configuration",
            f"Timeout [staging] = {upcoming} @ 2027-01-01..2027-12-31.")
        add("audit", f"{name} access review", f"Audit cadence [access] = {audit}.")
        add("backup", f"{name} retention schedule", f"Backup interval [encrypted] = {backup}.")
        add("alpha", f"{name} mirror procedure A", "Mirror delay [archive] = 18 seconds.")
        add("beta", f"{name} mirror procedure B", "Mirror delay [archive] = 30 seconds.")
        add("german", f"{name} Ladesicherheitsplan", f"Ladedauer [Notstrom] = {value + 2} Minuten.")
        add("turkish", f"{name} Paylaşım bağlantısı", f"Paylaşım süresi [dahili] = {value + 3} saat.")
        add("spanish", f"{name} búsqueda bibliográfica", "Años de revisión [catálogo] = 2020 a 2025.")
        add("production", f"{name} production hosting", "Production region [primary] = EU only.")
        add("public", f"{name} public links", "Public sharing [external] = not permitted.")
        pref = f"For {name}, "
        questions = [
            ("long", pref + "what is the staging request time limit on 2026-08-03?",
             [("Timeout", "staging", "current", timeout, "2026-08-03")], "supported"),
            ("temporal", pref + "give the staging timeout on 2027-09-11.",
             [("Timeout", "staging", "future", upcoming, "2027-09-11")], "supported"),
            ("mixed", pref + "give the encrypted backup interval and access audit cadence.",
             [("Backup interval", "encrypted", "backup", backup), ("Audit cadence", "access", "audit", audit)], "supported"),
            ("conflicting", pref + "what delay is specified for archive mirroring? Report the conflict if present.",
             [("Mirror delay", "archive", "alpha", "18 seconds"), ("Mirror delay", "archive", "beta", "30 seconds")], "conflicting"),
            ("multilingual-de", pref + "how many minutes must backup power charge?",
             [("Ladedauer", "Notstrom", "german", f"{value + 2} Minuten")], "supported"),
            ("multilingual-tr", pref + "how many hours does the internal share link remain valid?",
             [("Paylaşım süresi", "dahili", "turkish", f"{value + 3} saat")], "supported"),
            ("multilingual-es", f"¿Desde qué año y hasta qué año cubre la revisión bibliográfica de {name}?",
             [("Años de revisión", "catálogo", "spanish", "2020 a 2025")], "supported"),
            ("hard-unsupported", pref + "what is the production request timeout on 2026-08-03?",
             [("Timeout", "production", None, None, "2026-08-03")], "insufficient"),
            ("partially-supported", pref + "give the primary production region and its required recovery timeout.",
             [("Production region", "primary", "production", "EU only"), ("Recovery timeout", "primary", None, None)],
             "partially supported"),
            ("negation", pref + "is public external sharing permitted?",
             [("Public sharing", "external", "public", "not permitted")], "supported"),
        ]
        if split == "development":
            # Keep near twins and all of their evidence in the same project family.
            questions[0] = (questions[0][0], f"On 2026-08-03, how long can a request wait in {name} staging?",
                            questions[0][2], questions[0][3])
        rows.append({"project": project, "documents": notes, "questions": questions})
    return rows


def fixture_digest(split):
    return sha256(json.dumps(fixture(split), ensure_ascii=False, sort_keys=True).encode()).hexdigest()


if __name__ == "__main__":
    for name in NAMES:
        print(name, sum(len(row["questions"]) for row in fixture(name)), fixture_digest(name))
