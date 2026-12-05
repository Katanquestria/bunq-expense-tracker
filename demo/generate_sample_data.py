"""Generate a fake but realistic bunq export for the public demo.

Run from the project root:  python -m demo.generate_sample_data

Everything here is invented: merchants are generic or well-known chains, people
and IBANs are fictional. The same seed always produces the same files.
"""

import csv
import json
import random
from datetime import date, timedelta
from decimal import Decimal
from pathlib import Path

SEED = 7
START = date(2025, 12, 1)
END = date(2026, 11, 30)
ACCOUNT = "DE00999900000000000001"
OUT_DIR = Path(__file__).parent

HEADER = ["Date", "Interest Date", "Amount", "Account", "Counterparty", "Name", "Description"]

# Monthly transfers: (day of month, name, amount, description, counterparty)
MONTHLY = [
    (1, "Hausverwaltung Lindner GmbH", "-640.00", "Miete {month}", "DE00999900000000000101"),
    (2, "Vodafone GmbH", "-19.99", "Mobilfunk Rechnung {month}", "DE00999900000000000102"),
    (3, "DB Vertrieb GmbH", "-58.00", "Deutschlandticket {month}", "DE00999900000000000103"),
    (5, "Netflix.com", "-13.99", "Netflix.com Amsterdam, NL", ""),
    (12, "Spotify", "-10.99", "Spotify Stockholm, SE", ""),
    (27, "Werkstudent Gehalt Beispiel AG", "1480.00", "Gehalt {month}", "DE00999900000000000104"),
    (28, "Familie Muster", "250.00", "Unterstuetzung {month}", "DE00999900000000000105"),
]

# Card payments: (name, city, visits per month, min euros, max euros)
CARD_SHOPS = [
    ("Lidl sagt Danke", "Muenchen", 9, 6, 42),
    ("REWE Markt GmbH", "Muenchen", 4, 9, 55),
    ("ALDI SUED", "Garching", 2, 7, 38),
    ("EDEKA Center", "Muenchen", 1, 12, 48),
    ("dm-drogerie markt", "Muenchen", 1, 4, 26),
    ("Rossmann", "Muenchen", 0.5, 3, 18),
    ("Mensa Studierendenwerk", "Garching", 5, 3, 6),
    ("Baeckerei Ziegler", "Muenchen", 4, 2, 7),
    ("Burger King", "Muenchen", 1, 8, 15),
    ("MVG Automat", "Muenchen", 1, 3, 9),
]

FRIENDS = [("Jonas Weber", "DE00999900000000000201"), ("Mia Schulz", "DE00999900000000000202")]
FRIEND_NOTES = ["Pizza Abend", "Kino", "Einkauf geteilt", "Konzert Tickets", "Geburtstag Geschenk"]

# Merchants that show up a few times but have no rule: the middle of the tail.
SEMI_RARE = [
    ("Asia Imbiss Wang", "Muenchen", 3, 7, 13),
    ("Copyshop Campus", "Garching", 3, 2, 9),
    ("Thalia Buchhandlung", "Muenchen", 2, 12, 30),
    ("Decathlon", "Muenchen", 2, 15, 60),
    ("Friseur Salon Elif", "Muenchen", 2, 18, 28),
]

# One-off shops: the long tail no rule will ever cover.
TAIL_KINDS = [
    ("Cafe", 3, 9), ("Bistro", 8, 18), ("Pizzeria", 9, 22), ("Imbiss", 5, 12),
    ("Kiosk", 2, 8), ("Blumen", 8, 25), ("Buchladen", 9, 28), ("Getraenke", 6, 20),
    ("Optik", 15, 60), ("Schuhhaus", 30, 90), ("Apotheke", 4, 20), ("Bar", 6, 30),
]
TAIL_OWNERS = [
    "Huber", "Maier", "Krause", "Vogel", "Brandt", "Lorenz", "Seidel", "Arnold",
    "Kaiser", "Fuchs", "Peters", "Lang", "Jung", "Hahn", "Roth", "Frank",
]
TAIL_CITIES = ["Muenchen", "Garching", "Freising", "Augsburg", "Regensburg", "Nuernberg"]
TAIL_COUNT = 140

RULES = [
    {"pattern": "lidl", "category": "Groceries"},
    {"pattern": "rewe", "category": "Groceries"},
    {"pattern": "aldi", "category": "Groceries"},
    {"pattern": "edeka", "category": "Groceries"},
    {"pattern": "dm-drogerie", "category": "Hygiene/Drugstore"},
    {"pattern": "rossmann", "category": "Hygiene/Drugstore"},
    {"pattern": "mensa", "category": "Eating out"},
    {"pattern": "baeckerei ziegler", "category": "Eating out"},
    {"pattern": "burger king", "category": "Eating out"},
    {"pattern": "db vertrieb", "category": "Transport"},
    {"pattern": "mvg", "category": "Transport"},
    {"pattern": "hausverwaltung lindner", "category": "Rent"},
    {"pattern": "vodafone", "category": "Phone/Internet"},
    {"pattern": "netflix", "category": "Subscriptions"},
    {"pattern": "spotify", "category": "Subscriptions"},
    {"pattern": "werkstudent gehalt", "category": "Income"},
    {"pattern": "familie muster", "direction": "in", "category": "Income"},
    {"pattern": "familie muster", "direction": "out", "category": "Transfers (people)"},
    {"pattern": "jonas weber", "category": "Transfers (people)"},
    {"pattern": "mia schulz", "category": "Transfers (people)"},
    {"pattern": "studierendenwerk semesterbeitrag", "category": "School/Education"},
]


def month_starts(start: date, end: date) -> list[date]:
    """First day of every month between start and end."""
    months = []
    current = start.replace(day=1)
    while current <= end:
        months.append(current)
        current = (current + timedelta(days=32)).replace(day=1)
    return months


def random_day(rng: random.Random, month: date, end: date) -> date:
    """A random day inside the given month, never after end."""
    last = (month + timedelta(days=32)).replace(day=1) - timedelta(days=1)
    return month + timedelta(days=rng.randint(0, (min(last, end) - month).days))


def random_amount(rng: random.Random, low: float, high: float) -> Decimal:
    """A negative card amount between low and high euros, in cents."""
    return -Decimal(rng.randint(int(low * 100), int(high * 100))) / 100


def card_row(day: date, amount: Decimal, name: str, city: str) -> tuple:
    return (day, amount, "", name, f"{name} {city}, DE")


def transfer_row(day: date, amount: Decimal, name: str, note: str, counterparty: str) -> tuple:
    return (day, amount, counterparty, name, note)


def monthly_rows(months: list[date]) -> list[tuple]:
    rows = []
    for month in months:
        label = month.strftime("%m/%Y")
        for day, name, amount, note, counterparty in MONTHLY:
            rows.append(transfer_row(
                month.replace(day=day), Decimal(amount), name, note.format(month=label), counterparty
            ))
    return rows


def card_rows(rng: random.Random, months: list[date], shops: list[tuple], end: date) -> list[tuple]:
    """Visits per month can be fractional: 0.5 means roughly every other month."""
    rows = []
    for month in months:
        for name, city, per_month, low, high in shops:
            visits = int(per_month) + (1 if rng.random() < per_month % 1 else 0)
            for _ in range(visits):
                rows.append(card_row(random_day(rng, month, end), random_amount(rng, low, high), name, city))
    return rows


def semi_rare_rows(rng: random.Random, months: list[date], end: date) -> list[tuple]:
    rows = []
    for name, city, times, low, high in SEMI_RARE:
        for month in rng.sample(months, times):
            rows.append(card_row(random_day(rng, month, end), random_amount(rng, low, high), name, city))
    return rows


def friend_rows(rng: random.Random, months: list[date], end: date) -> list[tuple]:
    """Splitting costs with friends: money goes both ways."""
    rows = []
    for month in months:
        for _ in range(rng.randint(1, 3)):
            name, iban = rng.choice(FRIENDS)
            amount = Decimal(rng.randint(5, 45))
            sign = 1 if rng.random() < 0.4 else -1
            rows.append(transfer_row(
                random_day(rng, month, end), sign * amount, name, rng.choice(FRIEND_NOTES), iban
            ))
    return rows


def tail_rows(rng: random.Random, months: list[date], end: date) -> list[tuple]:
    """Each name appears exactly once."""
    names = [(kind, owner) for kind, *_ in TAIL_KINDS for owner in TAIL_OWNERS]
    ranges = {kind: (low, high) for kind, low, high in TAIL_KINDS}
    rows = []
    for kind, owner in rng.sample(names, TAIL_COUNT):
        low, high = ranges[kind]
        rows.append(card_row(
            random_day(rng, rng.choice(months), end), random_amount(rng, low, high),
            f"{kind} {owner}", rng.choice(TAIL_CITIES),
        ))
    return rows


def special_rows() -> list[tuple]:
    """A few rare events, including amounts of 1.000 or more."""
    return [
        transfer_row(date(2026, 3, 16), Decimal("-150.00"), "Studierendenwerk Semesterbeitrag",
                     "Semesterbeitrag SoSe 2026", "DE00999900000000000106"),
        transfer_row(date(2026, 9, 15), Decimal("-150.00"), "Studierendenwerk Semesterbeitrag",
                     "Semesterbeitrag WiSe 2026/27", "DE00999900000000000106"),
        card_row(date(2026, 4, 11), Decimal("-1099.00"), "MediaMarkt", "Muenchen"),
        transfer_row(date(2026, 7, 2), Decimal("1500.00"), "Familie Muster", "Zuschuss Laptop",
                     "DE00999900000000000105"),
        transfer_row(date(2026, 7, 20), Decimal("-200.00"), "Familie Muster", "Rueckzahlung",
                     "DE00999900000000000105"),
    ]


def format_amount(amount: Decimal) -> str:
    """Decimal('-1099.00') -> '-1.099,00', the way bunq writes amounts."""
    english = f"{amount:,.2f}"
    return english.replace(",", "_").replace(".", ",").replace("_", ".")


def write_export(rows: list[tuple], path: Path) -> None:
    with open(path, "w", encoding="utf-8", newline="") as file:
        writer = csv.writer(file, quoting=csv.QUOTE_ALL, lineterminator="\n")
        writer.writerow(HEADER)
        for day, amount, counterparty, name, description in rows:
            iso = day.isoformat()
            writer.writerow([iso, iso, format_amount(amount), ACCOUNT, counterparty, name, description])


def main() -> None:
    rng = random.Random(SEED)
    months = month_starts(START, END)
    opening = transfer_row(START, Decimal("2000.00"), "Familie Muster", "Startguthaben",
                           "DE00999900000000000105")
    rows = (
        [opening]
        + monthly_rows(months)
        + card_rows(rng, months, CARD_SHOPS, END)
        + semi_rare_rows(rng, months, END)
        + friend_rows(rng, months, END)
        + tail_rows(rng, months, END)
        + special_rows()
    )
    rows.sort(key=lambda row: row[0])  # stable: same-day rows keep their order

    write_export(rows, OUT_DIR / "sample_export.csv")
    (OUT_DIR / "rules.json").write_text(json.dumps(RULES, indent=2) + "\n", encoding="utf-8")
    balance = sum((row[1] for row in rows), Decimal("0"))
    (OUT_DIR / "sample_balance.txt").write_text(format_amount(balance) + "\n", encoding="utf-8")
    print(f"{len(rows)} transactions, balance {format_amount(balance)}")


if __name__ == "__main__":
    main()
