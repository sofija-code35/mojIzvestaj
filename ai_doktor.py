# -*- coding: utf-8 -*-
"""
ai_doktor.py — AI модул за „CardioSI“ / „Ambient Scribe“ (МојТермин)

Прима транскрипт од разговор доктор–пациент (обичен текст) и со помош на
Везилка LLM (OpenAI-компатибилен API) враќа:
  1) структурирани медицински полиња: anamneza, naod, mkb10, terapija
  2) структурирани ставки за терапија: terapija_stavki (за кутиите во образецот)
  3) безбедносна проверка: alergii (текст) и upozoruvanja (листа)
"""

import json
import os
import re
import sys

from openai import OpenAI, OpenAIError


def _procitaj_kluc() -> str:
    """Клуч од vezilka_key.txt (во истиот фолдер како ai_doktor.py); ако фајлот го нема
    или е празен -> од променливата VEZILKA_API_KEY; инаку "EMPTY"."""
    try:
        putanja = os.path.join(os.path.dirname(os.path.abspath(__file__)), "vezilka_key.txt")
        with open(putanja, encoding="utf-8-sig") as f:
            kluc = f.read().strip()
        if kluc:
            return kluc
    except OSError:
        pass
    return os.getenv("VEZILKA_API_KEY", "").strip() or "EMPTY"


def _base_url() -> str:
    return os.getenv("VEZILKA_BASE_URL", "https://litellm.vezilka.ai/v1").strip()


def _model() -> str:
    return os.getenv("VEZILKA_MODEL", "qwen4-3").strip()


TIMEOUT_SEKUNDI = 60

# Жолто предупредување ако е препишан лек, а за алергии воопшто не се зборувало.
PREDUPREDI_AKO_NEMA_ALERGII = True

POLINJA = ("anamneza", "naod", "mkb10", "terapija")
NEMA_PODATOK = "Не е наведено во разговорот"
NEMA_ALERGII = "Нема познати алергии"
OZNAKI = ("О", "Н")

SISTEM_PROMPT = f"""Ти си асистент за медицинска документација. Добиваш транскрипт од разговор \
меѓу доктор и пациент на македонски јазик и треба да ги пополниш полињата од медицинскиот запис.

Врати САМО еден валиден JSON објект, без објаснување и без markdown, со точно овие клучеви:
- "anamneza": анамнеза - што кажува пациентот: причина за доаѓање, симптоми, траење, \
придружни тегоби, претходни болести, алергии и лекови што ги користи (ако се спомнати).
- "naod": наод - што докторот објективно го утврдува при преглед: мерења (температура, \
притисок, пулс и слично), физикален наод, резултати од иследувања.
- "mkb10": најверојатна дијагноза во формат "ШИФРА - назив", на пример \
"I20.9 - Ангина пекторис, неспецифицирана" или "J06.9 - Акутна инфекција на горните дишни патишта, неспецифицирана". \
Шифрата е само предлог според МКБ-10 и мора да ја потврди докторот.
- "terapija": терапија и препораки од докторот како еден текст: лекови со доза и начин на \
употреба, режим, закажана контрола.
- "terapija_stavki": листа (JSON низа) со една ставка за секој лек што докторот го препишува или \
препорачува. Секоја ставка е објект со клучеви: "lek" (име на лекот), "opis" (кратко: форма или за \
што се користи, САМО ако докторот го кажал; инаку ""; не додавај свои ознаки како \
„антибиотик“ или „аналгетик“ ако не се кажани), "doziranje" (доза, колку често и колку долго, ако е кажано) и \
"oznaka" (оставај празен текст "" освен ако докторот изричито кажал ознака О или Н). Ако нема \
лекови, врати празна листа [].
- "alergii": листа (JSON низа) од кратки текстови: на што пациентот вели дека е алергичен или \
не поднесува (лек или група лекови), на пример ["пеницилин"]. Ако алергии не се спомнати \
или пациентот вели дека нема, врати празна листа [].
- "alergii_nema": true ако пациентот изричито кажал дека нема алергии на лекови, инаку false. \
Вредноста е true или false (без наводници), не текст.
- "lekovi": листа (JSON низа) од лековите што докторот ги препишува или препорачува, само името \
без дозата, на пример ["амоксицилин", "ибупрофен"]. Ако е спомнат трговски назив, напиши го \
називот и во загради генеричкото име ако го знаеш, на пример "Аугментин (амоксицилин)". \
Ако нема лекови, врати празна листа [].

Правила:
1. Користи само информации што навистина се кажани во разговорот. Не измислувај симптоми, \
мерења, дози, лекови ниту алергии.
2. Ако за anamneza, naod, mkb10 или terapija нема податок, врати "{NEMA_PODATOK}" (исто и за \
mkb10, ако дијагнозата не може да се определи). Во terapija_stavki, ако некое под-поле \
(opis, doziranje) не е кажано, остави го како празен текст "" - не пишувај "{NEMA_PODATOK}" таму.
3. Пишувај на македонски јазик (кирилица), кратко и стручно.
4. Вредностите на anamneza, naod, mkb10 и terapija се текст (string), а alergii, lekovi и \
terapija_stavki се листи.
5. Во сите полиња пишувај САМО што е кажано во разговорот. Не додавај свои забелешки, \
предупредувања или оценки (на пример за алергии или лекови), затоа што тоа го проверува \
посебна проверка.
6. За mkb10 избери шифра што одговара на дијагнозата што докторот ја кажал. Не претпоставувај \
причинител или потип што докторот не го споменал; ако не е прецизирано, користи општа шифра.
7. Ако е дадена информација за типот на прегледот, користи ја само како контекст за да ги \
разбереш термините; не додавај дијагнози, лекови или наоди што не се кажани во разговорот.
8. Пишувај целосни и граматички точни реченици или кратки стручни изрази. Мерните единици \
пиши ги на македонски: мг, мл, г, мкг (не mg или ml), а температурата како „38,5 °C“.
9. Во "lekovi" и "terapija_stavki" ставај САМО лекови што докторот СЕГА ги препишува или ги продолжува. НИКОГАШ не ги ставај лековите што докторот вели да се прекинат, да не се пијат или што пациентот ги пиел порано. Во "doziranje" секогаш задолжително впиши ја точната бројка на дозата ако е кажана (на пр. "5 мг", "0,5 мг", "100 мг").

"""

GRUPI = {
    "пеницилини": {
        "grupa_zbori": ["пеницилин", "penicillin"],
        "lekovi": [
            ["амоксицилин", "амоксиклав", "клавулан", "амоксил", "оспамокс", "аугментин",
             "amoxicillin", "augmentin"],
            ["ампицилин", "ampicillin"],
            ["флуклоксацилин", "flucloxacillin"],
            ["пиперацилин", "piperacillin"],
            ["феноксиметилпеницилин", "бензилпеницилин", "пеницилин", "penicillin"],
        ],
        "stroga": True,
    },
    "цефалоспорини": {
        "grupa_zbori": ["цефалоспорин", "cephalosporin"],
        "lekovi": [
            ["цефалексин", "cefalexin", "cephalexin"],
            ["цефазолин"],
            ["цефуроксим", "зиннат", "cefuroxime"],
            ["цефиксим"],
            ["цефтриаксон", "роцефин", "ceftriaxone"],
            ["цефподоксим"],
            ["цефотаксим"],
            ["цефтазидим"],
        ],
        "stroga": False,
    },
    "НСАИЛ": {
        "grupa_zbori": ["нсаил", "нестероид", "антиинфламатор", "nsaid"],
        "lekovi": [
            ["ибупрофен", "бруфен", "нурофен", "ibuprofen"],
            ["диклофенак", "волтарен", "наклофен", "diclofenac"],
            ["напроксен", "naproxen"],
            ["кетопрофен"],
            ["индометацин"],
            ["мелоксикам"],
            ["целекоксиб"],
            ["аспирин", "ацетилсалицил", "aspirin"],
        ],
        "stroga": False,
    },
    "сулфонамиди": {
        "grupa_zbori": ["сулфонамид", "sulfonamide"],
        "lekovi": [
            ["сулфаметоксазол", "котримоксазол", "ко-тримоксазол", "бисептол",
             "sulfamethoxazole", "cotrimoxazole", "co-trimoxazole"],
        ],
        "stroga": True,
    },
    "макролиди": {
        "grupa_zbori": ["макролид", "macrolide"],
        "lekovi": [
            ["еритромицин", "erythromycin"],
            ["азитромицин", "сумамед", "azithromycin"],
            ["кларитромицин", "клацид", "clarithromycin"],
        ],
        "stroga": False,
    },
    "флуорохинолони": {
        "grupa_zbori": ["флуорохинолон", "хинолон", "quinolone"],
        "lekovi": [
            ["ципрофлоксацин", "цифран", "ciprofloxacin"],
            ["левофлоксацин", "levofloxacin"],
            ["моксифлоксацин", "moxifloxacin"],
        ],
        "stroga": False,
    },
    "парацетамол": {
        "grupa_zbori": ["парацетамол", "панадол", "ацетаминофен", "paracetamol"],
        "lekovi": [["парацетамол", "панадол", "ацетаминофен", "paracetamol"]],
        "stroga": True,
    },
    "АКЕ-инхибитори": {
        "grupa_zbori": ["аке-инхибитор", "аке инхибитор", "ace inhibitor", "ace-inhibitor",
                        "ace-инхибитор", "ace инхибитор"],
        "lekovi": [
            ["еналаприл", "enalapril"],
            ["лизиноприл", "диротон", "lisinopril"],
            ["рамиприл", "тритаце", "ramipril"],
            ["периндоприл", "престариум", "perindopril"],
            ["каптоприл", "captopril"],
        ],
        "stroga": True,
    },
    "сартани": {
        "grupa_zbori": ["сартани", "ARB", "блокатор на ангиотензин"],
        "lekovi": [
            ["лосартан", "козаар", "losartan"],
            ["валсартан", "диован", "valsartan"],
            ["телмисартан", "микардис", "telmisartan"],
            ["кандесартан", "candesartan"],
            ["ирбесартан", "irbesartan"],
        ],
        "stroga": False,
    },
    "бета-блокатори": {
        "grupa_zbori": ["бета-блокатор", "бета блокатор", "betablocker", "beta-blocker",
                        "beta blocker"],
        "lekovi": [
            ["бисопролол", "конкор", "bisoprolol"],
            ["метопролол", "betaloc", "metoprolol"],
            ["карведилол", "carvedilol"],
            ["небиволол", "небилет", "nebivolol"],
            ["атенолол", "atenolol"],
            ["пропранолол", "propranolol"],
        ],
        "stroga": False,
    },
    "статини": {
        "grupa_zbori": ["статини", "statins"],
        "lekovi": [
            ["аторвастатин", "липримар", "atorvastatin"],
            ["розувастатин", "крестор", "rosuvastatin"],
            ["симвастатин", "simvastatin"],
        ],
        "stroga": False,
    },
    "хепарини": {
        "grupa_zbori": ["хепарини", "heparins"],
        "lekovi": [
            ["хепарин", "heparin"],
            ["еноксапарин", "клексан", "enoxaparin"],
            ["надропарин", "фраксипарин", "nadroparin"],
        ],
        "stroga": True,
    },
    "клопидогрел": {
        "grupa_zbori": ["клопидогрел", "плавикс", "clopidogrel"],
        "lekovi": [["клопидогрел", "плавикс", "clopidogrel"]],
        "stroga": True,
    },
}

VKRSTENO = {
    "пеницилини": ("цефалоспорини",),
    "цефалоспорини": ("пеницилини",),
    "АКЕ-инхибитори": ("сартани",),
    "сартани": ("АКЕ-инхибитори",),
}


def _prazen_rezultat(greska=None) -> dict:
    if greska:
        try:
            print(f"[Грешка во ai_doktor.py]: {greska}")
        except Exception:
            pass
    rezultat = {polje: "" for polje in POLINJA}
    rezultat["terapija_stavki"] = []
    rezultat["alergii"] = ""
    rezultat["upozoruvanja"] = []
    return rezultat


def _klient() -> OpenAI:
    return OpenAI(
        base_url=_base_url(),
        api_key=_procitaj_kluc(),
        timeout=TIMEOUT_SEKUNDI,
        max_retries=2,
    )


def _izvadi_json(odgovor: str) -> dict:
    odgovor = re.sub(r"<think>.*?</think>", "", odgovor, flags=re.DOTALL)
    pocetok, kraj = odgovor.find("{"), odgovor.rfind("}")
    if pocetok == -1 or kraj <= pocetok:
        raise ValueError("Моделот не врати JSON објект.")
    return json.loads(odgovor[pocetok:kraj + 1])


def _vo_tekst(vrednost) -> str:
    if isinstance(vrednost, (list, tuple)):
        vrednost = "\n".join(_vo_tekst(x) for x in vrednost if x)
    elif isinstance(vrednost, dict):
        vrednost = "\n".join(f"{k}: {_vo_tekst(v)}" for k, v in vrednost.items())
    tekst = "" if vrednost is None else str(vrednost).strip()
    return tekst or NEMA_PODATOK


def _vo_lista(vrednost) -> list[str]:
    if vrednost is None:
        return []
    if isinstance(vrednost, str):
        delovi = re.split(r"[,;\n]+", vrednost)
    elif isinstance(vrednost, (list, tuple)):
        delovi = [str(x) for x in vrednost if x is not None]
    else:
        delovi = [str(vrednost)]

    lista = []
    for del_ in delovi:
        del_ = del_.strip().strip("\"'.").strip()
        mali = del_.lower()
        if not del_ or mali.startswith("нема") or mali.startswith("не е наведено"):
            continue
        if del_ not in lista:
            lista.append(del_)
    return lista


def _vo_pole(vrednost) -> str:
    if vrednost is None:
        return ""
    if isinstance(vrednost, (list, tuple)):
        vrednost = ", ".join(str(x) for x in vrednost if x)
    tekst = str(vrednost).strip()
    if tekst.lower().startswith(("нема", "не е наведено")):
        return ""
    return tekst


def _vo_oznaka(vrednost) -> str:
    tekst = str(vrednost or "").strip().upper().replace("O", "О").replace("H", "Н")
    return tekst if tekst in OZNAKI else ""


def _vo_stavki(vrednost) -> list[dict]:
    if isinstance(vrednost, dict):
        vrednost = [vrednost]
    if not isinstance(vrednost, (list, tuple)):
        return []

    stavki = []
    for x in vrednost:
        if isinstance(x, str):
            x = {"lek": x}
        if not isinstance(x, dict):
            continue
        lek = _vo_pole(x.get("lek"))
        if not lek:
            continue
        stavki.append({
            "lek": lek,
            "opis": _vo_pole(x.get("opis")),
            "doziranje": _vo_pole(x.get("doziranje")),
            "oznaka": _vo_oznaka(x.get("oznaka")),
        })
    return stavki


def _vo_bool(vrednost) -> bool:
    if isinstance(vrednost, bool):
        return vrednost
    return str(vrednost or "").strip().lower() in ("true", "да", "da", "yes", "1")


def _tip_tekst(tipovi) -> str:
    if not tipovi:
        return ""
    if isinstance(tipovi, str):
        tipovi = [tipovi]
    try:
        delovi = [str(t).strip() for t in tipovi if t and str(t).strip()]
    except TypeError:
        delovi = [str(tipovi).strip()]
    return ", ".join(delovi)


def _prepoznaj(ime: str):
    ime = ime.lower()
    celi, lekovi = set(), set()
    for grupa, podatoci in GRUPI.items():
        if any(zbor.lower() in ime for zbor in podatoci["grupa_zbori"]):
            celi.add(grupa)
        for i, imenja in enumerate(podatoci["lekovi"]):
            if any(zbor in ime for zbor in imenja):
                lekovi.add((grupa, i))
    return celi, lekovi


def _spomnati_alergii(tekst: str) -> bool:
    mali = (tekst or "").lower()
    return "алерг" in mali or "alerg" in mali


def proveri_bezbednost(alergii, lekovi, tekst: str = "") -> list[dict]:
    najdeni = {}

    def dodadi(kluc, nivo, poraka):
        rang = 0 if nivo == "crveno" else 1
        if kluc not in najdeni or rang < najdeni[kluc][0]:
            najdeni[kluc] = (rang, nivo, poraka)

    for a in alergii:
        a_celi, a_lekovi = _prepoznaj(a)
        a_grupi = a_celi | {g for g, _ in a_lekovi}
        for l in lekovi:
            l_celi, l_lekovi = _prepoznaj(l)
            l_grupi = l_celi | {g for g, _ in l_lekovi}

            for g in a_grupi & l_grupi:
                ist_lek = bool(a_lekovi & l_lekovi)
                if g in a_celi or GRUPI[g]["stroga"] or ist_lek:
                    dodadi((a, l), "crveno",
                           f"ВНИМАНИЕ: пациентот е алергичен на „{a}“, а терапијата "
                           f"вклучува „{l}“ ({g}). Проверете ја терапијата.")
                else:
                    dodadi((a, l), "zolto",
                           f"Можна вкрстена реакција: пациентот е алергичен на „{a}“, а "
                           f"терапијата вклучува „{l}“ (иста група: {g}). Докторот да процени.")

            for g in a_grupi:
                for g2 in VKRSTENO.get(g, ()):
                    if g2 in l_grupi:
                        dodadi((a, l), "zolto",
                               f"Можна вкрстена реакција: алергија на „{a}“ ({g}), а "
                               f"терапијата вклучува „{l}“ ({g2}). Докторот да процени.")

    if (PREDUPREDI_AKO_NEMA_ALERGII and lekovi and not alergii
            and not _spomnati_alergii(tekst)):
        dodadi(("", ""), "zolto",
               "Алергии не се спомнати во разговорот, а е препишан лек. "
               "Проверете ги пред да ја потврдите терапијата.")

    sortirani = sorted(najdeni.values(), key=lambda x: x[0])
    return [{"nivo": nivo, "poraka": poraka} for _, nivo, poraka in sortirani]


def _bezbedna_proverka(alergii, lekovi, tekst: str) -> list[dict]:
    try:
        return proveri_bezbednost(alergii, lekovi, tekst)
    except Exception as e:
        print(f"[Грешка во проверката на алергии]: {e}")
        return []


def _spoj_lekovi(lekovi, stavki) -> list[str]:
    sprema = list(lekovi)
    viden = {l.lower() for l in sprema}
    for s in stavki:
        if s["lek"].lower() not in viden:
            sprema.append(s["lek"])
            viden.add(s["lek"].lower())
    return sprema


def analiziraj_pregled(tekst, tipovi_pregled=None) -> dict:
    if not isinstance(tekst, str) or not tekst.strip():
        return _prazen_rezultat("Транскриптот е празен.")
    if not _base_url():
        return _prazen_rezultat("Не е поставен VEZILKA_BASE_URL (адресата на Везилка API).")

    try:
        tip = _tip_tekst(tipovi_pregled)
        uvod = f"Тип на преглед (само за контекст): {tip}\n\n" if tip else ""

        odgovor = _klient().chat.completions.create(
            model=_model(),
            messages=[
                {"role": "system", "content": SISTEM_PROMPT},
                {"role": "user", "content": f"{uvod}Транскрипт од прегледот:\n\n{tekst.strip()}"},
            ],
            temperature=0.1,
            max_tokens=2500,
            extra_body={"chat_template_kwargs": {"enable_thinking": False}},
        )
        sodrzina = odgovor.choices[0].message.content or ""
        podatoci = _izvadi_json(sodrzina)
        if not isinstance(podatoci, dict):
            raise ValueError("JSON-от не е објект.")

        alergii = _vo_lista(podatoci.get("alergii"))
        alergii_nema = _vo_bool(podatoci.get("alergii_nema"))
        stavki = _vo_stavki(podatoci.get("terapija_stavki"))
        lekovi = _spoj_lekovi(_vo_lista(podatoci.get("lekovi")), stavki)

        rezultat = {polje: _vo_tekst(podatoci.get(polje)) for polje in POLINJA}
        rezultat["terapija_stavki"] = stavki
        rezultat["alergii"] = (", ".join(alergii)
                               or (NEMA_ALERGII if alergii_nema else NEMA_PODATOK))
        rezultat["upozoruvanja"] = _bezbedna_proverka(alergii, lekovi, tekst)
        return rezultat

    except OpenAIError as e:
        return _prazen_rezultat(f"Грешка при врска со Везилка API: {e}")
    except ValueError as e:
        return _prazen_rezultat(f"Моделот не врати валиден JSON: {e}")
    except Exception as e:
        return _prazen_rezultat(f"Неочекувана грешка: {e}")


PRIMER_1 = """
Доктор: Добар ден, кажете што ве мачи?
Пациент: Добар ден, докторе. Од пред три дена имам температура, кашлам и ме боли грлото кога голтам.
Доктор: Колку ви е температурата?
Пациент: Вечерва ми беше 38,5. Немам отежнато дишење, само сум многу изморена.
Доктор: Дали сте алергични на некој лек?
Пациент: Не, на ништо не сум алергична.
Доктор: Добро, да ве прегледам. Грлото е црвено, крајниците се малку зголемени, без налепи. Белите дробови се чисти, дишењето е нормално. Притисокот е 120 на 80, температурата денес е 38,3.
Доктор: Станува збор за акутна вирусна инфекција на горните дишни патишта. Ќе земате парацетамол од 500 милиграми по потреба, најмногу на шест часа, ќе пиете многу течности и ќе мирувате. Ако температурата не падне за три дена, дојдете на контрола.
"""

PRIMER_2 = """
Доктор: Добар ден, што ве мачи?
Пациент: Од четири дена многу ме боли грлото, тешко голтам и имам температура 38,7.
Доктор: Дали сте алергични на некој лек?
Пациент: Да, алергична сум на пеницилин, пред неколку години ми се појави осип по него.
Доктор: Добро, да ве прегледам. Грлото е јасно црвено, крајниците се зголемени со бели налепи, лимфните жлезди под вилицата се болни на допир. Температурата денес е 38,6.
Доктор: Станува збор за акутен тонзилофарингитис. Ќе ви препишам амоксицилин од 500 милиграми, три пати дневно по седум дена, и ибупрофен по потреба за температура. Контрола за пет дена.
"""

if __name__ == "__main__":
    try:
        sys.stdout.reconfigure(encoding="utf-8")
    except (AttributeError, ValueError):
        pass

    if "--offline" in sys.argv:
        slucai = [
            ("црвено: пеницилин -> амоксицилин", ["пеницилин"], ["амоксицилин"], "алергична сум"),
            ("црвено: ибупрофен -> Нурофен (ист лек)", ["ибупрофен"], ["Нурофен"], "алергија"),
            ("жолто: пеницилин -> цефуроксим", ["пеницилин"], ["цефуроксим"], "алергија"),
            ("жолто: ибупрофен -> диклофенак", ["ибупрофен"], ["диклофенак"], "алергија"),
            ("нема предупредување: пеницилин -> парацетамол", ["пеницилин"], ["парацетамол"], "алергија"),
            ("жолто: лек, а алергии не се спомнати", [], ["парацетамол"], "Доктор: пијте парацетамол."),
            ("нема предупредување: алергии се прашани", [], ["парацетамол"], "Дали сте алергични? Не."),
            ("црвено: еналаприл -> рамиприл (АКЕ, цела група)", ["еналаприл"], ["рамиприл"], "алергија"),
            ("жолто: еналаприл -> лосартан (вкрстено)", ["еналаприл"], ["лосартан"], "алергија"),
            ("жолто: аторвастатин -> розувастатин", ["аторвастатин"], ["розувастатин"], "алергија"),
            ("црвено: аторвастатин -> Липримар (ист лек)", ["аторвастатин"], ["Липримар"], "алергија"),
            ("црвено: статини -> симвастатин (цела група)", ["статини"], ["симвастатин"], "алергија"),
            ("нема предупредување: еналаприл -> бисопролол", ["еналаприл"], ["бисопролол"], "алергија"),
        ]
        for opis, alergii, lekovi, tekst in slucai:
            print(f"\n[{opis}]")
            print(json.dumps(proveri_bezbednost(alergii, lekovi, tekst), ensure_ascii=False, indent=2))

        print("\n[парсирање на terapija_stavki]")
        print(json.dumps(_vo_stavki([
            {"lek": "парацетамол", "opis": "таблети", "doziranje": "500 мг на 6 часа", "oznaka": "o"},
            {"lek": "Не е наведено", "opis": "", "doziranje": ""},
            "ибупрофен",
            {"lek": "амоксицилин", "doziranje": None, "oznaka": "x"},
        ]), ensure_ascii=False, indent=2))
        sys.exit(0)

    for naslov, transkript in (("ПРИМЕР 1 - без конфликт", PRIMER_1),
                               ("ПРИМЕР 2 - алергија на пеницилин", PRIMER_2)):
        print(f"\n===== {naslov} =====")
        print(json.dumps(analiziraj_pregled(transkript), ensure_ascii=False, indent=2))