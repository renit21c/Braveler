"""Revisi rencana sehari. Versi lama dan segmen selesai tidak pernah dimutasi."""
import re
from dataclasses import replace

from pydantic import BaseModel, ConfigDict, Field, ValidationError

from core.catalog import rupiah
from core.planner import Request, Trip, clock, minutes, run_tool
from core.retrieval import normalize

REVISE = "revisi_itinerary"


class Revision(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    selesai_kunjungan: int | None = Field(None, ge=0, le=5)
    sekarang: str | None = None
    selesai: str | None = None
    budget: int | None = Field(None, ge=0, le=1_000_000_000)
    basis: str | None = None
    sisa: bool = False
    tipe: str | None = None
    moda: str | None = None
    kembali: bool | None = None
    lewati: int | None = Field(None, ge=1, le=5)
    tambah: str | None = None


def active_trip(history):
    for turn in reversed(history):
        trip = getattr(turn, "trip", None)
        if trip and trip.tool in ("susun_itinerary", REVISE) and trip.stops and not trip.issue:
            return trip
    return None


# Keep the marker next to the stop. "Sudah hujan" is weather, not a check-in.
_DONE = re.compile(
    r"\b(?:(?:tujuan|tempat|kunjungan|destinasi|stop|yang|yg) )?"
    r"(?P<pos>pertama|kedua|ketiga|keempat|kelima|(?:ke )?\d+) "
    r"(?:sudah|udah|udh|sdh|beres|kelar|selesai|done)\b"
    r"(?! (?:tutup|batal|hujan|penuh|lewat jam|tidak|gak|nggak|mau|mulai|buka|diubah|diganti))")
_BARE_TIME = re.compile(
    r"(?:(?:maksudku|maksudnya|maksud aku|kalau|kalo|jadi|ganti|coba|maunya|eh|yang|jamnya) )*"
    r"(?:jam |pukul )?(\d{1,2}(?:[.:]\d\d)?(?: (?:pagi|siang|sore|malam))?)"
    r"(?: aja| saja| ya| deh| gimana| dong)*")


def progress_number(message):
    # A comma after "sudah" often replaces the word "selesai".
    for clause in re.split(r"[,;.!?\n]", message.lower()):
        q = normalize(clause)
        match = _DONE.search(q)
        if match and match["pos"].isnumeric() and match[0].startswith(match["pos"]):
            continue
        if match and not re.search(r"\b(?:belum|blum|blm|belom|kalau|kalo|jika|apakah)\b", q):
            return position("tujuan " + match["pos"])


def local_times(message):
    """Convert Indonesian day periods before looking for time ranges or deadlines."""
    hours = "satu dua tiga empat lima enam tujuh delapan sembilan sepuluh sebelas".split()
    def convert(m):
        hour = hours.index(m[1]) + 1 if m[1] in hours else int(m[1])
        period = m[3]
        if 1 <= hour < 12 and period in ("siang", "sore", "malam"):
            hour += 12
        elif hour == 12 and period in ("pagi", "malam"):
            hour = 0
        return f"{hour:02d}:{m[2] or '00'}"
    return re.sub(r"\b(\d{1,2}|" + "|".join(hours) + r")(?:(?:[.:])(\d\d))?\s*(pagi|siang|sore|malam)\b",
                  convert, message.lower())


def short_time(message):
    text = local_times(message).strip(" .!?,")
    match = _BARE_TIME.fullmatch(text)
    if match and re.search(r"\b(?:jam|pukul)\b|[.:]\d\d", text):
        return match[1]


def pending_revision(history):
    for turn in reversed(history):
        if turn.engine == "Itinerary aktif":
            continue
        trip = getattr(turn, "trip", None)
        if trip and trip.tool == REVISE and trip.issue:
            return trip
        break
    return None


def trim_history(history, limit=12):
    """Reserve space for the active itinerary and any unresolved edit."""
    if len(history) <= limit:
        return
    pinned = (active_trip(history), pending_revision(history))
    keep = [i for i, turn in enumerate(history) if turn.trip and any(turn.trip is t for t in pinned)]
    for i in reversed(range(len(history))):
        if len(keep) >= limit:
            break
        if i not in keep:
            keep.append(i)
    history[:] = [history[i] for i in sorted(keep)]


def revision_intent(message, active):
    q = normalize(message)
    if (re.search(r"\b(?:buat\w*|susun\w*) (?:itinerary|jadwal|trip) baru\b", q)
            or re.search(r"\b(?:dari|berangkat|mulai)\b", q) and re.search(r"\d+(?:[.:]\d+)?\s*(?:[-–—]|sampai|hingga)\s*\d+", message)):
        return False
    if re.search(r"\b(?:ubah|revisi|sesuaikan|ganti|atur ulang) (?:itinerary|rencana|jadwal)\b", q):
        return True
    if not active:
        return False
    if re.search(r"\b(?:prakiraan|ramalan|cuaca|apakah|bakal|akan hujan|hujan (?:ga|gak|nggak|tidak|enggak))\b", q):
        if not re.search(r"\b(?:ganti|ubah|revisi|indoor|lewati|sesuaikan)\b", q):
            return False
    if re.search(r"\b(?:itinerary|itinerari|buatkan trip|rencana perjalanan|hitung)\b", q):
        return False
    if progress_number(message) is not None or short_time(message):
        return True
    return bool(re.search(
        r"\b(hujan|gerimis|kehujanan|terlambat|telat|molor|mundur|skip|lewati|hapus|ganti|"
        r"sisa waktu|waktu tinggal|selesai kunjungan|(?:sudah|udah) (?:selesai|\d+ (?:tempat|tujuan))|sudah dari|sudah ke|sudah mengunjungi|sudah dikunjungi|"
        r"pulang|kembali ke|harus kembali|ubah|revisi|hanya indoor|hanya outdoor|indoor aja|indoor saja|"
        r"outdoor aja|outdoor saja|sampai jam|sampai pukul|tambah tujuan|naik motor|naik angkot|naik mobil|naik ojek online|jalan kaki saja)\b", q)
        or re.search(r"\b(?:budget|bujet|anggaran|duit|uang)\w*\b.*\d", q)
        or re.search(r"\b(?:tujuan|tempat|kunjungan|destinasi)\b.*\b(?:selesai|tutup|batal)\b", q)
        or re.search(r"\b(?:sekarang|selesai|maksimal|beres|lanjut)\s*(?:jam|pukul)?\s*\d", q))


def position(q):
    words = {"pertama": 1, "kedua": 2, "ketiga": 3, "keempat": 4, "kelima": 5,
             "satu": 1, "dua": 2, "tiga": 3, "empat": 4, "lima": 5}
    m = re.search(r"\b(pertama|kedua|ketiga|keempat|kelima)\b", q)
    if m:
        return words[m[1]]
    m = re.search(r"\b(?:nomor|tujuan|tempat|destinasi|kunjungan|stop|ke)\s+(?:ke )?(\d+)\b", q)
    if not m:
        m = re.search(r"\b(\d+|satu|dua|tiga|empat|lima) (?:tujuan|tempat|destinasi|kunjungan|stop)\b", q)
    if m:
        return words[m[1]] if m[1] in words else int(m[1])


def parse_revision(message, active, index, fields):
    q = normalize(message)
    raw = local_times(message)
    values = {}
    if re.search(r"\b(hujan|gerimis|kehujanan)\b", q) and not re.search(r"(?:reda|berhenti|tidak hujan)", q):
        values["tipe"] = "indoor"
    elif re.search(r"\b(bebas|campur|semua tipe|sudah reda|hujan reda)\b", q):
        values["tipe"] = ""
    else:
        settings = re.findall(r"\b(indoor|outdoor|dalam ruangan|luar ruangan)\b", q)
        if settings:
            values["tipe"] = "indoor" if settings[-1] in ("indoor", "dalam ruangan") else "outdoor"
            if re.search(r"\b(?:ganti|hindari|hapus|jangan|tanpa) (?:tempat |tujuan )?(?:outdoor|luar ruangan)\b", q) and len(settings) == 1:
                values["tipe"] = "indoor"

    if "moda" in fields:
        values["moda"] = fields["moda"]
    if "budget" in fields and re.search(r"\b(?:rp|budget|bujet|anggaran|duit|uang|sisa|tinggal)|\d\s*(?:rb|ribu|juta|jt|k)\b", q):
        values["budget"] = fields["budget"]
    else:
        amount = re.search(r"\b(?:budget|bujet|anggaran)\w*.*?\b(\d{4,}|\d{1,3}(?:\.\d{3})+)\b", q)
        if amount:
            values["budget"] = int(amount[1].replace(".", ""))
    if "budget" in values:
        if "basis" in fields:
            values["basis"] = fields["basis"]
        values["sisa"] = bool(re.search(
            r"\b(?:sisa|tinggal)\s*(?:budget|bujet|anggaran|uang|duit|rp|\d)|"
            r"\b(?:budget|bujet|anggaran|uang|duit)\w* (?:sisa\w*|tinggal)\b", q))
    if "kembali" in fields:
        values["kembali"] = fields["kembali"]

    for field, marker in (("sekarang", r"sekarang|saat ini|baru selesai|lanjut"),
                          ("selesai", r"pulang|kembali|selesai|beres|sampai|maksimal|batas waktu")):
        match = re.search(r"\b(?:" + marker + r")\s*(?:paling (?:lambat|telat) |maksimal |jadi |sebelum )?"
                          r"(?:dimajukan (?:jadi |ke )?)?(?:jam |pukul )?(\d{1,2})(?:[.:](\d{2}))?\b(?!\.\d| ribu| orang| tempat| tujuan| kunjungan| destinasi| menit)", raw)
        if match:
            values[field] = f"{int(match[1]):02d}:{match[2] or '00'}"
    if "baru selesai" in q and "sekarang" in values and values.get("selesai") == values["sekarang"]:
        values.pop("selesai", None)
    delay = re.search(r"\b(?:telat|terlambat|mundur|molor)\s+(\d+)\s*(menit|jam)\b", q)
    completed = re.search(r"\b(?:(?:sudah|udah|telah) (?:selesai|dari|ke|mengunjungi|dikunjungi|beres|"
                          r"mampir|kunjungi|lewat|\d+|satu|dua|tiga|empat|lima)|selesai kunjungan|selesai \d+ (?:tujuan|tempat)|"
                          r"(?:tujuan|tempat|kunjungan|destinasi) (?:ke )?\w+ selesai)\b", q)
    if re.search(r"\b(?:belum|tidak jadi|belum selesai)\b", q):
        completed = None
    remove = re.search(r"\b(?:skip|lewati|hapus|batal|tutup|ganti)\b", q)
    number = position(q)
    progress = progress_number(message)
    if progress is not None:
        values["selesai_kunjungan"] = progress
        completed = True
    elif completed and number is not None:
        values["selesai_kunjungan"] = number
    if remove:
        skipped = position(q[remove.end():])
        if skipped is not None:
            values["lewati"] = skipped
        elif number is not None and not completed:
            values["lewati"] = number
    names = list(fields.get("tujuan", []))
    if "sudah dari" in q and fields.get("asal"):
        names.append(fields["asal"])
    for name in names:
        match = next((i for i, s in enumerate(active.stops, 1) if index.places[s.key].name == name), None)
        if match and completed:
            values["selesai_kunjungan"] = match
        elif match and remove:
            values["lewati"] = match
        elif not match and re.search(r"\b(ganti|tambah|masukkan)\b", q):
            values["tambah"] = name
    remaining = re.search(r"\b(?:sisa waktu|waktu\w* tinggal) (?:tinggal )?(\d+)\s*(menit|jam)\b", q)
    if delay or remaining:
        n = values.get("selesai_kunjungan", active.completed)
        last = active.stops[n - 1].end if 0 < n <= len(active.stops) else minutes(active.request.mulai)
        resume = max(last, active.resume_at)
        if delay:
            values["sekarang"] = clock(resume + int(delay[1]) * (60 if delay[2] == "jam" else 1))
        if remaining:
            try:
                start = minutes(values["sekarang"]) if "sekarang" in values else resume
                values["selesai"] = clock(start + int(remaining[1]) * (60 if remaining[2] == "jam" else 1))
            except ValueError:
                pass  # revise() returns the same invalid-time error to the user.
    return values


def revise(active, change, index):
    req = active.request
    places = index.places

    def error(text):
        return Trip(REVISE, req, issue=text + " Jadwal sebelumnya tetap tersimpan.")

    n = active.completed if change.selesai_kunjungan is None else change.selesai_kunjungan
    if not active.completed <= n <= len(active.stops):
        return error("Jumlah tujuan selesai tidak sesuai urutan terakhir.")
    prefix = active.stops[:n]
    spent = sum(s.travel + s.tickets for s in prefix)
    earliest = max(active.resume_at, prefix[-1].end if prefix else minutes(req.mulai))
    try:
        now = minutes(change.sekarang) if change.sekarang else earliest
        deadline = minutes(change.selesai or req.selesai)
    except ValueError as exc:
        return error(str(exc))
    if now < earliest:
        return error(f"Waktu lanjutan paling awal {clock(earliest)} WIB.")
    if now > deadline:
        return error(f"Perjalanan baru bisa dilanjutkan pukul {clock(now)} WIB. "
                     f"Batas {clock(deadline)} WIB sudah terlewat. Mau pulang jam berapa?")
    if change.lewati is not None and not n < change.lewati <= len(active.stops):
        return error("Pilih nomor yang belum dikunjungi dari rencana terakhir.")

    updates = change.model_dump(exclude_none=True, include={"tipe", "selesai", "moda", "budget", "basis", "kembali"})
    if change.sisa and change.budget is not None:
        multiplier = req.orang if change.basis == "per orang" else 1
        updates.update(budget=spent + change.budget * multiplier, basis="total")
    excluded = set(active.excluded)
    if change.lewati:
        excluded.add(active.stops[change.lewati - 1].key)
    setting = updates.get("tipe", req.tipe)
    kept = [s.key for s in active.stops[n:] if s.key not in excluded
            and (not setting or places[s.key].setting.lower() == setting)]
    names = [places[k].name for k in kept if places[k].name in req.tujuan]
    if change.tambah:
        key = next((k for k, p in places.items() if p.name == change.tambah), None)
        if not key or key in {s.key for s in prefix}:
            return error("Pilih tujuan baru dari katalog yang belum dikunjungi.")
        excluded.discard(key)
        if change.tambah not in names:
            names.append(change.tambah)
    try:
        revised = Request.model_validate({**req.model_dump(), **updates, "tujuan": names})
    except ValidationError:
        return error("Periksa nominal bujet dan jumlah tujuan.")
    if revised.total < spent:
        return error(f"Bujet baru kurang dari estimasi biaya yang sudah terpakai ({rupiah(spent)}).")
    if revised.model_dump(exclude={"tujuan"}) == req.model_dump(exclude={"tujuan"}) and (
            now == earliest and not change.lewati and not change.tambah):
        notes = () if n > active.completed else ("Rencana sebelumnya sudah sesuai.",)
        return replace(active, tool=REVISE, completed=n, resume_at=now, previous_total=active.total, changes=notes)
    size = len(active.stops) - n
    if change.tambah and not change.lewati:
        size += 1
    limit = min(5 - n, size)
    if change.tambah and not limit:
        return error("Batas lima tujuan sudah tercapai.")
    result = run_tool(REVISE, revised, index, prefix=prefix, resume_at=now,
                      excluded=excluded, preferred=kept, fill=True, limit=limit)
    if result.issue:
        return error(result.issue)

    old = [s.key for s in active.stops]
    new = [s.key for s in result.stops]
    notes = []
    if setting != req.tipe:
        notes.append("Tipe tujuan berikutnya · " + (setting or "bebas"))
    if req.total != revised.total:
        notes.append(f"Bujet total · {rupiah(req.total)} → {rupiah(revised.total)}")
    if req.selesai != revised.selesai:
        notes.append(f"Batas selesai · {req.selesai} → {revised.selesai}")
    if req.moda != revised.moda:
        notes.append(f"Moda berikutnya · {req.moda} → {revised.moda}")
    if req.kembali != revised.kembali:
        notes.append("Kembali ke titik awal" if revised.kembali else "Berakhir di tujuan terakhir")
    if now > earliest:
        notes.append(f"Lanjut pukul {clock(now)} WIB")
    for label, ids in (("Dilepas", [k for k in old if k not in new]),
                       ("Ditambahkan", [k for k in new if k not in old])):
        if ids:
            notes.append(label + " · " + ", ".join(places[k].name for k in ids))
    if not notes and n == active.completed:
        notes.append("Rencana sebelumnya sudah sesuai.")
    return replace(result, completed=n, resume_at=now, excluded=tuple(sorted(excluded)),
                   previous_total=active.total, changes=tuple(notes))


def recover_progress(history, index):
    """Offer a local repair when an earlier reroute dropped a confirmed stop."""
    active = active_trip(history)
    if not active or active.tool != REVISE or active.completed or active.excluded:
        return None
    for i in reversed(range(len(history))):
        turn = history[i]
        trip = turn.trip
        if not trip or trip.issue:
            continue
        if trip.tool == "susun_itinerary":
            break
        if trip.tool != REVISE:
            continue
        count = progress_number(turn.question)
        if not count or count <= trip.completed:
            continue
        before = active_trip(history[:i])
        if not before or count > len(before.stops):
            break
        params = active.request.model_dump(include={"tipe", "moda", "kembali", "budget", "basis", "selesai"})
        resume = max(active.resume_at, before.stops[count - 1].end)
        result = revise(before, Revision(**params, selesai_kunjungan=count, sekarang=clock(resume)), index)
        if not result.issue and set(active.request.tujuan).issubset(
                index.places[s.key].name for s in result.stops):
            return replace(result, previous_total=active.total,
                           changes=("Progres dipulihkan dari percakapan sebelumnya.",))
    return None
