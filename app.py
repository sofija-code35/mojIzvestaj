import datetime
import html
import os
import streamlit as st
import streamlit.components.v1 as components

try:
    from ai_doktor import analiziraj_pregled
except ImportError:
    def analiziraj_pregled(tekst: str, tipovi_pregled=None) -> dict:
        return {
            "anamneza": "",
            "naod": "",
            "mkb10": "",
            "terapija": "",
            "terapija_stavki": [],
            "upatstvo": "",
            "tip_pregled": "",
            "alergii": "",
            "upozoruvanja": [],
        }

st.set_page_config(
    page_title="МојИзвештај — ФЗОРСМ Образец СИ (Кардиологија)",
    page_icon="🫀",
    layout="centered",
)

KARDIOLOSKI_PREGLEDI = [
    ("ekg", "Електрокардиографија (ЕКГ)", "Стандардно снимање на електричната активност на срцето."),
    ("eho", "Ехокардиографија (ЕХО на срце)", "Ултразвучен преглед за проценка на градбата и функцијата на срцевите комори и залистоци."),
    ("dopler", "Васкуларен доплер", "Ултразвучно испитување на артерискиот и венскиот крвоток (периферни и каротидни крвни садови)."),
    ("stres", "Коронарен стрес тест (ергометрија)", "Следење на работата на срцето при физичко оптоварување."),
    ("holter", "24-часовен Холтер мониторинг", "Континуирано следење на срцевиот ритам (Холтер ЕКГ) и на крвниот притисок (Холтер тензија)."),
    ("koronaro", "Коронарографија", "Инвазивно снимање на коронарните артерии за откривање на стеснувања или запушувања."),
    ("angio", "Периферна ангиографија", "Контрастно снимање на периферните артериски и венски крвни садови."),
    ("aritmija", "Дијагностика и третман на аритмии", "Специјализирани испитувања на нарушувања на срцевиот ритам и проценка за електростимулација (пејсмејкер)."),
    ("biohemija", "Биохемиска лабораторија", "Комплетни крвни анализи и специфични срцеви маркери."),
    ("icu", "Континуиран мониторинг во интензивна нега (ICU)", "Континуиран кардиолошки и хемодинамски мониторинг во интензивна нега."),
]

PREGLED_MAP = {kod: (naziv, opis) for kod, naziv, opis in KARDIOLOSKI_PREGLEDI}

DEFAULTS = {
    "upat_br": "",
    "ustanova": "",
    "mesto_ustanova": "",
    "oddelenie": "",
    "tip_pregled": "ekg",
    "pacient": "",
    "telefon": "",
    "emb_ezbo": "",
    "email": "",
    "mkb10": "",
    "anamneza": "",
    "status": "",
    "alergii": "",
    "upatstvo": "",
    "terapija": "",
    "terapija_stavki": [],
    "upozoruvanja": [],
    "datum_izvestaj": datetime.date.today().strftime("%d.%m.%Y"),
    "lekar": "",
    "transkript": "",
    "obraboteno": False,
}

for k, v in DEFAULTS.items():
    if k not in st.session_state:
        st.session_state[k] = v

from speech_to_text import transkribiraj


def izvadi_polinja(transkript: str) -> dict:
    """Прима транскрипт и враќа полиња за кардиолошкиот извештај + алергии и предупредувања."""
    tipovi = {kod: naziv for kod, naziv, _ in KARDIOLOSKI_PREGLEDI}
    return analiziraj_pregled(transkript, tipovi_pregled=tipovi)


def sostavi_anamneza_i_naod() -> str:
    delovi = []
    if st.session_state["anamneza"].strip():
        delovi.append(f"Анамнеза: {st.session_state['anamneza'].strip()}")
    if st.session_state["status"].strip():
        delovi.append(f"Наод: {st.session_state['status'].strip()}")
    if st.session_state["alergii"].strip():
        delovi.append(f"Алергии: {st.session_state['alergii'].strip()}")
    return "\n".join(delovi)


def sostavi_terapija_za_pdf() -> str:
    stavki = st.session_state.get("terapija_stavki") or []
    if stavki:
        linii = []
        for s in stavki:
            lek = str(s.get("lek", "")).strip()
            opis = str(s.get("opis", "")).strip()
            doz = str(s.get("doziranje", "")).strip()
            ozn = str(s.get("oznaka", "")).strip().upper()
            delovi = [x for x in (lek, opis, doz) if x]
            red = " — ".join(delovi)
            if ozn:
                red = f"{red} [{ozn}]" if red else f"[{ozn}]"
            if red:
                linii.append(red)
        if linii:
            return "\n".join(linii)
    return st.session_state["terapija"].strip()


def sostavi_upozoruvanja_tekst() -> str:
    upoz = st.session_state.get("upozoruvanja") or []
    if not upoz:
        return ""
    redovi = []
    for u in upoz:
        oznaka = "КРИТИЧНО" if u.get("nivo") == "crveno" else "ВНИМАНИЕ"
        redovi.append(f"[{oznaka}] {u.get('poraka', '')}")
    return "\n".join(redovi)


def najdi_kirilicen_font() -> tuple[str | None, str | None]:
    """Враќа (regular_ttf, bold_ttf) за поддршка на кирилица во PDF."""
    reg_candidates = [
        "DejaVuSans.ttf",
        "NotoSans-Regular.ttf",
        "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
        "/usr/share/fonts/truetype/noto/NotoSans-Regular.ttf",
        "C:\\Windows\\Fonts\\arial.ttf",
        "C:\\Windows\\Fonts\\calibri.ttf",
    ]
    bold_candidates = [
        "DejaVuSans-Bold.ttf",
        "NotoSans-Bold.ttf",
        "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
        "/usr/share/fonts/truetype/noto/NotoSans-Bold.ttf",
        "C:\\Windows\\Fonts\\arialbd.ttf",
        "C:\\Windows\\Fonts\\calibrib.ttf",
    ]
    reg = next((p for p in reg_candidates if os.path.exists(p)), None)
    bold = next((p for p in bold_candidates if os.path.exists(p)), reg)
    return reg, bold


def _redovi_terapija_html() -> str:
    stavki = st.session_state.get("terapija_stavki") or []
    if stavki:
        html_redovi = []
        for idx, s in enumerate(stavki):
            lek = html.escape(str(s.get("lek", "")).strip())
            opis = html.escape(str(s.get("opis", "")).strip())
            doz = html.escape(str(s.get("doziranje", "")).strip())
            ozn = str(s.get("oznaka", "")).strip().upper()
            o_mark = "●" if ozn == "О" else ""
            n_mark = "●" if ozn == "Н" else ""
            leva_kelija = (
                f'<td class="si-left-label" rowspan="{len(stavki) * 2}">Препорачана<br>терапија</td>'
                if idx == 0
                else ""
            )
            html_redovi.append(
                "<tr>"
                f"{leva_kelija}"
                f'<td class="si-med-name">{lek}</td>'
                f'<td class="si-med-desc">{opis}</td>'
                f'<td class="si-flag-cell"><div class="si-flag-sym">{o_mark}</div><div class="si-flag-sub">(Број на листи (Д/Н))</div></td>'
                "</tr>"
                "<tr>"
                f'<td class="si-med-dose">{doz}</td>'
                '<td class="si-med-blank"></td>'
                f'<td class="si-flag-cell"><div class="si-flag-sym">{n_mark}</div><div class="si-flag-sub">(Број на листи (Д/Н))</div></td>'
                "</tr>"
            )
        return "".join(html_redovi)

    ter_txt = html.escape(st.session_state["terapija"].strip())
    return (
        "<tr>"
        '<td class="si-left-label" rowspan="2">Препорачана<br>терапија</td>'
        f'<td class="si-med-desc" colspan="2">{ter_txt}</td>'
        '<td class="si-flag-cell"><div class="si-flag-sym"></div><div class="si-flag-sub">(Број на листи (Д/Н))</div></td>'
        "</tr>"
        "<tr>"
        '<td class="si-med-blank" colspan="2"></td>'
        '<td class="si-flag-cell"><div class="si-flag-sym"></div><div class="si-flag-sub">(Број на листи (Д/Н))</div></td>'
        "</tr>"
    )


def _redovi_tip_pregled_html() -> str:
    """Ги рендерира сите 10 кардиолошки прегледи во 5 реда x 2 колони во делот ИЗВЕШТАЈ."""
    izbran = st.session_state["tip_pregled"]
    leva_kolona = KARDIOLOSKI_PREGLEDI[:5]
    desna_kolona = KARDIOLOSKI_PREGLEDI[5:]
    redovi = []
    for i in range(5):
        k1, n1, _ = leva_kolona[i]
        k2, n2, _ = desna_kolona[i]
        m1 = "●" if izbran == k1 else ""
        m2 = "●" if izbran == k2 else ""
        leva_etiketa = (
            '<td class="si-left-label si-center-text" rowspan="5">'
            "СПЕЦИЈАЛИСТИЧКИ /<br>СУПСПЕЦИЈАЛИСТИЧКИ /<br>КАРДИОЛОШКИ<br><br>ПРЕГЛЕД"
            "</td>"
            if i == 0
            else ""
        )
        redovi.append(
            "<tr>"
            f"{leva_etiketa}"
            f'<td class="si-choice-cell"><span class="si-circle">{m1}</span>{html.escape(n1)}</td>'
            f'<td class="si-choice-cell" colspan="2"><span class="si-circle">{m2}</span>{html.escape(n2)}</td>'
            "</tr>"
        )
    return "".join(redovi)


def napravi_html_izvestaj(for_pdf: bool = False) -> str:
    """Го рендерира ФЗОРСМ - Образец СИ прилагоден за кардиологија."""
    upat_br = html.escape(st.session_state["upat_br"].strip())
    ustanova = html.escape(st.session_state["ustanova"].strip())
    mesto_ust = html.escape(st.session_state["mesto_ustanova"].strip())
    oddelenie = html.escape(st.session_state["oddelenie"].strip())

    pacient = html.escape(st.session_state["pacient"].strip())
    telefon = html.escape(st.session_state["telefon"].strip())
    emb_ezbo = html.escape(st.session_state["emb_ezbo"].strip())
    email = html.escape(st.session_state["email"].strip())

    tip_rows_html = _redovi_tip_pregled_html()

    mkb10 = html.escape(st.session_state["mkb10"].strip())
    izbran_naziv = html.escape(PREGLED_MAP.get(st.session_state["tip_pregled"], ("", ""))[0])
    anam_naod = html.escape(sostavi_anamneza_i_naod())
    upatstvo = html.escape(st.session_state["upatstvo"].strip())
    ter_html = _redovi_terapija_html()

    upoz_txt = sostavi_upozoruvanja_tekst()
    upoz_html = (
        f'<div class="si-warn-box">{html.escape(upoz_txt)}</div>' if upoz_txt else ""
    )

    datum_izv = html.escape(st.session_state["datum_izvestaj"].strip())
    lekar = html.escape(st.session_state["lekar"].strip())
    extra_cls = " pdf-mode" if for_pdf else ""

    return (
        f'<div class="si-doc{extra_cls}">'
        '<div class="si-top-corner">ФЗОРСМ - Образец СИ (Кардиологија)</div>'
        '<table class="si-table">'
        "<tr>"
        '<td class="si-left-label">УПАТ БР.</td>'
        f'<td class="si-val-cell" colspan="2">{upat_br}</td>'
        '<td class="si-empty-right"></td>'
        "</tr>"
        "<tr>"
        '<td class="si-left-label" rowspan="3"></td>'
        f'<td class="si-val-cell" colspan="2">{ustanova}</td>'
        '<td class="si-empty-right" rowspan="3"></td>'
        "</tr>"
        "<tr>"
        f'<td class="si-val-cell" colspan="2">{mesto_ust}</td>'
        "</tr>"
        "<tr>"
        f'<td class="si-val-cell" colspan="2">{oddelenie}</td>'
        "</tr>"
        '<tr class="si-section-bar">'
        '<td colspan="4">ПОДАТОЦИ ЗА ПАЦИЕНТОТ</td>'
        "</tr>"
        "<tr>"
        '<td class="si-left-label">Име и презиме</td>'
        f'<td class="si-val-cell">{pacient}</td>'
        '<td class="si-sub-lbl">ЕЗБО/ЕМБГ</td>'
        f'<td class="si-val-cell">{emb_ezbo}</td>'
        "</tr>"
        "<tr>"
        '<td class="si-left-label">Телефон</td>'
        f'<td class="si-val-cell">{telefon}</td>'
        '<td class="si-sub-lbl">Е-пошта</td>'
        f'<td class="si-val-cell">{email}</td>'
        "</tr>"
        '<tr class="si-section-bar">'
        '<td colspan="4">ИЗВЕШТАЈ</td>'
        "</tr>"
        f"{tip_rows_html}"
        "<tr>"
        '<td class="si-left-label">Дијагноза по МКБ10</td>'
        f'<td class="si-val-cell">{mkb10}</td>'
        f'<td class="si-val-cell" colspan="2">{izbran_naziv}</td>'
        "</tr>"
        "<tr>"
        '<td class="si-left-label">Анамнеза и наод</td>'
        f'<td class="si-val-cell si-multiline" colspan="3">{anam_naod}</td>'
        "</tr>"
        "<tr>"
        '<td class="si-left-label">Упатство за<br>понатамошно<br>лекување</td>'
        f'<td class="si-val-cell si-multiline" colspan="3">{upatstvo}</td>'
        "</tr>"
        f"{ter_html}"
        "</table>"
        f"{upoz_html}"
        '<div class="si-footer">'
        '<div class="si-date-col">'
        '<div class="si-date-cap">Датум на извештај:</div>'
        f'<div class="si-date-val">{datum_izv}</div>'
        "</div>"
        '<div class="si-mp-col"><div class="si-mp-circle">М.П.</div></div>'
        '<div class="si-doc-col">'
        '<div class="si-doc-row">'
        '<span class="si-doc-lbl">Лекар:</span>'
        '<span class="si-doc-sign-area">'
        f'<span class="si-doc-name">{lekar}</span>'
        '<span class="si-doc-line"></span>'
        "</span>"
        "</div>"
        "</div>"
        "</div>"
        '<div class="si-note">'
        '<div class="si-note-title">Напомена:</div>'
        '<div class="si-note-body">Осигуреното лице е должно во рок од 3 дена по извршениот специјалистички-консултативен преглед во здравствена установа да се јави кај избраниот лекар со медицинска документација, со цел остварување на правата од задолжителното здравствено осигурување.</div>'
        "</div>"
        "</div>"
    )


STIL = """
<style>
@import url('https://fonts.googleapis.com/css2?family=Inter:wght@400;500;600;700&display=swap');

html, body, .stApp {
  font-family: 'Inter', 'Segoe UI', Arial, sans-serif !important;
  font-size: 13.5px !important;
  background: #ECEFF1 !important;
  color: #182024 !important;
  color-scheme: light;
}

.block-container {
  max-width: 880px !important;
  padding-top: 1.2rem !important;
  padding-bottom: 3rem !important;
}

[data-testid="stToolbar"], [data-testid="stDecoration"], footer {
  display: none !important;
}
header[data-testid="stHeader"] {
  background: transparent !important;
}

.wav-box {
  background: #FFFFFF;
  border: 1px solid #CFD9DD;
  border-top: 3px solid #14575C;
  border-radius: 6px;
  padding: 14px 18px;
  margin-bottom: 0.8rem;
}
.wav-title {
  font-size: 1.08rem;
  font-weight: 700;
  color: #0E2F33;
  margin: 0 0 3px 0;
}
.wav-sub {
  font-size: 0.82rem;
  color: #5C6F75;
}

.si-doc {
  background: #FFFFFF;
  border: 1px solid #8A9499;
  box-shadow: 0 8px 24px rgba(15, 23, 42, 0.06);
  padding: 20px 26px 24px 26px;
  margin-top: 0.8rem;
  margin-bottom: 1rem;
  color: #1A2024;
}

.si-doc.pdf-mode {
  box-shadow: none;
  border: none;
  padding: 12px 16px;
  margin: 0;
}

.si-top-corner {
  text-align: right;
  font-size: 0.76rem;
  color: #4A555A;
  margin-bottom: 4px;
}

.si-table {
  width: 100%;
  border-collapse: collapse;
  table-layout: fixed;
  font-size: 0.81rem;
}

.si-table td {
  border: 1px solid #4A555A;
  padding: 5px 7px;
  vertical-align: middle;
}

.si-left-label {
  width: 21%;
  color: #2B3438;
  font-weight: 500;
}

.si-center-text {
  text-align: center;
  font-size: 0.75rem;
  line-height: 1.3;
}

.si-val-cell {
  width: 29%;
  min-height: 23px;
  color: #11181C;
  white-space: pre-wrap;
  word-break: break-word;
}

.si-empty-right {
  width: 25%;
}

.si-sub-lbl {
  width: 15%;
  color: #2B3438;
  font-size: 0.78rem;
}

.si-section-bar td {
  text-align: center;
  font-weight: 700;
  font-size: 0.8rem;
  letter-spacing: 0.03em;
  background: #F7F9FA;
  padding: 4px 8px;
}

.si-choice-cell {
  font-size: 0.76rem;
  color: #242C30;
  line-height: 1.25;
}

.si-circle {
  display: inline-block;
  width: 13px;
  height: 13px;
  line-height: 11px;
  text-align: center;
  border: 1px solid #384247;
  border-radius: 50%;
  font-size: 0.62rem;
  margin-right: 5px;
  vertical-align: middle;
}

.si-multiline {
  min-height: 54px;
  line-height: 1.45;
  vertical-align: top !important;
}

.si-med-name {
  font-weight: 500;
  min-height: 22px;
}

.si-med-desc {
  min-height: 22px;
  white-space: pre-wrap;
}

.si-med-dose {
  min-height: 20px;
  font-size: 0.79rem;
}

.si-med-blank {
  min-height: 20px;
}

.si-flag-cell {
  width: 14%;
  text-align: center;
  padding: 4px 6px !important;
}

.si-flag-sym {
  min-height: 15px;
  font-size: 0.84rem;
  font-weight: 700;
}

.si-flag-sub {
  font-size: 0.65rem;
  color: #5A656B;
  margin-top: 2px;
}

.si-warn-box {
  border: 1px solid #E5B567;
  background: #FFF9EC;
  border-radius: 3px;
  padding: 8px 12px;
  font-size: 0.8rem;
  line-height: 1.45;
  white-space: pre-wrap;
  color: #5C3A00;
  margin-top: 10px;
}

.si-footer {
  display: flex;
  justify-content: space-between;
  align-items: flex-end;
  gap: 16px;
  margin-top: 16px;
  font-size: 0.82rem;
}

.si-date-col {
  width: 28%;
}

.si-date-cap {
  color: #2B3438;
  margin-bottom: 3px;
}

.si-date-val {
  min-height: 18px;
  font-weight: 500;
}

.si-mp-col {
  width: 20%;
  display: flex;
  justify-content: center;
}

.si-mp-circle {
  width: 54px;
  height: 54px;
  border: 1px solid #4A555A;
  border-radius: 50%;
  display: flex;
  align-items: center;
  justify-content: center;
  font-weight: 600;
  font-size: 0.82rem;
}

.si-doc-col {
  width: 44%;
}

.si-doc-row {
  display: flex;
  align-items: flex-end;
  gap: 8px;
}

.si-doc-lbl {
  color: #2B3438;
  padding-bottom: 2px;
}

.si-doc-sign-area {
  flex: 1;
  display: flex;
  flex-direction: column;
  align-items: center;
}

.si-doc-name {
  font-size: 0.8rem;
  font-weight: 600;
  min-height: 16px;
  margin-bottom: 2px;
}

.si-doc-line {
  width: 100%;
  border-bottom: 1px solid #4A555A;
  height: 2px;
}

.si-note {
  margin-top: 16px;
  font-size: 0.71rem;
  color: #4A555A;
  line-height: 1.35;
}

.si-note-title {
  font-weight: 600;
  margin-bottom: 2px;
}

.stExpander {
  background: #FFFFFF !important;
  border: 1px solid #CFD9DD !important;
  border-radius: 6px !important;
}

@media (max-width: 720px) {
  .si-doc {
    padding: 14px 12px;
  }
  .si-table {
    font-size: 0.74rem;
  }
  .si-footer {
    flex-direction: column;
    align-items: stretch;
  }
  .si-date-col, .si-mp-col, .si-doc-col {
    width: 100%;
  }
}

@media print {
  html, body, .stApp, [data-testid="stAppViewContainer"], [data-testid="stMain"], .main {
    background: #FFFFFF !important;
    box-shadow: none !important;
  }
  .block-container {
    max-width: 100% !important;
    padding: 0 !important;
    margin: 0 !important;
  }
  .wav-box,
  [data-testid="stAudioInput"],
  [data-testid="stFileUploader"],
  [data-testid="stExpander"],
  [data-testid="stButton"],
  [data-testid="stDownloadButton"],
  [data-testid="stAlert"],
  [data-testid="stElementToolbar"],
  iframe,
  div:has(> iframe) {
    display: none !important;
    visibility: hidden !important;
    height: 0 !important;
    margin: 0 !important;
    padding: 0 !important;
  }
  .si-doc {
    border: none !important;
    box-shadow: none !important;
    padding: 0 !important;
    margin: 0 !important;
    background: #FFFFFF !important;
  }
}
</style>
"""
st.markdown(STIL, unsafe_allow_html=True)


def napravi_pdf_bytes() -> bytes | None:
    """Прво пробува weasyprint за идентичен HTML/CSS PDF, а ако не е инсталиран користи fpdf2 со контролирани координати."""
    full_html = (
        "<!DOCTYPE html><html><head><meta charset='utf-8'>"
        f"<style>{STIL.replace('<style>', '').replace('</style>', '')}</style>"
        f"</head><body>{napravi_html_izvestaj(for_pdf=True)}</body></html>"
    )

    try:
        import weasyprint
        return weasyprint.HTML(string=full_html).write_pdf()
    except Exception:
        pass

    try:
        from fpdf import FPDF
    except ImportError:
        return None

    reg_path, bold_path = najdi_kirilicen_font()

    def prep(txt: str) -> str:
        val = (txt or "").strip()
        if reg_path:
            return val
        mk_map = {
            "А": "A", "Б": "B", "В": "V", "Г": "G", "Д": "D", "Ѓ": "Gj", "Е": "E", "Ж": "Zh",
            "З": "Z", "Ѕ": "Dz", "И": "I", "Ј": "J", "К": "K", "Л": "L", "Љ": "Lj", "М": "M",
            "Н": "N", "Њ": "Nj", "О": "O", "П": "P", "Р": "R", "С": "S", "Т": "T", "Ќ": "Kj",
            "У": "U", "Ф": "F", "Х": "H", "Ц": "C", "Ч": "Ch", "Џ": "Dzh", "Ш": "Sh",
            "а": "a", "б": "b", "в": "v", "г": "g", "д": "d", "ѓ": "gj", "е": "e", "ж": "zh",
            "з": "z", "ѕ": "dz", "и": "i", "ј": "j", "к": "k", "л": "l", "љ": "lj", "м": "m",
            "н": "n", "њ": "nj", "о": "o", "п": "p", "р": "r", "с": "s", "т": "t", "ќ": "kj",
            "у": "u", "ф": "f", "х": "h", "ц": "c", "ч": "ch", "џ": "dzh", "ш": "sh",
            "—": "-", "–": "-", "°": " deg ",
        }
        return "".join(mk_map.get(ch, ch) for ch in val).encode("latin-1", "replace").decode("latin-1")

    def draw_box_text(x: float, y: float, bw: float, bh: float, text: str, font_style: str = "", font_size: float = 7.8, align: str = "L", pad_x: float = 1.8, pad_y: float = 1.3):
        pdf.set_draw_color(74, 85, 90)
        pdf.rect(x, y, bw, bh)
        if text:
            pdf.set_font(ff, font_style, font_size)
            pdf.set_text_color(24, 32, 36)
            lines = []
            for raw_line in text.splitlines() or [""]:
                wrapped = pdf.multi_cell(
                    max(bw - 2 * pad_x, 4),
                    font_size * 0.44,
                    prep(raw_line),
                    dry_run=True,
                    output="LINES",
                )
                lines.extend(wrapped if wrapped else [""])
            line_h = font_size * 0.44
            cur_y = y + pad_y
            for ln in lines:
                if cur_y + line_h > y + bh - 0.4:
                    break
                pdf.set_xy(x + pad_x, cur_y)
                pdf.cell(bw - 2 * pad_x, line_h, ln, align=align)
                cur_y += line_h

    pdf = FPDF(format="A4")
    pdf.set_margins(14, 11, 14)
    pdf.set_auto_page_break(False)
    pdf.add_page()

    if reg_path and bold_path:
        pdf.add_font("SpecFont", "", reg_path)
        pdf.add_font("SpecFont", "B", bold_path)
        ff = "SpecFont"
    else:
        ff = "Helvetica"

    x0 = pdf.l_margin
    w = pdf.w - pdf.l_margin - pdf.r_margin
    y = pdf.get_y()

    pdf.set_font(ff, "", 7.2)
    pdf.set_text_color(74, 85, 90)
    pdf.set_xy(x0, y)
    pdf.cell(w, 4, prep("ФЗОРСМ - Образец СИ (Кардиологија)"), align="R")
    y += 4.2

    c1 = w * 0.21
    c2 = w * 0.36
    c3 = w * 0.14
    c4 = w * 0.29

    draw_box_text(x0, y, c1, 6.0, "УПАТ БР.", "", 7.8)
    draw_box_text(x0 + c1, y, c2 + c3, 6.0, st.session_state["upat_br"], "", 8.0)
    draw_box_text(x0 + c1 + c2 + c3, y, c4, 6.0, "", "", 7.8)
    y += 6.0

    for pole in ("ustanova", "mesto_ustanova", "oddelenie"):
        draw_box_text(x0, y, c1, 5.6, "", "", 7.8)
        draw_box_text(x0 + c1, y, c2 + c3, 5.6, st.session_state[pole], "", 8.0)
        draw_box_text(x0 + c1 + c2 + c3, y, c4, 5.6, "", "", 7.8)
        y += 5.6

    pdf.set_fill_color(247, 249, 250)
    pdf.rect(x0, y, w, 5.2, style="DF")
    pdf.set_xy(x0, y + 0.7)
    pdf.set_font(ff, "B", 7.6)
    pdf.set_text_color(24, 32, 36)
    pdf.cell(w, 3.8, prep("ПОДАТОЦИ ЗА ПАЦИЕНТОТ"), align="C")
    y += 5.2

    draw_box_text(x0, y, c1, 6.0, "Име и презиме", "", 7.8)
    draw_box_text(x0 + c1, y, c2, 6.0, st.session_state["pacient"], "", 8.0)
    draw_box_text(x0 + c1 + c2, y, c3, 6.0, "ЕЗБО/ЕМБГ", "", 7.4)
    draw_box_text(x0 + c1 + c2 + c3, y, c4, 6.0, st.session_state["emb_ezbo"], "", 8.0)
    y += 6.0

    draw_box_text(x0, y, c1, 6.0, "Телефон", "", 7.8)
    draw_box_text(x0 + c1, y, c2, 6.0, st.session_state["telefon"], "", 8.0)
    draw_box_text(x0 + c1 + c2, y, c3, 6.0, "Е-пошта", "", 7.4)
    draw_box_text(x0 + c1 + c2 + c3, y, c4, 6.0, st.session_state["email"], "", 8.0)
    y += 6.0

    pdf.set_fill_color(247, 249, 250)
    pdf.rect(x0, y, w, 5.2, style="DF")
    pdf.set_xy(x0, y + 0.7)
    pdf.set_font(ff, "B", 7.6)
    pdf.cell(w, 3.8, prep("ИЗВЕШТАЈ"), align="C")
    y += 5.2

    izbran = st.session_state["tip_pregled"]
    leva_kolona = KARDIOLOSKI_PREGLEDI[:5]
    desna_kolona = KARDIOLOSKI_PREGLEDI[5:]
    h_opt = 7.2
    draw_box_text(
        x0,
        y,
        c1,
        h_opt * 5,
        "СПЕЦИЈАЛИСТИЧКИ /\nСУПСПЕЦИЈАЛИСТИЧКИ /\nКАРДИОЛОШКИ\n\nПРЕГЛЕД",
        "",
        7.0,
        align="C",
        pad_y=5.0,
    )
    for i in range(5):
        k1, n1, _ = leva_kolona[i]
        k2, n2, _ = desna_kolona[i]
        m1 = "(●)" if izbran == k1 else "( )"
        m2 = "(●)" if izbran == k2 else "( )"
        draw_box_text(x0 + c1, y + i * h_opt, c2, h_opt, f"{m1} {n1}", "", 6.9, pad_y=1.1)
        draw_box_text(x0 + c1 + c2, y + i * h_opt, c3 + c4, h_opt, f"{m2} {n2}", "", 6.9, pad_y=1.1)
    y += h_opt * 5

    izbran_naziv = PREGLED_MAP.get(izbran, ("", ""))[0]
    draw_box_text(x0, y, c1, 6.2, "Дијагноза по МКБ10", "", 7.6)
    draw_box_text(x0 + c1, y, c2, 6.2, st.session_state["mkb10"], "", 8.0)
    draw_box_text(x0 + c1 + c2, y, c3 + c4, 6.2, izbran_naziv, "", 7.4)
    y += 6.2

    h_anam = 22.0
    draw_box_text(x0, y, c1, h_anam, "Анамнеза и наод", "", 7.8)
    draw_box_text(x0 + c1, y, c2 + c3 + c4, h_anam, sostavi_anamneza_i_naod(), "", 7.8)
    y += h_anam

    h_upat = 15.0
    draw_box_text(x0, y, c1, h_upat, "Упатство за\nпонатамошно\nлекување", "", 7.6)
    draw_box_text(x0 + c1, y, c2 + c3 + c4, h_upat, st.session_state["upatstvo"], "", 7.8)
    y += h_upat

    h_ter = 17.0
    draw_box_text(x0, y, c1, h_ter, "Препорачана\nтерапија", "", 7.6)
    draw_box_text(x0 + c1, y, c2 + c3, h_ter, sostavi_terapija_za_pdf(), "", 7.8)
    draw_box_text(x0 + c1 + c2 + c3, y, c4, h_ter, "(Број на листи (Д/Н))", "", 6.8, align="C", pad_y=11.5)
    y += h_ter

    upoz_txt = sostavi_upozoruvanja_tekst()
    if upoz_txt:
        y += 2.5
        draw_box_text(x0, y, w, 11.0, upoz_txt, "B", 7.4)
        y += 12.5
    else:
        y += 5

    pdf.set_font(ff, "", 7.8)
    pdf.set_text_color(43, 52, 56)
    pdf.set_xy(x0, y + 1.5)
    pdf.cell(w * 0.28, 4.2, prep("Датум на извештај:"))
    pdf.set_font(ff, "", 8.0)
    pdf.set_text_color(24, 32, 36)
    pdf.set_xy(x0, y + 6.2)
    pdf.cell(w * 0.28, 4.2, prep(st.session_state["datum_izvestaj"]))

    mp_r = 7.0
    mp_cx = x0 + w * 0.42
    mp_cy = y + 7.0
    pdf.set_draw_color(74, 85, 90)
    pdf.ellipse(mp_cx - mp_r, mp_cy - mp_r, mp_r * 2, mp_r * 2)
    pdf.set_font(ff, "B", 7.8)
    pdf.set_xy(mp_cx - mp_r, mp_cy - 2.1)
    pdf.cell(mp_r * 2, 4.2, prep("М.П."), align="C")

    doc_x = x0 + w * 0.56
    doc_w = w * 0.44
    pdf.set_font(ff, "", 7.8)
    pdf.set_xy(doc_x, y + 7.0)
    pdf.cell(14, 4.2, prep("Лекар:"))
    if st.session_state["lekar"].strip():
        pdf.set_font(ff, "B", 7.8)
        pdf.set_xy(doc_x + 14, y + 2.8)
        pdf.cell(doc_w - 14, 4.2, prep(st.session_state["lekar"].strip()), align="C")
    pdf.line(doc_x + 14, y + 11.0, x0 + w, y + 11.0)

    y += 19
    pdf.set_font(ff, "B", 7.0)
    pdf.set_text_color(74, 85, 90)
    pdf.set_xy(x0, y)
    pdf.cell(w, 3.8, prep("Напомена:"))
    y += 3.8
    pdf.set_font(ff, "", 6.8)
    pdf.set_xy(x0, y)
    pdf.multi_cell(
        w,
        3.6,
        prep(
            "Осигуреното лице е должно во рок од 3 дена по извршениот специјалистички-консултативен преглед во здравствена установа да се јави кај избраниот лекар со медицинска документација, со цел остварување на правата од задолжителното здравствено осигурување."
        ),
    )

    out = pdf.output()
    if isinstance(out, (bytes, bytearray)):
        return bytes(out)
    return out.encode("latin-1")


st.markdown(
    '<div class="wav-box">'
    '<div class="wav-title">МојИзвештај — Аудио влез за кардиолошки извештај (.wav)</div>'
    '<div class="wav-sub">Снимете разговор или прикачете .wav фајл — ФЗОРСМ Образец СИ ќе се пополни откако ќе се обработи снимката.</div>'
    "</div>",
    unsafe_allow_html=True,
)

snimka_wav = st.audio_input("Сними кардиолошки преглед (.wav)")
prikacen_wav = st.file_uploader("Или прикачи снимка во .wav формат", type=["wav"])
aktivno_wav = snimka_wav if snimka_wav is not None else prikacen_wav

if st.button("Обработи .wav снимка и пополни извештај", type="primary"):
    if aktivno_wav is None:
        st.warning("Прво сними преглед или прикачи .wav фајл.")
    else:
        with st.spinner("Се слуша и обработува .wav снимката..."):
            tekst_od_zvuk = transkribiraj(aktivno_wav)
            polinja = izvadi_polinja(tekst_od_zvuk)
            st.session_state["transkript"] = tekst_od_zvuk
            uspeh = any(
                polinja.get(k)
                for k in ("anamneza", "naod", "status", "mkb10", "terapija", "upatstvo")
            )
            if uspeh:
                if polinja.get("tip_pregled") in PREGLED_MAP:
                    st.session_state["tip_pregled"] = polinja["tip_pregled"]
                st.session_state["anamneza"] = polinja.get("anamneza", "")
                st.session_state["status"] = polinja.get("status", polinja.get("naod", ""))
                st.session_state["mkb10"] = polinja.get("mkb10", "")
                st.session_state["upatstvo"] = polinja.get("upatstvo", st.session_state["upatstvo"])
                st.session_state["terapija"] = polinja.get("terapija", "")
                st.session_state["terapija_stavki"] = polinja.get("terapija_stavki") or []
                st.session_state["alergii"] = polinja.get("alergii", "")
                st.session_state["upozoruvanja"] = polinja.get("upozoruvanja") or []
                st.session_state["obraboteno"] = True
        if uspeh:
            st.success("Кардиолошкиот извештај е пополнет според снимката.")
        else:
            st.error(
                "Обработката на транскриптот не успеа. Причината е испечатена во "
                "терминалот (мрежа, клуч или модел)."
            )

if st.session_state["obraboteno"]:
    if st.session_state["upozoruvanja"]:
        for u in st.session_state["upozoruvanja"]:
            poraka = u.get("poraka", "")
            if u.get("nivo") == "crveno":
                st.error(poraka)
            else:
                st.warning(poraka)
    else:
        st.info("Не се пронајдени познати конфликти (автоматска проверка).")

st.markdown(napravi_html_izvestaj(for_pdf=False), unsafe_allow_html=True)

pdf_bytes = napravi_pdf_bytes()
k1, k2 = st.columns(2)
with k1:
    if pdf_bytes is not None:
        st.download_button(
            label="📥 Преземи извештај (.pdf)",
            data=pdf_bytes,
            file_name=f"cardiosi_obrazec_si_{datetime.date.today().isoformat()}.pdf",
            mime="application/pdf",
            use_container_width=True,
        )
    else:
        st.info("За директен .pdf фајл инсталирај: `pip install fpdf2`")

with k2:
    components.html(
        '<button onclick="window.parent.print()" style="'
        "width: 100%; background: #0E2F33; color: #FFFFFF; border: none; "
        "border-radius: 6px; padding: 9px 14px; font-family: 'Inter', 'Segoe UI', Arial, sans-serif; "
        'font-size: 13.5px; font-weight: 600; cursor: pointer;">'
        "🖨️ Печати / Зачувај како PDF</button>",
        height=44,
    )

with st.expander("Преглед на транскрипт и рачна корекција на извештајот"):
    st.text_area("Транскрипт од .wav снимката", key="transkript", height=100)
    c_up, c_tip = st.columns(2)
    with c_up:
        st.text_input("УПАТ БР.", key="upat_br")
    with c_tip:
        st.selectbox(
            "Тип на кардиолошки преглед",
            options=[kod for kod, _, _ in KARDIOLOSKI_PREGLEDI],
            format_func=lambda x: PREGLED_MAP[x][0],
            key="tip_pregled",
        )
    st.caption(PREGLED_MAP[st.session_state["tip_pregled"]][1])

    st.text_input("Здравствена установа", key="ustanova")
    c_mesto, c_odd = st.columns(2)
    with c_mesto:
        st.text_input("Град / Општина", key="mesto_ustanova")
    with c_odd:
        st.text_input("Одделение / Служба", key="oddelenie")

    c_pac, c_emb = st.columns(2)
    with c_pac:
        st.text_input("Име и презиме на пациент", key="pacient")
    with c_emb:
        st.text_input("ЕЗБО/ЕМБГ", key="emb_ezbo")

    c_tel, c_em = st.columns(2)
    with c_tel:
        st.text_input("Телефон", key="telefon")
    with c_em:
        st.text_input("Е-пошта", key="email")

    c_mkb, c_al = st.columns(2)
    with c_mkb:
        st.text_input("Дијагноза по МКБ10", key="mkb10")
    with c_al:
        st.text_input("Алергии", key="alergii")

    st.text_area("Анамнеза", key="anamneza", height=75)
    st.text_area("Наод", key="status", height=75)
    st.text_area("Упатство за понатамошно лекување", key="upatstvo", height=70)
    st.text_area("Препорачана терапија", key="terapija", height=80)

    c_lek, c_dat = st.columns(2)
    with c_lek:
        st.text_input("Лекар (потпис и факсимил)", key="lekar")
    with c_dat:
        st.text_input("Датум на извештај", key="datum_izvestaj")