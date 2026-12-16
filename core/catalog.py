"""Pembacaan dan validasi katalog wisata."""
import csv
from dataclasses import dataclass
from datetime import date
from pathlib import Path

DATA = Path(__file__).resolve().parents[1] / "data"


@dataclass(frozen=True)
class Place:
    id: str
    name: str
    area: str
    address: str
    category: str
    setting: str
    tags: tuple[str, ...]
    description: str
    ticket_idr: int
    student_idr: int
    opening_hours: str
    duration_min: int
    source_url: str
    price_url: str
    checked_at: date
    closed_days: tuple[str, ...]
    region: str
    aliases: tuple[str, ...]
    zone: tuple[str, ...]
    price_type: str
    upper_idr: int | None
    weekend_idr: int | None
    university_idr: int | None = None
    upi_idr: int | None = None


def load_places(path=DATA / "destinations.csv"):
    places = {}
    with path.open(encoding="utf-8-sig", newline="") as file:
        for row in csv.DictReader(file):
            for key in ("ticket_idr", "student_idr", "duration_min"):
                row[key] = int(row[key])
            for key in ("university_idr", "upi_idr", "upper_idr", "weekend_idr"):
                row[key] = int(row[key]) if row.get(key) else None
                if row[key] is not None and row[key] < 0:
                    raise ValueError("Tarif negatif")
            for key in ("tags", "aliases", "zone", "closed_days"):
                row[key] = tuple(filter(None, row[key].split("|")))
            row["checked_at"] = date.fromisoformat(row["checked_at"])
            p = Place(**row)
            if (not p.region or not p.area or not p.address
                    or p.price_type not in {"tetap", "mulai", "harian", "rentang"}
                    or (p.price_type == "harian") != (p.weekend_idr is not None)
                    or (p.price_type == "rentang") != (p.upper_idr is not None)
                    or (p.upper_idr is not None and p.upper_idr < p.ticket_idr)
                    or not p.id or p.id in places or not p.name or not p.opening_hours
                    or min(p.ticket_idr, p.student_idr) < 0 or p.duration_min <= 0
                    or p.setting not in {"Indoor", "Outdoor"}
                    or not p.source_url.startswith("https://")
                    or (p.price_url and not p.price_url.startswith("https://"))):
                raise ValueError(f"Periksa destinasi {p.id}")
            places[p.id] = p
    if not places:
        raise ValueError("Katalog kosong")
    return places


def rupiah(value):
    return f"Rp{value:,}".replace(",", ".") if value else "Gratis"


def price_label(place: Place, day="") -> str:
    base = rupiah(place.ticket_idr)
    if place.weekend_idr is not None:
        weekend = rupiah(place.weekend_idr)
        if day == "akhir pekan":
            return weekend + " akhir pekan"
        if day == "hari kerja":
            return base + " hari kerja"
        return f"{base} hari kerja · {weekend} akhir pekan"
    if place.upper_idr is not None:
        return f"{base}–{rupiah(place.upper_idr)}"
    if place.price_type == "mulai":
        return "Mulai " + base
    return base
