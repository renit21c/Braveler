"""Perencana perjalanan satu hari. Semua waktu internal dalam menit WIB."""
import csv
import re
from dataclasses import dataclass
from functools import lru_cache
from math import ceil

from pydantic import BaseModel, ConfigDict, Field

from core.catalog import DATA
from core.retrieval import fare, normalize, scope

DAYS = "senin selasa rabu kamis jumat sabtu minggu".split()
MODES = ("angkot", "motor", "mobil", "ojek online", "jalan kaki")
VISITORS = ("umum", "mahasiswa", "pelajar", "mahasiswa upi")
HUBS = {"Stasiun Bandung": "Sumur Bandung", "Stasiun Kiaracondong": "Batununggal",
        "Stasiun Padalarang": "Padalarang", "Stasiun Cimahi": "Cimahi Tengah",
        "Terminal Leuwipanjang": "Astanaanyar", "Terminal Ledeng": "Sukasari"}


class Request(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    hari: str = ""
    mulai: str = ""
    selesai: str = ""
    asal: str = ""
    moda: str = ""
    orang: int | None = Field(default=None, ge=1, le=100)
    budget: int | None = Field(default=None, ge=0, le=1_000_000_000)
    basis: str = ""
    pengunjung: str = "umum"
    minat: str = ""
    kawasan: str = ""
    tipe: str = ""
    kembali: bool = False
    tujuan: list[str] = Field(default_factory=list, max_length=5)

    @property
    def total(self):
        if self.budget is None:
            return None
        return self.budget * (self.orang if self.basis == "per orang" else 1)


@dataclass(frozen=True)
class Stop:
    key: str
    depart: int
    arrive: int
    start: int
    end: int
    travel: int
    tickets: int


@dataclass(frozen=True)
class Trip:
    tool: str
    request: Request
    stops: tuple[Stop, ...] = ()
    back_minutes: int = 0
    back_cost: int = 0
    issue: str = ""
    completed: int = 0
    resume_at: int = 0
    excluded: tuple[str, ...] = ()
    changes: tuple[str, ...] = ()
    previous_total: int | None = None
    pending_changes: tuple = ()

    @property
    def spent(self):
        return sum(s.travel + s.tickets for s in self.stops[:self.completed])

    @property
    def tickets(self):
        return sum(s.tickets for s in self.stops)

    @property
    def travel(self):
        return sum(s.travel for s in self.stops) + self.back_cost

    @property
    def total(self):
        return self.tickets + self.travel


def clock(minutes):
    return f"{minutes // 60:02d}.{minutes % 60:02d}"


def minutes(value):
    if not re.fullmatch(r"(?:[01]?\d|2[0-3])[:.][0-5]\d", value):
        raise ValueError("Pakai format jam 24 jam, misalnya 09.00–16.00.")
    return int(value[:-3]) * 60 + int(value[-2:])


def windows(p, day):
    """Hanya jadwal reguler yang diketahui. Jangan lewati jeda sesi."""
    if day in p.closed_days:
        return ()
    weekend = day in DAYS[-2:]
    if p.id == "kaa":
        return ((540, 690), (810, 930)) if day == "jumat" else ((540, 720), (780, 900))
    if p.id == "bosscha":
        return ((510, 600), (630, 720))
    if p.id == "upi" and weekend:
        return ()  # reservasi khusus, harga dan jam tidak diketahui
    if p.id == "milky":
        return ((600, 1260 if weekend else 1230),)
    if p.id == "cukul" and day == "jumat":
        return ((0, 1440),)
    if p.opening_hours.startswith("24 jam") or p.id == "sejarah":
        return ((0, 1440),)
    if weekend and p.id in {"langit", "cukul"}:
        return ((0, 1440),)
    slots = re.findall(r"(\d\d\.\d\d)–(\d\d\.\d\d)", p.opening_hours)
    if not slots:
        return ()
    # Untuk Dusun Bambu dan Grafika, gunakan akses reguler, bukan jam wahana.
    slot = -1 if weekend and p.id not in {"dusun", "grafika"} else 0
    return (tuple(map(minutes, slots[slot])),)


@lru_cache(maxsize=1)
def travel_data():
    with (DATA / "transportation.csv").open(encoding="utf-8-sig") as f:
        walk = {(r["origin_id"], r["destination_id"]): int(r["minutes"])
                for r in csv.DictReader(f) if r["mode"] == "Jalan kaki"}
    with (DATA / "travel_zones.csv").open(encoding="utf-8-sig") as f:
        areas = {r["area"]: (r["corridor"], int(r["minutes_from_center"]))
                 for r in csv.DictReader(f)}
    return walk, areas


def transfer(origin, dest, req, places):
    """Simulasi simetris, tanpa klaim rute aktual atau tarif operator."""
    if origin == dest:
        return 0, 0
    walk, areas = travel_data()
    if req.moda == "jalan kaki":
        if origin == "Stasiun Bandung" or dest == "Stasiun Bandung":
            walk_to = dest if origin == "Stasiun Bandung" else origin
            station = {"braga": 25, "balkot": 20, "alun": 30, "kaa": 30, "asia": 30,
                       "sejarah": 30, "kota": 30, "gim": 20}
            return (station[walk_to], 0) if walk_to in station else None
        duration = walk.get((origin, dest), walk.get((dest, origin)))
        return (duration, 0) if duration else None

    def area(key):
        return places[key].area if key in places else HUBS.get(key, key)

    a, b = area(origin), area(dest)
    if a not in areas or b not in areas:
        return None
    ca, ta = areas[a]
    cb, tb = areas[b]
    if origin == "Stasiun Bandung" or dest == "Stasiun Bandung":
        duration = max(15, tb if origin == "Stasiun Bandung" else ta)
    elif a == b:
        duration = 15 if ta < 45 else 30
    elif ca == cb:
        duration = max(25, abs(ta - tb) + 15)
    else:
        duration = max(25, ta + tb)
    if req.moda == "angkot":
        return duration + 15, ceil(duration / 30) * 6000 * req.orang
    if req.moda == "ojek online":
        return duration, (5000 + duration * 800) * req.orang
    if req.moda == "motor":
        return duration, ceil(duration / 20) * 4000 * ceil(req.orang / 2)
    return duration + 5, ceil(duration / 20) * 8000 * ceil(req.orang / 4)


def location(name, index):
    for key, place in index.places.items():
        if normalize(name) == normalize(place.name):
            return key
    return index.names.get(normalize(name))


def origin_id(value, index):
    for name in (*HUBS, *(p.area for p in index.places.values())):
        if normalize(value) == normalize(name):
            return name
    return location(value, index)


def ticket(p, req):
    # Untuk rentang, cadangkan nilai atas. Harga "mulai" tetap estimasi.
    day = "akhir pekan" if req.hari in DAYS[-2:] else "hari kerja"
    return (p.upper_idr or fare(p, req.pengunjung, day)) * req.orang


def validate(req, index, tool):
    planning = tool in {"susun_itinerary", "revisi_itinerary"}
    required = {"hari": "hari", "orang": "jumlah orang"}
    if planning:
        required.update(asal="titik awal", mulai="jam mulai", selesai="jam selesai",
                        moda="moda transportasi", budget="bujet")
        if req.orang and req.orang > 1:
            required["basis"] = "bujet total atau per orang"
    else:
        required["tujuan"] = "nama destinasi"
    missing = [label for key, label in required.items() if getattr(req, key) in (None, "", [])]
    if missing:
        return "Aku masih perlu " + ", ".join(missing) + ". Lengkapi di pesan berikutnya ya."
    if req.hari not in DAYS:
        return "Sebutkan satu hari, misalnya Sabtu."
    if req.pengunjung not in VISITORS or req.basis not in ("", "total", "per orang"):
        return "Pilih kategori pengunjung dan sebutkan apakah bujet total atau per orang."
    if planning:
        if req.moda not in MODES:
            return "Pilih moda dari " + ", ".join(MODES) + "."
        if req.tipe not in ("", "indoor", "outdoor"):
            return "Pilih indoor atau outdoor."
        if not origin_id(req.asal, index):
            return "Titik awal belum dikenal. Gunakan Stasiun Bandung, kecamatan atau nama destinasi katalog."
        if minutes(req.selesai) <= minutes(req.mulai):
            return "Jam selesai harus setelah jam mulai pada hari yang sama."
    return ""


def run_tool(tool, req, index, *, prefix=(), resume_at=0, excluded=(), preferred=(),
             fill=False, limit=4):
    """Replan only the suffix. The original origin stays the return destination."""
    done = {s.key for s in prefix}
    def error(msg):
        return Trip(tool, req, issue=msg)

    try:
        issue = validate(req, index, tool)
    except ValueError as exc:
        return error(str(exc))
    if issue:
        return error(issue)
    places = index.places
    required = list(dict.fromkeys(location(n, index) for n in req.tujuan))
    if None in required:
        return error("Ada tujuan yang belum dikenali. Gunakan nama destinasi dari katalog.")
    required = [key for key in required if key not in done]
    for key in required:
        if not windows(places[key], req.hari):
            return error(f"{places[key].name} tutup atau belum memiliki jadwal reguler pada {req.hari}. Pilih hari lain.")
    if tool == "hitung_anggaran":
        return Trip(tool, req, tuple(Stop(k, 0, 0, 0, 0, 0, ticket(places[k], req)) for k in required))
    start, deadline = minutes(req.mulai), minutes(req.selesai)
    origin = origin_id(req.asal, index)
    regions, _ = scope(normalize(req.kawasan))
    area = normalize(req.kawasan)
    if area in ("bandung", "bandung raya"):
        area = ""
    interests = normalize(req.minat)
    vec = index.vectorizer.transform([interests])
    scores = dict(zip(index.ids, (index.matrix @ vec.T).toarray().ravel()))
    candidates = {}
    for k, p in places.items():
        if k in done or k in excluded:
            continue
        if required and not fill and k not in required:
            continue
        if area and p.region not in regions and area not in [normalize(a) for a in (p.area, *p.zone)]:
            continue
        if req.tipe and req.tipe != p.setting.lower():
            continue
        if k not in required and scores[k] == 0 and interests:
            continue
        slots = windows(p, req.hari)
        if slots:
            candidates[k] = (slots, ticket(p, req))
    if not set(required).issubset(candidates) or (not candidates and limit):
        return error("Tidak ada kombinasi yang cocok dengan hari, kawasan dan minat itu. Coba ubah salah satunya.")

    # Bounded beam search. Keep several route orders, always reserving the return leg.
    start = max(start, resume_at, prefix[-1].end if prefix else 0)
    spent = sum(s.travel + s.tickets for s in prefix)
    last = prefix[-1].key if prefix else origin
    if spent > req.total:
        return error("Bujet lebih kecil dari biaya kunjungan yang sudah selesai.")
    routes = [(prefix, spent, 0.0, last, start)]
    best = None
    if not limit and prefix:
        back = transfer(last, origin, req, places) if req.kembali else (0, 0)
        if not back or start + back[0] > deadline or spent + back[1] > req.total:
            return error("Perjalanan pulang tidak muat dalam sisa waktu atau bujet.")
        return Trip(tool, req, prefix, *back)
    for step in range(len(required) if required and not fill else limit):
        options = []
        for stops, spent, score, last, now in routes:
            used = {s.key for s in stops}
            for k, (slots, price) in candidates.items():
                if k in used:
                    continue
                leg = transfer(last, k, req, places)
                back = transfer(k, origin, req, places) if req.kembali else (0, 0)
                if not leg or not back:
                    continue
                cost = spent + leg[1] + price
                if cost + back[1] > req.total:
                    continue
                arrival = now + leg[0]
                for opening, closing in slots:
                    begin = max(arrival, opening)
                    end = begin + places[k].duration_min
                    if end <= closing and end + back[0] <= deadline:
                        stop = Stop(k, now, arrival, begin, end, leg[1], price)
                        rank = score + scores[k] * 100 - (begin - now) / 10
                        if k in required:
                            rank += 500
                        if k in preferred:
                            rank += 120 + (20 if preferred.index(k) == step else 0)
                        options.append((stops + (stop,), cost, rank, k, end))
                        break
        if not options:
            break
        options.sort(key=lambda r: (-r[2], r[1], r[4]))
        routes = options[:120 if required else 32]
        complete = next((r for r in routes if set(required).issubset(s.key for s in r[0])), None)
        if complete:
            best = complete
    if not best:
        if req.moda == "jalan kaki":
            return error("Rute jalan kaki yang tercatat belum cocok dengan waktu dan bujet ini. Coba pusat kota atau moda lain.")
        return error("Belum ada jadwal yang muat dalam waktu dan bujet ini. Coba tambah waktu, naikkan bujet atau kurangi tujuan.")
    back = transfer(best[3], origin, req, places) if req.kembali else (0, 0)
    return Trip(tool, req, best[0], *back)
