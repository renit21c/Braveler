"""Komponen perencanaan dan bukti eksekusi fungsi untuk demo."""
from datetime import time
from html import escape
from urllib.parse import quote_plus

import streamlit as st

from core.catalog import rupiah
from core.chatbot import trip_turn
from core.planner import DAYS, HUBS, MODES, VISITORS, Request, clock, run_tool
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
                st.session_state.turns.append(trip_turn(label, trip))
                del st.session_state.turns[:-12]
                st.rerun()


def render_trip(trip, places):
    r = trip.request
    if trip.issue:
        st.caption("Ketik “batal” untuk mengakhiri permintaan ini.")
        return
    planning = trip.tool == PLAN
    if planning:
        st.html(f'<div class="trip-totals">'
                f'<div>Estimasi total<b>{money(trip.total)}</b></div>'
                f'<div>Sisa bujet<b>{money(r.total - trip.total)}</b></div></div>')
        st.caption(f"Bujet total {money(r.total)} · Tiket {money(trip.tickets)} · "
                   f"Transportasi {money(trip.travel)} · {r.orang} orang ({r.pengunjung})")
        st.text(f"{r.mulai}–{r.selesai} WIB · Dari {r.asal} · {r.moda.title()} · "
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
        st.html(f'<div class="trip-stop"><strong>{title}</strong><b>{escape(p.name)}</b></div>')
        url = p.price_url or p.source_url
        st.markdown(f"[{p.area}, {p.region}]({link}) · "
                    f"[Tiket]({url}) {money(s.tickets // r.orang)} × {r.orang} = **{money(s.tickets)}**")
        if planning:
            st.caption(f"{p.duration_min} menit · [Jam reguler]({p.source_url}) · {p.opening_hours}")
    if planning and r.kembali:
        depart = trip.stops[-1].end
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
                 "tiket": trip.tickets, "transportasi": trip.travel, "total": trip.total})
