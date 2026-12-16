"""Turn chat perjalanan menjadi panggilan fungsi dengan argumen tervalidasi."""
import re
from dataclasses import replace
from datetime import datetime, timedelta, timezone

from pydantic import ValidationError

from core.adaptive import (REVISE, Revision, active_trip, local_times, parse_revision,
                           pending_revision, revise, revision_intent, short_time)
from core.planner import DAYS, HUBS, MODES, VISITORS, Request, Trip, run_tool
from core.retrieval import normalize, phrase

PLAN = "susun_itinerary"
COST = "hitung_anggaran"

FIELDS = {
    "hari": "Nama hari Indonesia huruf kecil",
    "mulai": "Jam mulai HH:MM",
    "selesai": "Jam akhir HH:MM",
    "asal": "Nama titik awal, tanpa kata dari",
    "moda": "Pilih " + ", ".join(MODES),
    "orang": "Jumlah orang",
    "budget": "Bujet rupiah dalam bilangan bulat",
    "basis": "total atau per orang",
    "pengunjung": "umum, pelajar, mahasiswa, mahasiswa upi",
    "minat": "Kata kunci minat, contoh sejarah, foto, alam",
    "kawasan": "Kawasan tujuan, kecamatan atau kabupaten jika diminta",
    "tipe": "indoor atau outdoor",
    "kembali": "True bila harus kembali ke titik awal",
    "tujuan": "Nama tempat yang WAJIB dikunjungi sesuai pesan. Jangan usulkan sendiri.",
}


CHANGES = {
    **{k: FIELDS[k] for k in ("budget", "basis", "moda", "tipe", "selesai", "kembali")},
    "selesai_kunjungan": "Jumlah kumulatif tempat yang sudah selesai dikunjungi",
    "sekarang": "Jam lanjut HH:MM sesuai pesan",
    "sisa": "True hanya bila nominal adalah uang yang tersisa",
    "lewati": "Nomor tujuan yang dibatalkan, dihitung dari satu",
    "tambah": "Nama destinasi baru yang diminta pengguna",
}


def schema(name):
    properties = {}
    for field, description in (CHANGES if name == REVISE else FIELDS).items():
        if name == COST and field not in {"hari", "orang", "pengunjung", "tujuan"}:
            continue
        kind = {"budget": "integer", "orang": "integer", "kembali": "boolean", "tujuan": "array",
                "lewati": "integer", "selesai_kunjungan": "integer", "sisa": "boolean"}
        properties[field] = {"type": kind.get(field, "string"), "description": description}
        if field == "tujuan":
            properties[field]["items"] = {"type": "string"}
    if name == REVISE:
        return {"name": name, "description": "Ubah hanya rencana berikutnya. Saat hujan pilih indoor.",
                "parameters": {"type": "object", "properties": properties}}
    return {"name": name, "description": ("Susun jadwal wisata sehari dan rincian tiket serta transportasi."
            if name == PLAN else "Jumlahkan harga tiket destinasi untuk seluruh peserta tanpa perjalanan."),
            "parameters": {"type": "object", "properties": properties}}


def identify(question, previous):
    q = normalize(question)
    if previous and previous.tool != REVISE and previous.issue and not re.search(r"\b(batal|reset|lupakan|laptop|antrean|itinerary|hitung)\b", q):
        return previous.tool
    if re.search(r"\b(itinerary|itinerari|jadwal perjalanan|rencana perjalanan|susun jadwal|day trip|trip sehari|rute wisata|jalan jalan|jalan seharian|jadwal wisata|rencana wisata|rencanakan|buatkan trip|buat trip)\b", q):
        return PLAN
    if re.search(r"\b(hitung\w*|total|biaya)\b", q) and re.search(r"\b(tiket|htm|masuk|anggaran)\b", q):
        return COST
    if re.search(r"\b(dari|berangkat|mulai)\b", q) and re.search(r"\b(budget|bujet|anggaran|jam|pukul)\b", q):
        return PLAN
    return ""


def extract(question, index):
    q = normalize(question).replace("jum at", "jumat")
    fields = {}
    for key, choices in (("hari", DAYS), ("moda", MODES), ("tipe", ("indoor", "outdoor")),
                         ("pengunjung", reversed(VISITORS[1:]))):
        for item in choices:
            if phrase(q, item):
                fields[key] = item
                break
    if "besok" in q or "hari ini" in q:
        local = datetime.now(timezone(timedelta(hours=7)))
        fields["hari"] = DAYS[(local.weekday() + int("besok" in q)) % 7]
    if re.search(r"\b(sendiri|sendirian|solo)\b", q):
        fields["orang"] = 1
    if re.search(r"\b(berdua|dua orang)\b", q):
        fields["orang"] = 2
    count = re.search(r"\b(\d+)\s*(orang|org|pax|mahasiswa|pelajar)\b", q)
    if count:
        fields["orang"] = int(count[1])
    if re.search(r"\b(per orang|per peserta|masing masing|per pax)\b", q):
        fields["basis"] = "per orang"
    elif phrase(q, "total") or phrase(q, "rombongan"):
        fields["basis"] = "total"
    cash = re.search(r"(?:\brp\.?\s*|\b(?:budget|bujet|anggaran|maksimal|maks)\s+)(\d+(?:\.\d{3})*)\s*(rb|ribu|k|juta|jt)?\b|\b(\d+)\s*(rb|ribu|k|juta|jt)\b", q)
    if cash:
        unit = cash[2] or cash[4]
        fields["budget"] = int((cash[1] or cash[3]).replace(".", "")) * (
            1_000_000 if unit in {"juta", "jt"} else 1000 if unit else 1)
    times = re.search(r"\b(\d{1,2})(?:[:.](\d\d))?\s*(?:[-–—]|sampai|s/d|hingga|sd)\s*(\d{1,2})(?:[:.](\d\d))?\b", local_times(question))
    if times:
        fields.update(mulai=f"{times[1]}:{times[2] or '00'}", selesai=f"{times[3]}:{times[4] or '00'}")
    if re.search(r"\b(pulang|kembali|pp|bolak balik)\b", q):
        fields["kembali"] = not bool(re.search(r"(tanpa|tidak|nggak|gak|ga|tak)( perlu| usah)? (pulang|kembali|pp)", q))
    options = set(HUBS) | {p.name for p in index.places.values()} | {p.area for p in index.places.values()}
    options.update(index.names)
    for name in sorted(options, key=lambda s: (-len(s), s)):
        if re.search(r"\b(?:dari|mulai|start|asal|berangkat|awal)(?: di)? " + re.escape(normalize(name)) + r"\b", q):
            fields["asal"] = (index.places[index.names[name]].name if name in index.names else name)
            q = q.replace(normalize(name), " ", 1)
            break
    for name in HUBS:
        if phrase(q, normalize(name)) and "asal" not in fields:
            fields["asal"] = name
    targets = []
    for name in sorted(index.names, key=len, reverse=True):
        if phrase(q, name):
            key = index.names[name]
            targets.append(index.places[key].name)
            q = q.replace(name, " ")
    if targets:
        fields["tujuan"] = list(dict.fromkeys(targets))
    areas = {p.area for p in index.places.values()} | index.zones | {p.region for p in index.places.values()}
    for area in sorted(areas | {"KBB", "Bandung Barat", "Cimahi"}, key=len, reverse=True):
        if phrase(q, normalize(area)):
            fields["kawasan"] = area
            break
    interests = ("alam", "museum", "sejarah", "edukasi", "foto", "seni", "kuliner", "keluarga",
                 "taman", "arsitektur", "sains", "budaya", "danau", "hutan", "kebun teh", "air terjun")
    keywords = [word for word in interests if phrase(q, word)]
    if keywords:
        fields["minat"] = " ".join(keywords)
    return fields


def model_call(client, tool, question, current):
    from langchain_core.messages import HumanMessage, SystemMessage
    import json

    system = """Panggil fungsi yang tersedia untuk mengekstrak parameter wisata Bandung.
Isi hanya data yang eksplisit di PESAN BARU. Abaikan kolom yang tidak disebut.
Dilarang menebak jumlah orang, tujuan, waktu, bujet, moda atau titik awal.
Jangan isi tujuan dengan nama wilayah atau minat. Jangan buat jawaban teks."""
    user = "DATA SEBELUMNYA\n" + json.dumps(current, ensure_ascii=False) + "\nPESAN BARU\n" + question
    response = client.bind_tools([schema(tool)], tool_choice=tool).invoke(
        [SystemMessage(content=system), HumanMessage(content=user)])
    if len(response.tool_calls) != 1 or response.tool_calls[0]["name"] != tool:
        raise ValueError("Panggilan tidak valid")
    return response.tool_calls[0]


def execute_revision(question, active, index, client_factory, pending=None):
    engine, failed = "Fungsi lokal", False
    if not active:
        return Trip(REVISE, Request(), issue="Buat itinerary dulu agar ada jadwal yang bisa diubah."), engine, failed
    fields = extract(question, index)
    changes = parse_revision(question, active, index, fields)
    draft = dict(getattr(pending, "pending_changes", ()))
    time = short_time(question)
    if time:
        target = "sekarang" if "sekarang" in draft and "selesai" not in draft else "selesai"
        changes[target] = time.replace(".", ":") if ":" in time or "." in time else f"{int(time):02d}:00"
    # A correction carries the rest of the pending request, never an unrelated edit.
    if draft.keys() & changes.keys() & {"selesai", "sekarang", "budget", "lewati", "selesai_kunjungan", "tipe"}:
        changes = {**draft, **changes}
    if client_factory:
        try:
            context = {"urutan": [index.places[s.key].name for s in active.stops],
                       "selesai_kunjungan": active.completed}
            call = model_call(client_factory(), REVISE, question, context)
            args = Revision.model_validate(call["args"]).model_dump(exclude_unset=True, exclude_none=True)
            # Allow model interpretation of an explicit time or place, never invented values.
            for field in ("selesai", "sekarang"):
                if field in args and not ({"selesai", "sekarang"} & changes.keys()):
                    stamp = args[field].replace(":", ".")
                    if re.fullmatch(r"\d{1,2}\.\d\d", stamp) and stamp in question.replace(":", "."):
                        changes[field] = args[field]
            if args.get("tambah") in fields.get("tujuan", []) and "tambah" not in changes:
                if args["tambah"] not in context["urutan"]:
                    changes["tambah"] = args["tambah"]
            engine = "Gemini · Function calling"
        except Exception:
            failed = True
    try:
        if not changes:
            issue = "Bagian mana yang ingin diubah? Misalnya “lewati tujuan kedua” atau “bujet jadi Rp75.000”."
            return Trip(REVISE, active.request, issue=issue), engine, failed
        trip = revise(active, Revision.model_validate(changes), index)
        if trip.issue:
            trip = replace(trip, pending_changes=tuple(changes.items()))
        return trip, engine, failed
    except ValidationError:
        issue = "Periksa nominal bujet dan nomor tujuan. Jadwal sebelumnya tetap tersimpan."
        return Trip(REVISE, active.request, issue=issue), engine, failed


def execute(question, history, index, client_factory=None):
    previous = getattr(history[-1], "trip", None) if history else None
    active = active_trip(history)
    pending = previous and previous.tool in (PLAN, COST) and previous.issue
    if not pending and revision_intent(question, active):
        return execute_revision(question, active, index, client_factory, pending_revision(history))
    tool = identify(question, previous)
    if not tool:
        return None
    base = previous.request.model_dump(exclude_defaults=True) if (
        previous and previous.issue and previous.tool == tool) else {}
    parsed = extract(question, index)
    engine = "Fungsi lokal"
    failed = False
    if tool == COST and not parsed.get("tujuan") and history:
        q = normalize(question)
        if phrase(q, "tadi") or phrase(q, "tersebut"):
            parsed["tujuan"] = [index.places[k].name for k in history[-1].result.ids if k in index.places]
    if client_factory:
        try:
            call = model_call(client_factory(), tool, question, base)
            # Dispatch only the declared tool. User-specified deterministic fields win.
            tool = call["name"]
            args = {k: v for k, v in call["args"].items() if v not in (None, "", [])}
            for name in ("hari", "basis", "moda", "pengunjung", "tipe"):
                if name in args:
                    args[name] = args[name].lower()
            Request.model_validate(args)
            for name in ("budget", "orang", "tujuan", "asal", "mulai", "selesai", "basis",
                         "kawasan", "pengunjung", "hari", "moda", "kembali", "tipe"):
                if name in args and name not in parsed:
                    value = args[name]
                    if name == "tujuan":
                        if not all(phrase(normalize(question), normalize(n)) for n in value):
                            args.pop(name)
                    elif not phrase(normalize(question), normalize(str(value))):
                        args.pop(name)
            # A general city mention must not narrow Bandung Raya to Kota Bandung.
            if "kawasan" in args and normalize(args["kawasan"]) in ("bandung", "bandung raya"):
                args.pop("kawasan")
            parsed = {**args, **parsed}
            engine = "Gemini · Function calling"
        except Exception:
            failed = True
    try:
        req = Request.model_validate({**base, **parsed})
    except ValidationError:
        return Trip(tool, Request(), issue="Periksa jumlah orang (1–100), bujet dan maksimal 5 tujuan."), engine, failed
    return run_tool(tool, req, index), engine, failed
