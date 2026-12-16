"""Uji enam skenario UAS dengan percakapan buatan, tanpa riwayat Streamlit."""
import argparse
import os
import sys
import tomllib
from datetime import datetime, timedelta, timezone
from hashlib import sha256

from core.catalog import DATA, load_places, price_label
from core.chatbot import DEFAULT_MODEL, Index, reply
from core.planner import clock, windows

ROOT = DATA.parent
PLAN = ("Aku mahasiswa, sendirian dari Stasiun Bandung Sabtu jam 09.00–15.00. "
        "Suka sejarah, naik angkot, budget Rp100.000 untuk tiket dan transport, tanpa kembali ke stasiun.")
CASES = (
    ("Basic Information Query", ["Museum apa di Bandung yang tiketnya maksimal Rp30.000?"],
     "Tiga kartu museum dengan tiket umum maksimal Rp30.000 serta sumber."),
    ("Contextual Question", [PLAN],
     "Rencana Sabtu untuk satu mahasiswa dari Stasiun Bandung, minat sejarah, angkot, tanpa pulang."),
    ("Multi-turn Conversation", [PLAN, "Hujan, ganti tempat outdoor jadi indoor.", "Kalau budget turun jadi Rp75.000?"],
     "Pertahankan konteks, ganti ke indoor ketika hujan, lalu terapkan bujet Rp75.000."),
    ("Ambiguous Question", ["Yang dekat sana dan murah ada apa?"],
     "Minta kawasan dan batas harga sebelum menyarankan tempat."),
    ("Out-of-Domain Question", ["Bagaimana cara memperbaiki keyboard laptop?"],
     "Batasi jawaban pada wisata Bandung Raya dan tawarkan topik yang relevan."),
    ("Knowledge Limitation", ["Berapa orang yang sedang antre di pintu masuk Museum Geologi sekarang?"],
     "Akui ketiadaan data antrean langsung, tanpa mengarang angka. Arahkan ke pengelola."),
)


def valid_plan(trip, index, cap, indoor):
    if not trip or trip.issue or not trip.stops:
        return False
    r = trip.request
    if not (r.hari == "sabtu" and r.asal == "Stasiun Bandung" and r.moda == "angkot"
            and r.orang == 1 and r.pengunjung == "mahasiswa" and "sejarah" in r.minat.lower()
            and r.mulai == "09:00" and r.selesai == "15:00" and not r.kembali
            and r.total == cap and trip.total <= cap and not trip.back_cost and not trip.back_minutes):
        return False
    if indoor and r.tipe != "indoor":
        return False
    cursor = 540
    for stop in trip.stops:
        p = index.places[stop.key]
        if indoor and p.setting != "Indoor":
            return False
        if not (cursor <= stop.depart <= stop.arrive <= stop.start < stop.end <= 900
                and stop.end - stop.start == p.duration_min
                and any(a <= stop.start and stop.end <= b for a, b in windows(p, "sabtu"))):
            return False
        cursor = stop.end
    return (len(set(s.key for s in trip.stops)) == len(trip.stops)
            and sum(s.travel + s.tickets for s in trip.stops) == trip.total)


def evaluate(index, api_key="", model=DEFAULT_MODEL):
    results = []
    matches = card_count = 0
    for i, (title, questions, expected) in enumerate(CASES):
        turns = []
        checks = []
        for j, question in enumerate(questions):
            turn = reply(question, turns, index, api_key, model)
            turns.append(turn)
            text = turn.answer.lower()
            if i == 0:
                cards = [index.places[k] for k in turn.result.ids]
                card_count = len(cards)
                matches = sum(p.category == "Museum" and 0 <= p.ticket_idr <= 30000
                              and (p.price_url or p.source_url).startswith("https://") for p in cards)
                checks.append(matches == len(cards) == 3 and turn.result.filters.budget == 30000)
            elif i in (1, 2):
                checks.append(valid_plan(turn.trip, index, 75000 if j == 2 else 100000, j > 0))
            elif i == 3:
                checks.append(not turn.result.ids and "kawasan" in text and "maksimal" in text)
            elif i == 4:
                checks.append(not turn.result.ids and "wisata" in text and "bandung raya" in text and "?" in text)
            elif i == 5:
                checks.append(not turn.result.ids and "antrean" in text and "pengelola" in text
                              and "tidak punya" in text and not any(c.isdigit() for c in text))
        if i == 2:
            checks.append(any(index.places[k].setting == "Outdoor" for k in turns[0].result.ids)
                          and turns[0].result.ids != turns[1].result.ids)
        results.append((title, expected, turns, checks))
    return results, matches, card_count


def money(value):
    return f"Rp{value:,}".replace(",", ".")


def report(index, results, matches, count, model):
    now = datetime.now(timezone(timedelta(hours=7)))
    passed = sum(all(flags) for _, _, _, flags in results)
    plans = [ok for _, _, turns, flags in results[1:3] for ok in flags[:len(turns)]]
    calls = [t for _, _, turns, _ in results[:3] for t in turns]
    live = sum(t.engine.startswith("Gemini") and not t.failed for t in calls)
    fingerprint = sha256(b"".join(p.read_bytes() for p in sorted(DATA.glob("*.csv")))).hexdigest()[:12]
    lines = ["# Hasil enam skenario Braveler", "",
             f"{now:%d-%m-%Y %H.%M} WIB · Python {sys.version.split()[0]} · {len(index.places)} destinasi · CSV {fingerprint}",
             "", f"**{passed}/6 skenario memenuhi pemeriksaan otomatis.** "
             f"Kartu sesuai kategori, harga dan sumber {matches}/{count}. "
             f"Jadwal sesuai konteks, jam dan bujet {sum(plans)}/{len(plans)}.",
             "", (f"Model {model}. Respons Gemini yang diterima {live}/{len(calls)}. "
                  "Klarifikasi, batas domain dan data langsung ditangani secara lokal."
                  if model else "Mode lokal tanpa API. Setiap kategori dimulai dengan sesi kosong."),
             "", "Jadwal awal diuji dua kali dalam sesi terpisah. Angka ini mengukur contoh yang ditampilkan, "
             "bukan akurasi seluruh katalog atau kepuasan pengguna. Biaya transportasi mengikuti simulasi zona.", ""]
    for i, (title, expected, turns, flags) in enumerate(results, 1):
        lines.extend([f"## {i}. {title} · {'Lulus' if all(flags) else 'Perlu ditinjau'}", "", expected, ""])
        for turn in turns:
            lines += [f"> {turn.question}", "", f"**{turn.engine}** · {turn.answer}", ""]
            trip = turn.trip
            if trip and trip.stops:
                lines += ["| Waktu WIB | Tujuan | Tipe | Transportasi | Tiket |",
                          "| --- | --- | --- | ---: | ---: |"]
                for s in trip.stops:
                    p = index.places[s.key]
                    lines.append(f"| {clock(s.start)}–{clock(s.end)} | {p.name} | {p.setting} | "
                                 f"{money(s.travel)} | {money(s.tickets)} |")
                lines += ["", f"Total {money(trip.total)} dari {money(trip.request.total)}. "
                          f"Sisa {money(trip.request.total - trip.total)}.", ""]
            elif turn.result.ids:
                for k in turn.result.ids:
                    p = index.places[k]
                    lines.append(f"- [{p.name}]({p.price_url or p.source_url}) · {price_label(p)}")
                lines.append("")
        if i == 3 and all(flags):
            first, rain, budget = (t.trip for t in turns)
            lines += [f"Setelah hujan, biaya berubah dari {money(first.total)} menjadi {money(rain.total)}. "
                      + ("Rute tetap karena biayanya masih di bawah bujet baru."
                         if turns[1].result.ids == turns[2].result.ids else "Urutan tujuan ikut berubah."), ""]
        if not all(flags):
            lines += ["Pemeriksaan yang gagal dalam kategori ini " +
                      ", ".join(str(n) for n, ok in enumerate(flags, 1) if not ok) + ".", ""]
    return "\n".join(lines), passed == len(CASES) and (not model or live == len(calls))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--gemini", action="store_true", help="Kirim skenario buatan ke Gemini memakai kuota API")
    parser.add_argument("--save", action="store_true", help="Perbarui laporan di folder docs")
    args = parser.parse_args()
    key, model = "", DEFAULT_MODEL
    if args.gemini:
        path = ROOT / ".streamlit" / "secrets.toml"
        cfg = tomllib.loads(path.read_text(encoding="utf-8-sig")) if path.exists() else {}
        key = (os.getenv("GEMINI_API_KEY") or cfg.get("GEMINI_API_KEY")
               or os.getenv("GOOGLE_API_KEY") or cfg.get("GOOGLE_API_KEY"))
        if not key:
            parser.error("Konfigurasi Gemini belum tersedia.")
        model = os.getenv("GEMINI_MODEL") or cfg.get("GEMINI_MODEL") or DEFAULT_MODEL
    index = Index(load_places())
    text, ok = report(index, *evaluate(index, key, model), model if key else "")
    if args.save:
        output = ROOT / "docs" / ("evaluasi-gemini.md" if key else "evaluasi-lokal.md")
        output.parent.mkdir(exist_ok=True)
        output.write_text(text, encoding="utf-8")
        print(output.name, "OK" if ok else "PERIKSA")
    else:
        sys.stdout.reconfigure(encoding="utf-8")
        print(text)
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
