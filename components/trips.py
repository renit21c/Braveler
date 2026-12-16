"""Komponen perencanaan dan bukti eksekusi fungsi untuk demo."""
from datetime import time
from html import escape
from urllib.parse import quote_plus

import streamlit as st

from core.adaptive import REVISE, Revision, revise, trim_history
from core.catalog import rupiah
from core.chatbot import trip_turn
from core.planner import DAYS, HUBS, MODES, VISITORS, Request, clock, minutes, run_tool
from core.trip_tools import PLAN


def money(value):
    return rupiah(value) if value else "Rp0"


@st.dialog("Itinerary sehari")
def trip_form(index):
    places = list(index.places.values())
    areas = sorted({p.area for p in places})
    regions = sorted({p.region for p in places})
    names = sorted(p.name for p in places)
    with st.form("day_plan"):
        left, right = st.columns(2)
        asal = left.selectbox("Berangkat dari", [*HUBS, *areas, *names])
        hari = right.selectbox("Hari", DAYS, index=5, format_func=str.title)
        start = left.time_input("Mulai (WIB)", time(9))
        end = right.time_input("Selesai (WIB)", time(16))
        moda = left.selectbox("Transportasi", MODES, format_func=str.title)
        people = right.number_input("Jumlah orang", 1, 100, 1)
        budget = left.number_input("Bujet (Rp)", 0, 1_000_000_000, 100000, 5000)
        basis = right.selectbox("Jenis bujet", ["total", "per orang"])
        visitor = left.selectbox("Tarif", VISITORS, format_func=str.title)
        area = right.selectbox("Kawasan tujuan", ["Bandung Raya", *regions, *sorted(index.zones), *areas])
        interest = left.selectbox("Minat", ["Bebas", "Sejarah", "Museum", "Alam", "Foto", "Kuliner",
                                             "Keluarga", "Edukasi", "Seni", "Kebun teh"])
        setting = right.selectbox("Tipe tempat", ["Bebas", "Indoor", "Outdoor"])
        required = st.multiselect("Hanya kunjungi tempat ini (opsional)", names, max_selections=5,
                                  placeholder="Pilih hingga lima tujuan")
        back = st.checkbox("Kembali ke titik awal sebelum selesai", value=True)
        st.caption("Biaya mencakup tiket dan simulasi transportasi. Makan, parkir dan wahana tambahan belum dihitung.")
        if st.form_submit_button("Susun perjalanan", type="primary", width="stretch"):
            req = Request(hari=hari, mulai=start.strftime("%H:%M"), selesai=end.strftime("%H:%M"),
                          asal=asal, moda=moda, orang=people, budget=budget, basis=basis,
                          pengunjung=visitor, kawasan=area, kembali=back, tujuan=required,
                          minat="" if interest == "Bebas" else interest.lower(),
                          tipe="" if setting == "Bebas" else setting.lower())
            trip = run_tool(PLAN, req, index)
            if trip.issue:
                st.warning(trip.issue)
            else:
                label = f"Itinerary {area} · {hari.title()} {req.mulai}–{req.selesai} · {money(budget)} {basis}"
                st.session_state.turns.append(trip_turn(label, trip, index=index))
                trim_history(st.session_state.turns)
                st.rerun()


@st.dialog("Ubah itinerary")
def revision_form(active, index):
    r = active.request
    st.caption(f"{r.hari.title()} · Dari {r.asal} · {r.orang} orang · Estimasi {money(active.total)}")
    with st.form("adjust_plan"):
        completed = st.selectbox("Sudah selesai sampai tujuan mana?",
                                 range(active.completed, len(active.stops) + 1),
                                 format_func=lambda n: f"{n}. {index.places[active.stops[n - 1].key].name}"
                                 if n else "Belum ada")
        left, right = st.columns(2)
        now = left.time_input("Lanjut pukul (opsional)", value=None, step=300)
        end = minutes(r.selesai)
        until = right.time_input("Batas selesai (WIB)", time(end // 60, end % 60), step=300)
        budget = left.number_input("Bujet (Rp)", 0, 1_000_000_000, r.budget, 5000)
        basis = right.selectbox("Jenis bujet", ["total", "per orang", "sisa rombongan"],
                                index=int(r.basis == "per orang"))
        settings = ["", "indoor", "outdoor"]
        setting = left.selectbox("Tujuan berikutnya", settings, index=settings.index(r.tipe),
                                 format_func=lambda v: v.title() or "Bebas")
        mode = right.selectbox("Transportasi lanjutan", MODES, index=MODES.index(r.moda), format_func=str.title)
        skip = st.selectbox("Lewati satu tujuan (opsional)", [None, *range(active.completed + 1, len(active.stops) + 1)],
                            format_func=lambda n: f"{n}. {index.places[active.stops[n - 1].key].name}"
                            if n else "Tidak ada")
        back = st.checkbox("Kembali ke titik awal", value=r.kembali)
        st.caption("Jam dan biaya kunjungan yang sudah selesai dikunci. Kosongkan jam lanjut untuk mengikuti jadwal.")
        if st.form_submit_button("Hitung ulang", type="primary", width="stretch"):
            change = Revision(selesai_kunjungan=completed, sekarang=now.strftime("%H:%M") if now else None,
                              selesai=until.strftime("%H:%M"), budget=budget, basis=basis, sisa=basis == "sisa rombongan",
                              tipe=setting, moda=mode, lewati=skip, kembali=back)
            trip = revise(active, change, index)
            if trip.issue:
                st.warning(trip.issue)
            else:
                label = f"Ubah itinerary · {completed} selesai · {money(budget)} {basis} · {setting or 'bebas'}"
                st.session_state.turns.append(trip_turn(label, trip, index=index))
                trim_history(st.session_state.turns)
                st.rerun()


def render_trip(trip, places):
    r = trip.request
    if trip.issue:
        if trip.tool == REVISE:
            return
        st.caption("Ketik “batal” untuk mengakhiri permintaan ini.")
        return
    planning = trip.tool in (PLAN, REVISE)
    if trip.tool == REVISE:
        rows = "".join(f"<div>{escape(note)}</div>" for note in trip.changes)
        st.html(f'<div class="trip-changes"><b>Estimasi {money(trip.previous_total)} → {money(trip.total)}</b>'
                f'{rows}</div>')
        st.caption(f"Lanjut {clock(trip.resume_at)} WIB · Sisa waktu {minutes(r.selesai) - trip.resume_at} menit "
                   + ("termasuk perjalanan pulang" if r.kembali else "sampai batas selesai"))
        if trip.completed:
            st.caption(f"Terpakai sekitar {money(trip.spent)} · Tersedia {money(r.total - trip.spent)} · "
                       f"Biaya lanjutan {money(trip.total - trip.spent)}")
    if planning:
        st.html(f'<div class="trip-totals">'
                f'<div>Estimasi total<b>{money(trip.total)}</b></div>'
                f'<div>Sisa bujet<b>{money(r.total - trip.total)}</b></div></div>')
        st.caption(f"Bujet total {money(r.total)} · Tiket {money(trip.tickets)} · "
                   f"Transportasi {money(trip.travel)} · {r.orang} orang ({r.pengunjung})")
        mode = f"Moda lanjutan · {r.moda}" if trip.completed else r.moda.title()
        st.text(f"{r.mulai}–{r.selesai} WIB · Dari {r.asal} · {mode} · "
                + ("Pulang ke titik awal" if r.kembali else "Selesai di tujuan terakhir"))
    for num, s in enumerate(trip.stops, 1):
        p = places[s.key]
        link = "https://www.google.com/maps/search/?api=1&query=" + quote_plus(
            f"{p.name}, {p.address}, {p.area}, {p.region}")
        if planning:
            wait = f" · Tunggu {s.start - s.arrive} menit" if s.start > s.arrive else ""
            st.caption(f"{clock(s.depart)} → {clock(s.arrive)} · Perjalanan {s.arrive - s.depart} menit "
                       f"({money(s.travel)}){wait}")
        title = f"{clock(s.start)}–{clock(s.end)}" if planning else f"{num:02d}"
        done = num <= trip.completed
        label = f"{num}. {p.name}" if planning else p.name
        badge = "Selesai" if done else p.setting if planning else ""
        st.html(f'<div class="trip-stop{" done" if done else ""}"><strong>{title}</strong>'
                f'<b>{escape(label)}</b><span>{escape(badge)}</span></div>')
        url = p.price_url or p.source_url
        st.markdown(f"[{p.area}, {p.region}]({link}) · "
                    f"[Tiket]({url}) {money(s.tickets // r.orang)} × {r.orang} = **{money(s.tickets)}**")
        if planning:
            st.caption(f"{p.duration_min} menit · [Jam reguler]({p.source_url}) · {p.opening_hours}")
    if planning and r.kembali:
        depart = max(trip.stops[-1].end, trip.resume_at)
        st.text(f"{clock(depart)} → {clock(depart + trip.back_minutes)} · Kembali ke {r.asal} "
                f"({trip.back_minutes} menit · {money(trip.back_cost)})")
    if any(s.key in {"kaa", "bosscha"} for s in trip.stops):
        st.warning("Cek reservasi dan ketersediaan sesi museum atau observatorium sebelum berangkat.")
    st.caption("Tarif rentang memakai batas atas. Harga mulai bisa naik. Makan, parkir, wahana dan hari libur khusus belum diperhitungkan.")
    if planning:
        st.caption("Waktu dan biaya perjalanan adalah simulasi zona, tanpa data lalu lintas atau jadwal angkutan aktual.")
    with st.expander("Rincian fungsi Python"):
        st.code(trip.tool, language=None)
        st.json({"parameter": r.model_dump(exclude_none=True), "destinasi": [s.key for s in trip.stops],
                 "tiket": trip.tickets, "transportasi": trip.travel, "total": trip.total,
                 "selesai_kunjungan": trip.completed, "terpakai": trip.spent,
                 "lanjut": clock(trip.resume_at) if trip.tool == REVISE else None,
                 "dilewati": list(trip.excluded)})
