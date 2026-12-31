"""
Creates fake users and saves them to data/users.json.

    python -m ingest.generate_users                  5,000 users
    python -m ingest.generate_users --count 200      a smaller set

Every person is invented. Simple rules make the data look real:
- only women get PCOD/PCOS or menopause symptoms, and only at the right age
- knee pain, arthritis, diabetes and high blood pressure are more common after 40
- people who sit at a desk all day get more back pain, neck pain and stress
- a health issue makes related issues more likely (see RELATED_HEALTH_ISSUES)
- users pick goals that fit their health issues

The random numbers start from a fixed "seed", so the same command always creates the same users.
"""

import argparse
import json
import random
from datetime import date, timedelta
from pathlib import Path

from ingest import reference_data as ref

OUTPUT_FILE = Path(__file__).resolve().parent.parent / "data" / "users.json"

# Ages are worked out on this date, so the data is the same whenever it is generated.
REFERENCE_DATE = date(2026, 12, 1)
DESK_JOBS = {"IT Professional", "Product Manager", "HR", "CA", "Freelancer", "Journalist", "Student"}


def pick_profession(rng, gender, age):
    """Returns (profession, what the user typed for "Other"). About 1 user in 8 gives no profession."""
    if rng.random() < 0.12:
        return None, None
    if age < 23 and rng.random() < 0.7:
        return "Student", None
    if gender == "female" and age > 28 and rng.random() < 0.25:
        return "Homemaker", None

    choices = [p for p in ref.PROFESSIONS if p not in ("Student", "Homemaker")]
    weights = [6 if p in ("IT Professional", "Business", "Teacher") else 2 for p in choices]
    profession = rng.choices(choices, weights)[0]
    if profession == "Other":
        return profession, rng.choice(ref.OTHER_PROFESSIONS)
    return profession, None


def health_issue_chances(gender, age, profession):
    """The chance (0 to 1) that this user has each health issue."""
    female = gender == "female"
    over_40 = age >= 40
    desk = profession in DESK_JOBS
    return {
        "PCOD/PCOS": 0.18 if female and 16 <= age <= 45 else 0,
        "Menopause Symptoms": 0.35 if female and 45 <= age <= 58 else 0,
        "Thyroid": 0.10 if female else 0.03,
        "Diabetes": 0.12 if over_40 else 0.02,
        "High Blood Pressure": 0.12 if over_40 else 0.02,
        "Obesity": 0.10,
        "Knee Pain": 0.18 if age >= 45 else 0.04,
        "Shoulder Pain": 0.04,
        "Arthritis": 0.12 if age >= 50 else 0.01,
        "Back Pain": 0.22 if desk else 0.10,
        "Neck Pain": 0.14 if desk else 0.06,
        "Sciatica": 0.03,
        "Stress": 0.20 if desk else 0.10,
        "Anxiety": 0.06,
        "Insomnia": 0.06,
        "Acidity": 0.08,
        "Constipation": 0.04,
        "Asthma": 0.03,
        "Migraine": 0.08 if female else 0.04,
    }


def pick_health_issues(rng, gender, age, profession, birth_year):
    chances = health_issue_chances(gender, age, profession)
    names = [name for name, chance in chances.items() if rng.random() < chance]

    # Having one issue makes its related issues more likely (if they are possible at all).
    for a, b in ref.RELATED_HEALTH_ISSUES:
        for have, other in ((a, b), (b, a)):
            if have in names and other not in names and chances[other] > 0 and rng.random() < 0.3:
                names.append(other)

    issues = []
    for name in names:
        issues.append({
            "name": name,
            "severity": rng.choices(["mild", "moderate", "severe"], [50, 35, 15])[0],
            "since_year": rng.randint(max(birth_year + 12, 2005), 2026),
            "status": rng.choices(["active", "resolved"], [85, 15])[0],
        })  # fmt: skip
    return issues


def pick_goals(rng, issues):
    goals = set()
    for issue in issues:
        group = ref.HEALTH_ISSUES[issue["name"]][0]
        if group in ref.GOAL_FOR_GROUP and rng.random() < 0.7:
            goals.add(ref.GOAL_FOR_GROUP[group])
        if issue["name"] == "Insomnia":
            goals.add("Better Sleep")
    if rng.random() < 0.6:
        goals.add(rng.choice(list(ref.GOALS)))
    return sorted(goals)


def pick_language(rng, state, country):
    if country != "India":
        return rng.choices(["English", "Hindi"], [60, 40])[0]
    local = ref.STATE_LANGUAGES.get(state)
    if local:
        return rng.choices([local, "Hindi", "English"], [40, 30, 30])[0]
    return rng.choices(["Hindi", "English"], [70, 30])[0]


def make_mobile(rng, country, used):
    """A mobile number written the international way, e.g. +919876543210. No two are the same."""
    calling_code, _, length, first_digits = ref.COUNTRIES[country]
    while True:
        rest = "".join(rng.choices("0123456789", k=length - 1))
        number = calling_code + rng.choice(first_digits) + rest
        if number not in used:
            used.add(number)
            return number


def random_date(rng, start, end):
    return start + timedelta(days=rng.randint(0, (end - start).days))


def make_user(rng, used_mobiles):
    gender = rng.choices(["female", "male", "other"], [62, 36, 2])[0]
    if gender == "other":
        first_names = rng.choice([ref.FEMALE_NAMES, ref.MALE_NAMES])
    else:
        first_names = ref.FEMALE_NAMES if gender == "female" else ref.MALE_NAMES

    dob = random_date(rng, date(1955, 1, 1), date(2008, 12, 31))
    age = (REFERENCE_DATE - dob).days // 365
    city, state, country, _ = rng.choices(ref.CITIES, [c[3] for c in ref.CITIES])[0]
    language = pick_language(rng, state, country)
    profession, profession_other = pick_profession(rng, gender, age)
    issues = pick_health_issues(rng, gender, age, profession, dob.year)

    return {
        "name": f"{rng.choice(first_names)} {rng.choice(ref.SURNAMES)}",
        "mobile": make_mobile(rng, country, used_mobiles),
        "gender": gender,
        "dob": dob.isoformat(),
        "birth_year": dob.year,
        "birth_month": dob.month,
        "birth_day": dob.day,
        "city": city,
        "state": state,
        "country": country,
        "language": language,
        "locale": f"{ref.LANGUAGES[language]}-{ref.COUNTRIES[country][1]}",
        "profession": profession,
        "profession_other": profession_other,
        "health_issues": issues,
        "goals": pick_goals(rng, issues),
        "consent_given_at": random_date(rng, date(2023, 1, 1), date(2026, 11, 30)).isoformat(),
    }


def add_referrals(rng, users):
    """About 1 user in 4 was invited by someone who joined earlier, often from the same city."""
    for position, user in enumerate(users):
        user["referred_by"] = None
        if position < 50 or rng.random() > 0.25:
            continue
        earlier = users[:position]
        same_city = [u for u in earlier if u["city"] == user["city"]]
        referrer = rng.choice(same_city if same_city and rng.random() < 0.6 else earlier)
        user["referred_by"] = referrer["user_id"]


def main():
    parser = argparse.ArgumentParser(description="Create fake users")
    parser.add_argument("--count", type=int, default=5000)
    parser.add_argument("--seed", type=int, default=42)
    args = parser.parse_args()

    rng = random.Random(args.seed)
    used_mobiles = set()
    users = [make_user(rng, used_mobiles) for _ in range(args.count)]

    # User ids follow the order in which people joined (the day they gave consent).
    users.sort(key=lambda u: u["consent_given_at"])
    for number, user in enumerate(users, start=1):
        user["user_id"] = f"U{number:05d}"
    add_referrals(rng, users)

    OUTPUT_FILE.write_text(json.dumps(users, indent=1, ensure_ascii=False))
    print(f"Saved {len(users)} fake users to {OUTPUT_FILE}")


if __name__ == "__main__":
    main()
