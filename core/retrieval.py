"""Pencarian lokal untuk Braveler. Skor TF-IDF hanya mengurutkan kandidat layak."""
import re
from dataclasses import dataclass, replace

from sklearn.feature_extraction.text import TfidfVectorizer

from core.catalog import Place, price_label, rupiah


@dataclass(frozen=True)
class Filters:
    category: str = ""
    setting: str = ""
    area: str = ""
    topic: str = ""
    budget: int | None = None
    visitor: str = "umum"
    focus: str = ""
    regions: tuple[str, ...] = ()
    zone: str = ""
    day: str = ""
    weekday: str = ""


@dataclass(frozen=True)
class Result:
    text: str
    ids: tuple[str, ...] = ()
    filters: Filters = Filters()
    scores: tuple[float, ...] = ()
    generate: bool = False
    remaining: tuple[str, ...] = ()
    clarify_nearby: bool = False


def fare(place: Place, visitor: str, day="") -> int:
    if day == "akhir pekan" and place.weekend_idr is not None:
        return place.weekend_idr
    if visitor == "pelajar":
        return place.student_idr
    if visitor == "mahasiswa upi" and place.upi_idr is not None:
        return place.upi_idr
    if visitor.startswith("mahasiswa") and place.university_idr is not None:
        return place.university_idr
    return place.ticket_idr


def limit(q):
    if re.search(r"\b(gratis|free|tanpa biaya)\b", q):
        return 0
    amount = re.search(
        r"(?:\brp\.?\s*|\b(?:maksimal|maks|max|di bawah|dibawah|sampai|budget|bujet|anggaran|jadi)\s+)"
        r"(\d+(?:\.\d{3})*)\s*(ribu|rb|k)?\b|\b(\d+)\s*(ribu|rb|k)\b", q)
    if amount:
        n = int((amount[1] or amount[3]).replace(".", ""))
        return n * (1000 if amount[2] or amount[4] else 1) - int("di bawah" in q or "dibawah" in q)
    return None


def phrase(q, word):
    return bool(re.search(r"(?<!\w)" + re.escape(word.lower()) + r"(?!\w)", q))


def normalize(text):
    return " ".join(re.sub(r"[^\w.]+", " ", text.lower()).split()).strip(".")


# Match administrative names longest first. Kabupaten Bandung is also
# a prefix of Kabupaten Bandung Barat, so remove each match before the next.
REGIONS = {
    "Kabupaten Bandung Barat": r"\b(?:(?:kabupaten |kab\.? )?bandung barat|kbb)\b",
    "Kabupaten Bandung": r"\b(?:kabupaten bandung|kab\.? bandung|kab bandung|bandung kabupaten)\b",
    "Kota Bandung": r"\b(?:kota bandung|bandung kota)\b",
    "Kota Cimahi": r"\b(?:kota )?cimahi\b",
}


def scope(q):
    regions = []
    for region, pattern in REGIONS.items():
        if re.search(pattern, q):
            regions.append(region)
            q = re.sub(pattern, " ", q)
    return tuple(regions), q


class Index:
    def __init__(self, places):
        self.places = places
        self.ids = tuple(places)
        self.names = {
            "baksil": "baksil", "forest walk": "baksil", "kaa": "kaa", "mkaa": "kaa", "museum kaa": "kaa",
            "museum asia afrika": "kaa", "museum konferensi asia afrika": "kaa",
            "gedung sate": "sate", "cikapundung": "teras", "braga": "braga",
            "museum kota": "kota", "museum pos": "pos", "gedung indonesia menggugat": "gim",
            "balai kota": "balkot", "taman sejarah": "sejarah", "geologi": "geologi",
            "mupenas": "upi", "sri baduga": "baduga", "alun alun": "alun",
        }
        self.zones = {z for p in places.values() for z in p.zone}
        documents = []
        for p in places.values():
            self.names[normalize(p.name)] = p.id
            for alias in p.aliases:
                self.names[normalize(alias)] = p.id
            documents.append(normalize(" ".join((p.name, p.description, p.category,
                                                  p.area, p.setting, *p.tags))))
        self.vectorizer = TfidfVectorizer(ngram_range=(1, 2), sublinear_tf=True)
        self.matrix = self.vectorizer.fit_transform(documents)

    def nearby(self, q, old=Filters()):
        """Collect an explicit area and ticket cap, one at a time if needed."""
        regions, _ = scope(q)
        area = next((p.area for p in self.places.values() if phrase(q, p.area)), "")
        zone = next((z for z in sorted(self.zones) if phrase(q, z)), "")
        if not (area or zone or regions):
            area, zone, regions = old.area, old.zone, old.regions
        cap = limit(q)
        if cap is None:
            cap = old.budget
        category = next((c for c in ("museum", "taman", "heritage") if phrase(q, c)), old.category)
        filters = replace(old, area=area, zone=zone, regions=regions, budget=cap, category=category)
        missing = []
        if not (area or zone or regions):
            missing.append("Kamu di kawasan mana di Bandung Raya?")
        if cap is None:
            missing.append("Harga tiket maksimal berapa per orang?")
        if missing:
            return Result(" ".join(missing), filters=filters, clarify_nearby=True)
        query = " ".join([category, area, zone, *regions, f"maksimal Rp{cap}"])
        return self.retrieve(query)

    def retrieve(self, message, previous=None):
        q = normalize(message)
        old = previous.filters if previous else Filters()
        if previous and q in {"lainnya", "yang lain", "lanjut", "berikutnya", "lihat lainnya"}:
            if not previous.remaining:
                return Result("Itu semua hasil yang cocok. Coba wilayah atau minat lain.")
            batch = previous.remaining
            return Result("Ini pilihan berikutnya.", batch[:3], old, remaining=batch[3:])
        if re.search(r"\b(antre\w*|antri\w*|ramai|sekarang|hari ini|cuaca|macet|kuota|real time|terkini)\b", q):
            if re.search(r"\b(?:antre|antri)\w*\b", q):
                return Result("Aku tidak punya data antrean langsung. Cek kanal resmi pengelola sebelum berangkat.")
            return Result("Aku belum punya data langsung. Cek kanal pengelola untuk kondisi terkini.")
        if re.search(r"\b(itinerary|itinerari|rute|jadwal perjalanan|ongkos|transportasi)\b", q):
            return Result("Aku baru bisa membantu pencarian tempat, jam buka dan tiket. Coba “Museum gratis”.")
        if re.search(r"\b(laptop|programming|coding|pajak|resep|memasak|politik|jakarta|bali|surabaya)\b", q):
            return Result("Aku khusus membantu wisata di Bandung Raya. Mau cari museum atau wisata alam?")
        if re.search(r"\b(dekat situ|dekat sini|sekitar sini|dekat sana|terdekat)\b", q) or (
                phrase(q, "di sana") and (not previous or len(previous.ids) != 1)):
            if not re.search(r"\b(?:murah|hemat|terjangkau)\b", q):
                return Result("Titik awalmu di mana? Sebutkan kawasan di Bandung Raya supaya aku bisa menyaring pilihan.")
            return self.nearby(q)
        if previous and getattr(previous, "clarify_nearby", False):
            return self.nearby(q, previous.filters)
        if re.search(r"\b(parkir|toilet|wifi|kursi roda|fasilitas|nomor telepon|hidden gem\w*)\b", q):
            return Result("Data itu belum tersedia di katalog. Cek langsung ke pengelola sebelum berangkat.")
        if q in ("halo", "hai", "hi", "pagi", "hello"):
            return Result("Hai! Mau cari wisata alam, spot foto, atau museum di Bandung Raya?")

        all_places = phrase(q, "semua")
        area = next((p.area for p in self.places.values() if phrase(q, p.area)), "")
        zone = next((z for z in sorted(self.zones) if phrase(q, z)), "")
        regions, local_query = scope(q)
        named_day = re.search(r"\b(senin|selasa|rabu|kamis|jumat|sabtu|minggu)\b", q)
        weekday = named_day[0] if named_day else ""
        day = ""
        if re.search(r"\b(sabtu|minggu|akhir pekan|weekend|hari libur|tanggal merah)\b", q):
            day = "akhir pekan"
        elif re.search(r"\b(senin|selasa|rabu|kamis|jumat|hari kerja|weekday)\b", q):
            day = "hari kerja"
        follow = bool(re.search(
            r"\b(yang|kalau|tadi|tersebut|itu|di sana|ganti|aja|saja|lebih|lainnya|juga|jadi|tetap)\b|"
            r"\b(tiket|jam|alamat|lokasi|harga|biaya|buka|tutup|durasi|berapa|budget|bujet)\w*\b", q))
        ordinal = re.search(r"\b(pertama|kedua|ketiga|nomor \d+)\b", q)
        focus = next((self.names[n] for n in sorted(self.names, key=len, reverse=True)
                      if phrase(q, n) and self.names[n] in self.places), "")
        if ordinal and not focus:
            num = {"pertama": 1, "kedua": 2, "ketiga": 3}.get(ordinal[0])
            num = num or int(ordinal[0].split()[-1])
            if not previous or not 1 <= num <= len(previous.ids):
                return Result("Pilihan nomor berapa dari daftar terakhir? Kamu juga bisa sebutkan namanya.")
            focus = previous.ids[num - 1]
        category = next((w for w in ("museum", "taman", "heritage") if phrase(q, w)), "")
        if focus and phrase(q, normalize(self.places[focus].name)):
            category = ""
        settings = re.findall(r"\b(indoor|outdoor)\b", q)
        setting = settings[-1] if settings else ""
        if re.search(r"\b(hujan|dalam ruangan|berteduh)\b", q):
            setting = "indoor"
        if "luar ruangan" in q:
            setting = "outdoor"
        visitor = next((w for w in ("mahasiswa upi", "mahasiswa", "pelajar", "umum")
                        if phrase(q, w)), "")
        cap = limit(q)
        # Extract meaningful terms only. Generic words must not invent matches.
        stop = {"di", "dan", "dari", "dengan", "untuk", "yang", "ke", "saat", "pada",
                "kota", "bandung", "jalan", "tempat", "wisata", "area", "lihat", "ini",
                "dalam", "museum", "taman", "indoor", "outdoor", "heritage", "koleksi",
                "dekat", "ada", "waktu", "sebelum", "datang", "kunjungi", "sekitar", "jam",
                "angka", "tiket", "akhir", "pekan", "berubah", "hari", "itu"}
        stop.update({"raya", "bawah", "kategori", "kawasan", "mana", "kamu", "ingin", "bisa", "saja", "sebutkan", "barat", "kabupaten", "semua",
                     "pilihan", "juga", "lain", "baru", "cari", "suka", "kerja", "hari", "harga",
                     "biaya", "tarif", "berapa", "buka", "pagi", "akses", "reguler", "biasa", "daftar", "lokasi", "tersebut", "mau", "tujuan", "tiketnya", "punya",
                     "khusus", "termasuk", "per", "dengan", "coba", "tengah", "lama", "main"})
        terms = [w for w in local_query.split() if w in self.vectorizer.vocabulary_
                 and w not in stop
                 and w not in zone.lower().split() and w not in area.lower().split() and w not in visitor.split()]
        topic = " ".join(terms)
        if "spot foto" in q:
            topic = "foto"
        if "wisata alam" in q:
            topic = "alam"
        if "jalan kaki" in q:
            topic = "jalan kaki"
        if focus:
            topic = ""
        specific = bool(category or area or zone or regions or topic or focus or all_places)
        carry = previous and not focus and not all_places and (
            follow or not specific and (day or setting or visitor or cap is not None))
        if category and category != old.category and not setting and not re.search(r"\b(ganti|tetap|kalau)\b", q):
            carry = False
        base = old if carry else Filters(visitor=old.visitor)
        if ordinal and previous:
            base = replace(base, day=old.day, weekday=old.weekday)
        if carry and (regions or area or zone):
            base = replace(base, regions=(), zone="", area="", focus="")
        if carry and category and category != old.category:
            base = replace(base, focus="", topic="")
        if carry and setting and setting != old.setting:
            base = replace(base, focus="", topic="")
        if carry and not (specific or setting or cap is not None) and len(previous.ids) == 1:
            focus = previous.ids[0]
        if carry and not (specific or setting or cap is not None or visitor or day) and len(previous.ids) > 1:
            return Result("Kamu maksud tempat yang mana? Sebut namanya atau nomor dari daftar tadi.")
        if not (specific or setting or cap is not None or carry):
            if q not in ("bandung raya", "wisata bandung raya", "bandung", "wisata bandung", "rekomendasi wisata bandung", "destinasi", "wisata",
                         "tempat wisata di bandung", "apa saja tempat wisata menarik di bandung"):
                return Result("Aku bisa bantu cari wisata Bandung Raya. Sebutkan tempat atau minatmu, misalnya “museum gratis”.")
        f = Filters(category or base.category, setting or base.setting, area or base.area,
                    topic or base.topic, cap if cap is not None else base.budget,
                    visitor or base.visitor, focus or base.focus,
                    regions or base.regions, zone or base.zone, day or base.day,
                    weekday if day else base.weekday)
        query = self.vectorizer.transform([f.topic])
        scores = (self.matrix @ query.T).toarray().ravel()
        matches = []
        for key, score in zip(self.ids, scores):
            p = self.places[key]
            if (f.regions and p.region not in f.regions) or (f.zone and f.zone not in p.zone):
                continue
            if f.focus and f.focus != key:
                continue
            if f.category and p.category.lower() != f.category or f.area and p.area != f.area:
                continue
            if f.setting and p.setting.lower() != f.setting:
                continue
            if f.weekday in p.closed_days:
                if f.focus == key:
                    return Result(f"{p.name} tutup pada {f.weekday.title()} menurut jadwal reguler. {p.opening_hours}")
                continue
            if f.budget is not None and fare(p, f.visitor, f.day) > f.budget:
                continue
            if f.topic and not score:
                continue
            matches.append((key, float(score)))
        if not matches:
            return Result("Belum ada yang cocok di katalog. Coba ubah kategori atau batas tiket.", filters=f)
        if all_places:
            return Result(f"Ada {len(matches)} destinasi dalam daftar ini.",
                          tuple(key for key, _ in matches), f)
        matches.sort(key=lambda item: -item[1])
        selected = matches[:3]
        ids, ranks = zip(*selected)
        p = self.places[ids[0]]
        if len(ids) == 1:
            price = (rupiah(fare(p, f.visitor, f.day)) if p.price_type == "tetap"
                     else price_label(p, f.day))
            if re.search(r"\b(alamat|lokasi|di mana|dimana)\w*\b", q):
                text = f"{p.name} ada di {p.address}, {p.area}, {p.region}."
            elif "durasi" in q or "berapa lama" in q:
                text = f"Siapkan sekitar {p.duration_min} menit untuk berkunjung ke {p.name}."
            else:
                text = f"{p.name} · Tiket {f.visitor} {price}. {p.opening_hours}"
        else:
            text = f"Ada {len(matches)} pilihan. " + (
                f"Ini {len(ids)} rekomendasi pertama." if len(matches) > len(ids) else "Ini daftarnya.")
        return Result(text, ids, f, ranks, True, tuple(key for key, _ in matches[3:]))
