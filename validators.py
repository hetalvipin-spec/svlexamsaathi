"""Validation and normalization for multilingual svlexamsaathi questions, mock tests, and users."""

import re
from typing import Any

from auth import normalize_mobile

ALLOWED_QTYPES = {"objective", "true_false", "one_word", "matching", "fill_blank"}
ALLOWED_EXAM_CATEGORIES = {"competitive", "school_exam"}
ALLOWED_DIFFICULTIES = {"easy", "medium", "hard"}
ALLOWED_ROLES = {"student", "admin"}
ALLOWED_MEDIUMS = {"en", "hi", "gu"}
ALLOWED_SUBJECTS = {
    "gk",
    "state_gk",
    "polity",
    "science",
    "math",
    "reasoning",
    "hindi",
    "english",
    "gujarati",
    "computer",
    "it_402",
    "ip",
    "libreoffice_impress_6_3",
    "rural_economy",
    "social_science",
    "history",
    "geography",
    "economics",
    "physics",
    "chemistry",
    "biology",
    "accountancy",
    "business_studies",
    "political_science",
    "sociology",
    "pedagogy",
    "banking_awareness",
    "current_affairs",
}
ALLOWED_STATUSES = {"pending", "verified", "rejected"}
MAX_IMAGE_DATA_LEN = 500_000


class ValidationError(ValueError):
    """Raised when a payload or field fails validation."""


def normalize_exam_category(val: str, allow_all: bool = False) -> str:
    cleaned = (val or "").strip().lower()
    if allow_all and cleaned in {"", "all"}:
        return "all"
    if cleaned in {"school_board", "school", "school exam", "school_exam"}:
        return "school_exam"
    if cleaned in {"competitive", "competitive exam", "competitive_exam"}:
        return "competitive"
    raise ValidationError("exam_category must be 'competitive' or 'school_exam'.")


def normalize_medium(val: str, default: str = "en", allow_all: bool = False) -> str:
    cleaned = (val or default).strip().lower()
    if allow_all and cleaned in {"", "all"}:
        return "all"
    if cleaned in {"english", "en"}:
        return "en"
    if cleaned in {"hindi", "hi"}:
        return "hi"
    if cleaned in {"gujarati", "gu"}:
        return "gu"
    raise ValidationError("medium must be 'en', 'hi', 'gu', or 'all'." if allow_all else "medium must be 'en', 'hi', or 'gu'.")


def normalize_difficulty(val: str, default: str = "all", allow_all: bool = True) -> str:
    cleaned = (val or default).strip().lower()
    if allow_all and cleaned in {"", "all"}:
        return "all"
    if cleaned in ALLOWED_DIFFICULTIES:
        return cleaned
    allowed_msg = "'easy', 'medium', 'hard', or 'all'" if allow_all else "'easy', 'medium', or 'hard'"
    raise ValidationError(f"difficulty must be {allowed_msg}.")


def validate_mobile_number(raw: str, required: bool = True) -> str | None:
    text = str(raw or "").strip()
    if not text:
        if required:
            raise ValidationError("Mobile number is required.")
        return None
    norm = normalize_mobile(text)
    if not re.fullmatch(r"\d{10,15}", norm):
        raise ValidationError("Enter a valid 10-digit mobile number.")
    return norm


def validate_email(raw: str, required: bool = True) -> str | None:
    text = str(raw or "").strip().lower()
    if not text:
        if required:
            raise ValidationError("Email address is required.")
        return None
    if len(text) > 160 or not re.fullmatch(r"[^@\s]+@[^@\s]+\.[^@\s]+", text):
        raise ValidationError("Enter a valid email address.")
    return text


def _clean_str(value, field_name: str, required: bool = True, max_len: int = 1000) -> str:
    if value is None:
        text = ""
    elif isinstance(value, str):
        text = value.strip()
    else:
        raise ValidationError(f"{field_name} must be a string.")
    if required and not text:
        raise ValidationError(f"{field_name} is required.")
    if len(text) > max_len:
        raise ValidationError(f"{field_name} exceeds maximum length ({max_len}).")
    return text


def validate_image_data(raw) -> str | None:
    """Validate optional question image URL or base64/SVG data URI for photo recognition."""
    if raw is None:
        return None
    if not isinstance(raw, str):
        raise ValidationError("image_data must be a string.")
    text = raw.strip()
    if not text:
        return None
    if len(text) > MAX_IMAGE_DATA_LEN:
        raise ValidationError("Image size is too large (max ~350 KB). Please compress or choose a smaller photo.")
    lower = text.lower()
    if lower.startswith(("https://", "http://")):
        return text
    if re.match(r"^data:image/(png|jpeg|jpg|webp|gif|svg\+xml);(base64|utf8|charset=utf-8),", lower):
        return text
    raise ValidationError("image_data must be an http(s) URL or valid image data URI (PNG/JPEG/WebP/GIF/SVG).")


def _validate_medium_content(qtype: str, raw: dict, medium_label: str) -> dict:
    if not isinstance(raw, dict):
        raise ValidationError(f"{medium_label} content must be an object.")

    prompt = _clean_str(raw.get("prompt"), f"{medium_label}.prompt", required=True, max_len=1200)
    explanation = _clean_str(raw.get("explanation"), f"{medium_label}.explanation", required=False, max_len=1500)

    if qtype == "objective":
        options = raw.get("options")
        if not isinstance(options, list) or len(options) != 4:
            raise ValidationError(f"{medium_label}.options must contain exactly 4 options.")
        cleaned_options = [
            _clean_str(opt, f"{medium_label}.options[{idx}]", required=True, max_len=400)
            for idx, opt in enumerate(options)
        ]
        correct_index = raw.get("correctIndex")
        if not isinstance(correct_index, int) or isinstance(correct_index, bool) or not (0 <= correct_index <= 3):
            raise ValidationError(f"{medium_label}.correctIndex must be an integer between 0 and 3.")
        return {
            "prompt": prompt,
            "options": cleaned_options,
            "correctIndex": correct_index,
            "explanation": explanation,
        }

    if qtype == "true_false":
        correct_bool = raw.get("correctBool")
        if not isinstance(correct_bool, bool):
            raise ValidationError(f"{medium_label}.correctBool must be a boolean.")
        return {
            "prompt": prompt,
            "correctBool": correct_bool,
            "explanation": explanation,
        }

    if qtype in {"one_word", "fill_blank"}:
        answer = _clean_str(raw.get("answer"), f"{medium_label}.answer", required=True, max_len=200)
        raw_alts = raw.get("acceptableAnswers") or []
        if isinstance(raw_alts, str):
            raw_alts = [item.strip() for item in raw_alts.split(",") if item.strip()]
        elif isinstance(raw_alts, list):
            raw_alts = [_clean_str(item, f"{medium_label}.acceptableAnswers", required=True, max_len=200) for item in raw_alts]
        else:
            raise ValidationError(f"{medium_label}.acceptableAnswers must be a list or comma-separated string.")
        seen = set()
        alts = []
        for item in [answer, *raw_alts]:
            norm = item.casefold()
            if norm not in seen:
                seen.add(norm)
                alts.append(item)
        hint = _clean_str(raw.get("hint"), f"{medium_label}.hint", required=False, max_len=200)
        return {
            "prompt": prompt,
            "answer": answer,
            "acceptableAnswers": alts,
            "hint": hint,
            "explanation": explanation,
        }

    if qtype == "matching":
        pairs = raw.get("pairs")
        if not isinstance(pairs, list) or not (2 <= len(pairs) <= 6):
            raise ValidationError(f"{medium_label}.pairs must contain between 2 and 6 pairs.")
        cleaned_pairs = []
        for idx, pair in enumerate(pairs):
            if not isinstance(pair, dict):
                raise ValidationError(f"{medium_label}.pairs[{idx}] must be an object.")
            left = _clean_str(pair.get("left"), f"{medium_label}.pairs[{idx}].left", required=True, max_len=300)
            right = _clean_str(pair.get("right"), f"{medium_label}.pairs[{idx}].right", required=True, max_len=300)
            cleaned_pairs.append({"left": left, "right": right})
        return {
            "prompt": prompt,
            "pairs": cleaned_pairs,
            "explanation": explanation,
        }

    raise ValidationError(f"Unsupported question type: {qtype}")


MAX_CLASSES_PER_QUESTION = 10
MAX_GRADE_LEN = 255


def parse_grades(raw: Any, *, max_classes: int = MAX_CLASSES_PER_QUESTION) -> list[str]:
    """Parse a single class string, comma/semicolon-separated string, or list into deduplicated class labels."""
    if raw is None:
        return []
    parts: list[str] = []
    if isinstance(raw, (list, tuple, set)):
        for item in raw:
            if item is None:
                continue
            s = str(item).strip()
            if s:
                parts.extend(p.strip() for p in re.split(r"[,;]+", s) if p.strip())
    elif isinstance(raw, str):
        parts = [p.strip() for p in re.split(r"[,;]+", raw.strip()) if p.strip()]
    else:
        raise ValidationError("grade must be a string or list of class names.")

    cleaned: list[str] = []
    seen: set[str] = set()
    for p in parts:
        p = re.sub(r"\s+", " ", p).strip()
        if not p:
            continue
        if len(p) > 40:
            raise ValidationError(f"Class name '{p[:25]}...' cannot exceed 40 characters.")
        low = p.lower()
        if low == "all":
            if "all" not in seen:
                seen.add("all")
                cleaned.append("All")
            continue
        if low not in seen:
            seen.add(low)
            cleaned.append(p)

    # If specific classes are provided alongside 'All', keep only the specific classes.
    specific = [g for g in cleaned if g.lower() != "all"]
    result = specific if specific else (["All"] if cleaned else [])

    if len(result) > max_classes:
        raise ValidationError(f"A question can belong to at most {max_classes} classes.")

    joined = ", ".join(result)
    if len(joined) > MAX_GRADE_LEN:
        raise ValidationError(f"Combined class names cannot exceed {MAX_GRADE_LEN} characters.")
    return result


def normalize_grade_value(raw: Any, *, default: str = "All", max_classes: int = MAX_CLASSES_PER_QUESTION) -> str:
    """Normalize a single or multi-class grade value into canonical comma-separated text."""
    grades = parse_grades(raw, max_classes=max_classes)
    if not grades:
        return default
    return ", ".join(grades)


def grade_matches(raw_grade: str | None, target_grade: str | None) -> bool:
    """Return True if target_grade exactly matches one of the classes assigned to raw_grade."""
    target = re.sub(r"\s+", " ", str(target_grade or "")).strip().lower()
    if not target or target == "all":
        return True
    try:
        assigned = parse_grades(raw_grade or "All", max_classes=100)
    except ValidationError:
        assigned = [p.strip() for p in re.split(r"[,;]+", str(raw_grade or "")) if p.strip()]
    return any(g.lower() == target for g in assigned)


def merge_grades(
    existing_grade: str | None,
    incoming_grade: str | None,
    *,
    max_classes: int = MAX_CLASSES_PER_QUESTION,
) -> tuple[str, list[str], bool]:
    """Merge incoming class(es) into existing_grade. Returns (merged_str, added_list, changed)."""
    existing = parse_grades(existing_grade or "All", max_classes=max_classes) or ["All"]
    incoming = parse_grades(incoming_grade or "All", max_classes=max_classes) or ["All"]

    existing_low = {g.lower() for g in existing}
    if "all" in existing_low:
        return "All", [], False
    if len(incoming) == 1 and incoming[0].lower() == "all":
        return "All", ["All"], True

    added = [g for g in incoming if g.lower() not in existing_low]
    if not added:
        return ", ".join(existing), [], False

    merged = existing + added
    if len(merged) > max_classes:
        raise ValidationError(
            f"Cannot merge classes: a question can belong to at most {max_classes} classes "
            f"(existing: {len(existing)}, trying to add: {len(added)})."
        )
    joined = ", ".join(merged)
    if len(joined) > MAX_GRADE_LEN:
        raise ValidationError(f"Combined class names cannot exceed {MAX_GRADE_LEN} characters.")
    return joined, added, True


def validate_question_payload(payload: dict) -> dict:
    """Validate and normalize a submitted or edited question payload (1 mark per question)."""
    if not isinstance(payload, dict):
        raise ValidationError("Request body must be a JSON object.")

    qtype = _clean_str(payload.get("qtype"), "qtype", required=True, max_len=32).lower()
    if qtype not in ALLOWED_QTYPES:
        raise ValidationError(f"qtype must be one of: {', '.join(sorted(ALLOWED_QTYPES))}.")

    exam_category = normalize_exam_category(payload.get("exam_category", "competitive"), allow_all=False)
    exam_name = _clean_str(payload.get("exam_name", "General GK"), "exam_name", required=True, max_len=80)
    state_name = _clean_str(payload.get("state_name", "All"), "state_name", required=False, max_len=64) or "All"
    raw_grade = payload.get("grades") if "grades" in payload and payload.get("grades") is not None else payload.get("grade", "All")
    grade = normalize_grade_value(raw_grade, default="All")
    stream = _clean_str(payload.get("stream", "All"), "stream", required=False, max_len=32) or "All"

    raw_subject = _clean_str(payload.get("subject", "gk"), "subject", required=True, max_len=64)
    if "-" in raw_subject:
        subject = re.sub(r"\s*-\s*", "-", re.sub(r"\s+", " ", raw_subject)).replace(" ", "_").strip("_-")
    else:
        subject = re.sub(r"[\s.]+", "_", raw_subject.lower()).strip("_")
    if not re.fullmatch(r"[A-Za-z0-9_-]{2,64}", subject):
        raise ValidationError("subject must be 2-64 characters using letters, numbers, spaces, hyphens, or underscores.")

    topic = _clean_str(payload.get("topic", "General"), "topic", required=True, max_len=120)

    difficulty = _clean_str(payload.get("difficulty", "medium"), "difficulty", required=True, max_len=16).lower()
    if difficulty not in ALLOWED_DIFFICULTIES:
        raise ValidationError(f"difficulty must be one of: {', '.join(sorted(ALLOWED_DIFFICULTIES))}.")

    image_data = validate_image_data(payload.get("image_data"))

    raw_en = payload.get("content_en")
    raw_hi = payload.get("content_hi")
    raw_gu = payload.get("content_gu")

    content_en = _validate_medium_content(qtype, raw_en, "content_en") if raw_en is not None else None
    content_hi = _validate_medium_content(qtype, raw_hi, "content_hi") if raw_hi is not None else None
    content_gu = _validate_medium_content(qtype, raw_gu, "content_gu") if raw_gu is not None else None

    present = [(code, obj) for code, obj in [("en", content_en), ("hi", content_hi), ("gu", content_gu)] if obj is not None]
    if not present:
        raise ValidationError("Provide question content in at least one medium (English, Hindi, or Gujarati).")

    if len(present) > 1:
        if qtype == "objective":
            indices = {obj["correctIndex"] for _, obj in present}
            if len(indices) > 1:
                raise ValidationError("All language versions must share the same correct option index.")
        elif qtype == "true_false":
            bools = {obj["correctBool"] for _, obj in present}
            if len(bools) > 1:
                raise ValidationError("All language versions must share the same True/False answer.")
        elif qtype == "matching":
            lengths = {len(obj["pairs"]) for _, obj in present}
            if len(lengths) > 1:
                raise ValidationError("All language versions must have the same number of matching pairs.")

    available_mediums = ",".join(code for code, _ in present)

    return {
        "qtype": qtype,
        "exam_category": exam_category,
        "exam_name": exam_name,
        "state_name": state_name,
        "grade": grade,
        "stream": stream,
        "subject": subject,
        "topic": topic,
        "difficulty": difficulty,
        "marks": 1,
        "available_mediums": available_mediums,
        "image_data": image_data,
        "content_en": content_en,
        "content_hi": content_hi,
        "content_gu": content_gu,
    }


def validate_mock_start_payload(payload: dict) -> dict:
    """Validate parameters for starting a new mock test (max 1 min per question)."""
    if not isinstance(payload, dict):
        raise ValidationError("Request body must be a JSON object.")

    exam_category = normalize_exam_category(payload.get("exam_category", "all"), allow_all=True)
    exam_name = _clean_str(payload.get("exam_name", "all"), "exam_name", required=False, max_len=80) or "all"
    state_name = _clean_str(payload.get("state_name", "all"), "state_name", required=False, max_len=64) or "all"
    grade = _clean_str(payload.get("grade", "all"), "grade", required=False, max_len=40) or "all"
    stream = _clean_str(payload.get("stream", "all"), "stream", required=False, max_len=32) or "all"
    medium = normalize_medium(payload.get("medium", "all"), default="all", allow_all=True)

    subject = _clean_str(payload.get("subject", "all"), "subject", required=False, max_len=64).lower() or "all"
    topic = _clean_str(payload.get("topic", "all"), "topic", required=False, max_len=120) or "all"
    difficulty = normalize_difficulty(payload.get("difficulty", "all"), default="all", allow_all=True)

    num_questions = payload.get("num_questions", 10)
    if not isinstance(num_questions, int) or isinstance(num_questions, bool) or not (1 <= num_questions <= 100):
        raise ValidationError("num_questions must be an integer between 1 and 100.")

    return {
        "exam_category": exam_category,
        "exam_name": exam_name,
        "state_name": state_name,
        "grade": grade,
        "stream": stream,
        "medium": medium,
        "subject": subject,
        "topic": topic,
        "difficulty": difficulty,
        "num_questions": num_questions,
    }
