import os
import re
import time
import tempfile
import subprocess
from pathlib import Path

import numpy as np
import soundfile as sf
import imageio_ffmpeg
from openai import OpenAI

# =========================================================
# CONFIGURATION
# =========================================================

SAMPLE_RATE = 16000

# =========================================================
# MEDICAL CONTEXT
# =========================================================

CARDIO_PROMPT = (
    "Кардиолошки преглед: ЕКГ, електрокардиограм, ехокардиографија, "
    "ангина пекторис, ретростернална болка, атријална фибрилација, "
    "тахикардија, хипертензија, коронарографија, аспирин, бисопролол, аторвастатин."
)

# Само безбедни фонетски/раздвоени варијанти.
SAFE_CORRECTIONS = {
    "електродкардиограм": "електрокардиограм",
    "електро кардиограм": "електрокардиограм",
    "ехо кардиографија": "ехокардиографија",
    "коронаро графија": "коронарографија",
    "тахи кардија": "тахикардија",
    "бради кардија": "брадикардија",
    "хипер тензија": "хипертензија",
    "нитро глицерин": "нитроглицерин",
    "бета блокатори": "бета-блокатори",
    "аце инхибитори": "АЦЕ-инхибитори",
    "атријална фибрилациja": "атријална фибрилација",
    "престариум": "Престариум",
    "кардиопирин": "Кардиопирин",
    "липримар": "Липримар",
    "клексан": "Клексан",
    "плавикс": "Плавикс",
    "пресолол": "Пресолол",
    "бруфен": "Бруфен",
    "диован": "Диован",
}

# =========================================================
# AUDIO PREPROCESSING
# =========================================================

def preprocess_audio(input_path):
    """
    Converts audio to:
    - WAV
    - mono
    - 16 kHz
    - normalized PCM
    """
    input_path = Path(input_path)

    if not input_path.exists():
        raise FileNotFoundError(input_path)

    with tempfile.NamedTemporaryFile(
        suffix=".wav", delete=False
    ) as temp:
        output_path = temp.name

    try:
        subprocess.run(
            [
                imageio_ffmpeg.get_ffmpeg_exe(),
                "-y",
                "-i", str(input_path),
                "-vn",
                "-ac", "1",
                "-ar", str(SAMPLE_RATE),
                "-c:a", "pcm_s16le",
                output_path
            ],
            check=True,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.PIPE
        )

        audio, sr = sf.read(output_path)

        if audio.ndim == 2:
            audio = np.mean(audio, axis=1)

        audio = audio.astype(np.float32)

        if len(audio) == 0:
            raise ValueError("Empty audio file")

        # Remove DC offset
        audio -= np.mean(audio)

        # Peak normalization with headroom
        peak = np.max(np.abs(audio))

        if peak > 0:
            audio = audio / peak * 0.95

        sf.write(
            output_path,
            audio,
            SAMPLE_RATE,
            subtype="PCM_16"
        )

        return output_path

    except Exception:
        if os.path.exists(output_path):
            os.remove(output_path)
        raise

# =========================================================
# DOSE & MEDICAL TEXT CORRECTION
# =========================================================

def normalize_doses(text):
    """Ги претвора изговорените броеви и мерни единици во стандардни медицински дози."""
    text = re.sub(r"\bнула\s+(?:запирка|точка)\s+пет\b", "0,5", text, flags=re.IGNORECASE)
    text = re.sub(r"\bнула\s+(?:запирка|точка)\s+дваесет\s+и\s+пет\b", "0,25", text, flags=re.IGNORECASE)
    text = re.sub(r"\bнула\s+(?:запирка|точка)\s+сто\s+дваесет\s+и\s+пет\b", "0,125", text, flags=re.IGNORECASE)
    text = re.sub(r"\bеден\s+(?:запирка|точка)\s+пет\b", "1,5", text, flags=re.IGNORECASE)
    text = re.sub(r"\bдва\s+(?:запирка|точка)\s+пет\b", "2,5", text, flags=re.IGNORECASE)
    text = re.sub(r"\bшест\s+(?:запирка|точка)\s+дваесет\s+и\s+пет\b", "6,25", text, flags=re.IGNORECASE)

    zbor_vo_broj = {
        r"\bеден\b|\bедна\b": "1",
        r"\bдва\b|\bдве\b": "2",
        r"\bтри\b": "3",
        r"\bчетири\b": "4",
        r"\bпет\b": "5",
        r"\bшест\b": "6",
        r"\bосум\b": "8",
        r"\bдесет\b": "10",
        r"\bпетнаесет\b": "15",
        r"\bшеснаесет\b": "16",
        r"\bдваесет\b": "20",
        r"\bдваесет\s+и\s+пет\b": "25",
        r"\bчетириесет\b": "40",
        r"\bпедесет\b": "50",
        r"\bшеесет\b": "60",
        r"\bседумдесет\s+и\s+пет\b": "75",
        r"\bосумдесет\b": "80",
        r"\bсто\b": "100",
        r"\bсто\s+и\s+педесет\b": "150",
        r"\bсто\s+и\s+шеесет\b": "160",
        r"\bсто\s+и\s+осумдесет\b": "180",
        r"\bдвесте\b": "200",
        r"\bтриста\b": "300",
        r"\bчетиристотини\b": "400",
        r"\bпетстотини\b": "500",
        r"\bшестотини\b": "600",
    }
    for sablon, broj in zbor_vo_broj.items():
        text = re.sub(sablon + r"(?=\s+(?:милиграм|милилитар|грам|мг|мл|г))", broj, text, flags=re.IGNORECASE)

    text = re.sub(r"\bмилиграми?\b", "мг", text, flags=re.IGNORECASE)
    text = re.sub(r"\bмилилитри?\b", "мл", text, flags=re.IGNORECASE)
    text = re.sub(r"\bграми?\b", "г", text, flags=re.IGNORECASE)
    return text

def normalize_medical_text(text):
    """
    Conservative terminology correction + Cyrillic & dose cleanup.
    """
    result = text

    for wrong, correct in SAFE_CORRECTIONS.items():
        pattern = (
            r"(?<!\w)"
            + re.escape(wrong)
            + r"(?!\w)"
        )
        result = re.sub(
            pattern,
            correct,
            result,
            flags=re.IGNORECASE
        )

    lat_to_cyr = str.maketrans({
        "A": "А", "B": "Б", "C": "Ц", "D": "Д", "E": "Е", "F": "Ф", "G": "Г",
        "H": "Х", "I": "И", "J": "Ј", "K": "К", "L": "Л", "M": "М", "N": "Н",
        "O": "О", "P": "П", "R": "Р", "S": "С", "T": "Т", "U": "У", "V": "В", "Z": "З",
        "a": "а", "b": "б", "c": "ц", "d": "д", "e": "е", "f": "ф", "g": "г",
        "h": "х", "i": "и", "j": "ј", "k": "к", "l": "л", "m": "м", "n": "н",
        "o": "о", "p": "п", "r": "р", "s": "с", "t": "т", "u": "у", "v": "в", "z": "з",
    })

    zborovi = result.split(" ")
    cisti_zborovi = []
    for z in zborovi:
        if any(k in z for k in ("mmHg", "ST", "ICU", "ECG")):
            cisti_zborovi.append(z)
        else:
            cisti_zborovi.append(z.translate(lat_to_cyr))

    result = " ".join(cisti_zborovi)
    result = normalize_doses(result)
    result = re.sub(r"\s+", " ", result).strip()

    return result

# =========================================================
# SPEECH TO TEXT
# =========================================================

def transcribe_cardio(audio_input, model_name=None):
    start = time.perf_counter()

    processed_path = None
    temp_input_path = None

    base_url = os.getenv("LITELLM_BASE_URL") or os.getenv("VEZILKA_BASE_URL") or ("https://" + "litellm.vezilka.ai" + "/v1")
    api_key = os.getenv("LITELLM_API_KEY") or os.getenv("VEZILKA_API_KEY")
    model = model_name or os.getenv("STT_MODEL", "whisper")

    client = OpenAI(
        base_url=base_url,
        api_key=api_key or "dummy",
        timeout=180.0,
        max_retries=2
    )

    try:
        if not isinstance(audio_input, (str, Path)):
            suffix = Path(getattr(audio_input, "name", "audio.wav")).suffix or ".wav"
            with tempfile.NamedTemporaryFile(suffix=suffix, delete=False) as tmp_in:
                tmp_in.write(audio_input.read())
                temp_input_path = tmp_in.name
            input_path = temp_input_path
        else:
            input_path = audio_input

        processed_path = preprocess_audio(input_path)

        with open(processed_path, "rb") as audio_file:
            response = client.audio.transcriptions.create(
                model=model,
                file=audio_file,
                language="mk",
                prompt=CARDIO_PROMPT,
                temperature=0
            )

        raw_text = response.text.strip()

        if not raw_text:
            raise ValueError("STT returned empty transcription")

        corrected_text = normalize_medical_text(raw_text)

        elapsed = time.perf_counter() - start
        audio_info = sf.info(processed_path)
        duration = audio_info.duration

        return {
            "success": True,
            "raw_transcript": raw_text,
            "corrected_transcript": corrected_text,
            "processing_time": round(elapsed, 3),
            "audio_duration": round(duration, 3),
            "real_time_factor": round(
                elapsed / duration, 4
            ) if duration > 0 else None,
            "model": model
        }

    except Exception as error:
        return {
            "success": False,
            "error": str(error)
        }

    finally:
        if processed_path and os.path.exists(processed_path):
            os.remove(processed_path)
        if temp_input_path and os.path.exists(temp_input_path):
            os.remove(temp_input_path)

def transkribiraj(audio_fajl) -> str:
    """Wrapper за поврзување со app.py."""
    if hasattr(audio_fajl, "seek"):
        audio_fajl.seek(0)
    rezultat = transcribe_cardio(audio_fajl)
    if rezultat.get("success"):
        return rezultat["corrected_transcript"]
    raise RuntimeError(rezultat.get("error", "Грешка при транскрипција"))

# =========================================================
# EXAMPLE
# =========================================================

if __name__ == "__main__":
    result = transcribe_cardio("cardio_sample.wav")

    if result["success"]:
        print("\nRAW TRANSCRIPT:")
        print(result["raw_transcript"])

        print("\nCORRECTED TRANSCRIPT:")
        print(result["corrected_transcript"])

        print("\nPROCESSING TIME:")
        print(result["processing_time"], "seconds")

        print("\nREAL TIME FACTOR:")
