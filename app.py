"""Temukan destinasi dan susun rencana wisata di Bandung Raya sesuai minat, waktu, dan bujetmu."""
import base64
import csv
import os
from html import escape
from pathlib import Path
from urllib.parse import quote_plus

import streamlit as st

from components.trips import render_trip, revision_form, trip_form
from core.adaptive import active_trip, recover_progress, trim_history
from core.catalog import load_places, price_label, rupiah
from core.chatbot import DEFAULT_MODEL, reply, trip_turn
from core.retrieval import Index

ASSETS = Path(__file__).resolve().parent / "assets"
st.set_page_config(page_title="Braveler", page_icon=":material/explore:", layout="wide")


def asset(filename):
    return base64.b64encode((ASSETS / filename).read_bytes()).decode("ascii")


css = (ASSETS / "styles.css").read_text(encoding="utf-8")
fonts = "".join(
    f"@font-face{{font-family:Poppins;font-weight:{weight};font-display:swap;"
    f"src:url(data:font/woff2;base64,{asset(f'fonts/files/poppins-latin-{weight}-normal.woff2')}) format('woff2')}}"
    for weight in (400, 500, 600, 700)
)
st.html("<style>" + fonts + css.replace("BANDUNG_SVG", asset("bandung.svg"))
        .replace("LOGO_SVG", asset("logo.svg")) + "</style>")
try:
    places = load_places()
except (OSError, TypeError, ValueError, KeyError, csv.Error):
    st.error("Katalog belum bisa dibaca. Periksa isi dan format data/destinations.csv.")
    st.stop()

@st.cache_resource
def build_index(records):
    return Index(records)


def config(name):
    if os.getenv(name):
        return os.environ[name].strip()
    try:
        return str(st.secrets.get(name, "")).strip()
    except FileNotFoundError:
        return ""


api_key = config("GEMINI_API_KEY") or config("GOOGLE_API_KEY")
model = config("GEMINI_MODEL") or DEFAULT_MODEL
mode = "Gemini + katalog" if api_key else "Katalog lokal"
index = build_index(places)
history = st.session_state.setdefault("turns", [])


def reset():
    history.clear()
    st.session_state.pop("pending", None)


def submit(question):
    if question and question.strip():
        st.session_state.pending = question.strip()


def show_place(place, number, day):
    maps = "https://www.google.com/maps/search/?api=1&query=" + quote_plus(
        f"{place.name}, {place.address}, {place.area}, {place.region}"
    )
    price = price_label(place, day)
    if place.ticket_idr != place.student_idr:
        price += " umum · " + rupiah(place.student_idr) + " pelajar"
        if place.university_idr == place.student_idr:
            price += "/mahasiswa"
    if place.upi_idr is not None:
        price += " · " + rupiah(place.upi_idr) + " mahasiswa UPI"
    with st.container(border=True):
        st.html(f'<div class="meta">{place.category} &nbsp; / &nbsp; {place.setting}</div>'
                f'<div class="name">{number}. {escape(place.name)}</div>')
        st.write(place.description)
        st.markdown(f":material/location_on: [{place.address}, {place.area}, {place.region}]({maps})  \n"
                    f":material/schedule: {place.opening_hours}  \n"
                    f":material/confirmation_number: **{price}**")
        extra = f" · [Harga tiket]({place.price_url})" if place.price_url else ""
        st.caption(f"Estimasi kunjungan {place.duration_min} menit · "
                   f"[Sumber]({place.source_url}){extra} · Dicek {place.checked_at:%d/%m/%Y}")


def retrieval_details(result):
    if not result.scores:
        return
    f = result.filters
    filters = [v for v in (*f.regions, f.zone, f.area, f.weekday or f.day, f.category, f.setting, f.visitor) if v]
    if f.budget is not None:
        filters.append(f"maks. {rupiah(f.budget)}")
    with st.expander("Dasar rekomendasi"):
        st.caption("Filter · " + " · ".join(filters))
        if f.topic:
            st.caption(f"Kecocokan TF-IDF untuk “{f.topic}” · Skor 0–1, bukan probabilitas.")
        for key, score in zip(result.ids, result.scores):
            if key in places:
                label = f"{score:.3f} · " if f.topic else ""
                st.caption(label + places[key].name)


def composer():
    st.chat_input("Tanya wisata atau minta itinerary…", max_chars=350, key="query",
                  on_submit=lambda: submit(st.session_state.query))


pending = st.session_state.pop("pending", None)
with st.container(horizontal=True, vertical_alignment="center", key="nav"):
    st.html('<div class="brand">Braveler</div>')
    if history or pending:
        st.button("Chat baru", icon=":material/add:", on_click=reset)
    else:
        if st.button("Buat itinerary", icon=":material/route:", type="secondary"):
            trip_form(index)

if not history and not pending:
    st.html("""
    <div class="hero">
      <div class="eyebrow">Panduan wisata</div>
      <h1>Mau ke mana<br>di <em>Bandung?</em></h1>
      <div class="sub">Temukan tempat seru sesuai minat dan bujetmu.</div>
    </div>""")
    with st.container(key="ask"):
        composer()
    st.html('<div class="section">Jelajahi Bandung Raya</div>')
    with st.container(horizontal=True, key="ideas"):
        for label, icon in [("Wisata alam", "forest"), ("Museum gratis", "account_balance"),
                            ("Spot foto", "photo_camera"), ("Semua destinasi", "explore")]:
            st.button(label, icon=f":material/{icon}:", on_click=submit, args=(label,))
    with st.container(horizontal=True, key="regions"):
        for region in dict.fromkeys(p.region for p in places.values()):
            label = region.replace("Kabupaten Bandung Barat", "Bandung Barat").replace("Kabupaten", "Kab.")
            count = sum(p.region == region for p in places.values())
            st.button(f"{label} · {count}", on_click=submit, args=(f"Semua destinasi di {region}",))
    st.html(f'<div class="note">{mode} &nbsp;·&nbsp; {len(places)} destinasi</div>')
else:
    if pending:
        with st.spinner("Menyiapkan jawaban…"):
            history.append(reply(pending, history, index, api_key, model))
            trim_history(history)
    active = active_trip(history)
    for i, turn in enumerate(history):
        with st.chat_message("user", avatar=":material/person:"):
            st.text(turn.question)
        with st.chat_message("assistant", avatar=":material/explore:"):
            if turn.failed:
                st.warning("Gemini belum bisa menjawab. Aku pakai data lokal dulu.")
                if i == len(history) - 1:
                    st.button("Coba lagi", on_click=lambda: submit(history.pop().question))
            st.text(turn.answer)
            st.caption(turn.engine)
            if getattr(turn, "trip", None):
                if turn.trip.tool in ("susun_itinerary", "revisi_itinerary") and turn.trip.stops and turn.trip is not active:
                    with st.expander("Lihat jadwal sebelumnya"):
                        render_trip(turn.trip, places)
                else:
                    render_trip(turn.trip, places)
                if turn.trip is active:
                    with st.container(horizontal=True, key="revise"):
                        if st.button("Ubah itinerary", icon=":material/tune:"):
                            revision_form(active, index)
                        if active.completed < len(active.stops) and active.request.tipe != "indoor":
                            st.button("Hujan · pilih indoor", icon=":material/rainy:", on_click=submit,
                                      args=("Hujan, ganti tujuan berikutnya jadi indoor.",))
                    st.caption("Bisa juga lewat chat, misalnya “Tujuan pertama selesai, bujet tinggal Rp50.000”.")
                continue
            if turn.result.filters.budget is not None and turn.result.ids:
                st.caption("Filter memakai harga masuk terendah untuk hari yang dipilih. Biaya tambahan belum dihitung.")
            retrieval_details(turn.result)
            if len(turn.result.ids) > 3:
                st.caption("Ketik nomor pilihan untuk detail, misalnya “Nomor 2”.")
                with st.container(height=330):
                    for number, key in enumerate(turn.result.ids, 1):
                        if key in places:
                            p = places[key]
                            st.markdown(f"**{number}. {p.name}** · {p.area}, {p.region}  \n"
                                        f"{p.category} · {price_label(p, turn.result.filters.day)}")
            else:
                for number, key in enumerate(turn.result.ids, 1):
                    if key in places:
                        show_place(places[key], number, turn.result.filters.day)
            if turn.result.remaining and i == len(history) - 1:
                st.button("Lihat lainnya", on_click=submit, args=("Lihat lainnya",))

    recovery = recover_progress(history, index)
    if recovery:
        last_place = places[recovery.stops[recovery.completed - 1].key].name
        st.info(f"Di pesan sebelumnya, kamu sudah selesai sampai {last_place}. "
                f"Jadwal lama melewatkan progres ini. Batas selesai tetap {recovery.request.selesai} WIB.")
        if st.button("Pulihkan progres", icon=":material/restore:"):
            history.append(trip_turn(f"Pulihkan progres sampai {last_place}", recovery, index=index))
            trim_history(history)
            st.rerun()
    composer()
    with st.bottom:
        st.caption(f"{mode} · {len(places)} destinasi · Harga dan jam buka bisa berubah.")
