"""Excel (.xlsx) export, sample template, and import parser for svlexamsaathi Admin."""

from __future__ import annotations

import io
import re
from typing import Any

from openpyxl import Workbook, load_workbook
from openpyxl.styles import Alignment, Font, PatternFill

from validators import ALLOWED_STATUSES, ValidationError, validate_question_payload

EXPORT_COLUMNS = [
    "id",
    "status",
    "exam_category",
    "exam_name",
    "state_name",
    "grade",
    "stream",
    "subject",
    "topic",
    "qtype",
    "difficulty",
    "correct_answer",
    "prompt_en",
    "option_a_en",
    "option_b_en",
    "option_c_en",
    "option_d_en",
    "answer_en",
    "acceptable_answers_en",
    "hint_en",
    "explanation_en",
    "prompt_hi",
    "option_a_hi",
    "option_b_hi",
    "option_c_hi",
    "option_d_hi",
    "answer_hi",
    "acceptable_answers_hi",
    "hint_hi",
    "explanation_hi",
    "prompt_gu",
    "option_a_gu",
    "option_b_gu",
    "option_c_gu",
    "option_d_gu",
    "answer_gu",
    "acceptable_answers_gu",
    "hint_gu",
    "explanation_gu",
    "admin_note",
    "image_data",
]

HEADER_ALIASES = {
    "class": "grade",
    "classes": "grade",
    "grades": "grade",
    "class_level": "grade",
    "state": "state_name",
    "exam": "exam_name",
    "board": "exam_name",
    "chapter": "topic",
    "chapter_name": "topic",
    "format": "qtype",
    "type": "qtype",
    "question": "prompt_en",
    "question_en": "prompt_en",
    "question_with_year": "prompt_en",
    "question_hi": "prompt_hi",
    "question_gu": "prompt_gu",
    "option_a": "option_a_en",
    "option_b": "option_b_en",
    "option_c": "option_c_en",
    "option_d": "option_d_en",
    "answer": "correct_answer",
    "explanation": "explanation_en",
    "hint": "hint_en",
    "acceptable_answers": "acceptable_answers_en",
}

LETTERS = ["A", "B", "C", "D"]


def _format_pairs(pairs: list[dict] | None) -> str:
    if not pairs:
        return ""
    return " | ".join(f"{p.get('left', '')} => {p.get('right', '')}" for p in pairs)


def _parse_pairs(raw: str) -> list[dict[str, str]]:
    pairs = []
    for chunk in str(raw or "").split("|"):
        part = chunk.strip()
        if not part:
            continue
        if "=>" in part:
            left, right = part.split("=>", 1)
        elif "=" in part:
            left, right = part.split("=", 1)
        else:
            raise ValidationError("Matching pairs must use 'Left => Right | Left2 => Right2' format.")
        pairs.append({"left": left.strip(), "right": right.strip()})
    return pairs


def _extract_lang_cells(qtype: str, content: dict | None) -> dict[str, str]:
    if not content:
        return {
            "prompt": "",
            "option_a": "",
            "option_b": "",
            "option_c": "",
            "option_d": "",
            "answer": "",
            "acceptable_answers": "",
            "hint": "",
            "explanation": "",
        }
    opts = content.get("options") or []
    ans = ""
    if qtype in {"one_word", "fill_blank"}:
        ans = str(content.get("answer") or "")
    elif qtype == "matching":
        ans = _format_pairs(content.get("pairs"))
    alts = content.get("acceptableAnswers") or []
    return {
        "prompt": str(content.get("prompt") or ""),
        "option_a": str(opts[0]) if len(opts) > 0 else "",
        "option_b": str(opts[1]) if len(opts) > 1 else "",
        "option_c": str(opts[2]) if len(opts) > 2 else "",
        "option_d": str(opts[3]) if len(opts) > 3 else "",
        "answer": ans,
        "acceptable_answers": ", ".join(str(x) for x in alts),
        "hint": str(content.get("hint") or ""),
        "explanation": str(content.get("explanation") or ""),
    }


def _question_to_row(q: dict) -> list[Any]:
    qtype = q.get("qtype", "objective")
    c_en = q.get("content_en")
    c_hi = q.get("content_hi")
    c_gu = q.get("content_gu")
    primary = c_en or c_hi or c_gu or {}

    correct_ans = ""
    if qtype == "objective":
        idx = primary.get("correctIndex")
        if isinstance(idx, int) and 0 <= idx < 4:
            correct_ans = LETTERS[idx]
    elif qtype == "true_false":
        val = primary.get("correctBool")
        if isinstance(val, bool):
            correct_ans = "TRUE" if val else "FALSE"
    elif qtype in {"one_word", "fill_blank"}:
        correct_ans = str(primary.get("answer") or "")
    elif qtype == "matching":
        correct_ans = _format_pairs(primary.get("pairs"))

    en_cells = _extract_lang_cells(qtype, c_en)
    hi_cells = _extract_lang_cells(qtype, c_hi)
    gu_cells = _extract_lang_cells(qtype, c_gu)

    return [
        q.get("id") or "",
        q.get("status") or "pending",
        q.get("exam_category") or "competitive",
        q.get("exam_name") or "",
        q.get("state_name") or "All",
        q.get("grade") or "All",
        q.get("stream") or "All",
        q.get("subject") or "gk",
        q.get("topic") or "",
        qtype,
        q.get("difficulty") or "medium",
        correct_ans,
        en_cells["prompt"],
        en_cells["option_a"],
        en_cells["option_b"],
        en_cells["option_c"],
        en_cells["option_d"],
        en_cells["answer"],
        en_cells["acceptable_answers"],
        en_cells["hint"],
        en_cells["explanation"],
        hi_cells["prompt"],
        hi_cells["option_a"],
        hi_cells["option_b"],
        hi_cells["option_c"],
        hi_cells["option_d"],
        hi_cells["answer"],
        hi_cells["acceptable_answers"],
        hi_cells["hint"],
        hi_cells["explanation"],
        gu_cells["prompt"],
        gu_cells["option_a"],
        gu_cells["option_b"],
        gu_cells["option_c"],
        gu_cells["option_d"],
        gu_cells["answer"],
        gu_cells["acceptable_answers"],
        gu_cells["hint"],
        gu_cells["explanation"],
        q.get("admin_note") or "",
        q.get("image_data") or "",
    ]


def _build_workbook(rows: list[list[Any]]) -> bytes:
    wb = Workbook()
    ws = wb.active
    ws.title = "Questions"
    ws.freeze_panes = "A2"

    header_fill = PatternFill(start_color="4F46E5", end_color="4F46E5", fill_type="solid")
    header_font = Font(color="FFFFFF", bold=True, size=10)
    ws.append(EXPORT_COLUMNS)
    for col_idx in range(1, len(EXPORT_COLUMNS) + 1):
        cell = ws.cell(row=1, column=col_idx)
        cell.fill = header_fill
        cell.font = header_font
        cell.alignment = Alignment(horizontal="center", vertical="center")

    for row in rows:
        ws.append(row)

    wide_cols = {"prompt_en", "prompt_hi", "prompt_gu", "explanation_en", "explanation_hi", "explanation_gu", "topic"}
    for idx, col_name in enumerate(EXPORT_COLUMNS, start=1):
        col_letter = ws.cell(row=1, column=idx).column_letter
        ws.column_dimensions[col_letter].width = 36 if col_name in wide_cols else 18

    guide = wb.create_sheet(title="Guide")
    guide.append(["Column / Field", "Description & Allowed Values"])
    guide_rows = [
        ["id", "Leave blank to add a NEW question. Keep existing numeric ID to UPDATE that question on re-upload."],
        ["status", "pending | verified | rejected (defaults to selected upload status when blank)."],
        ["exam_category", "competitive | school_exam"],
        ["exam_name", "Exam or Board name, e.g. CBSE, GBSE, Patwari, Bank PRO, JEE, NEET, or any custom name."],
        ["state_name", "All | National | Gujarat | Rajasthan | MP | Maharashtra | any state name."],
        ["grade", "All | single class (e.g. Class 10) | multiple comma-separated classes up to 10 (e.g. Class 8, Class 9, Class 10) | Graduate"],
        ["stream", "All | Science | Commerce | Humanities"],
        ["subject", "math, science, ip, it_402, gk, physics, chemistry, biology, accountancy, english, hindi, gujarati, or any custom subject."],
        ["qtype", "objective | true_false | one_word | fill_blank | matching"],
        ["difficulty", "easy | medium | hard"],
        ["correct_answer", "objective: A/B/C/D | true_false: TRUE/FALSE | one_word/fill_blank: exact answer text | matching: Left1 => Right1 | Left2 => Right2"],
        ["prompt_en / _hi / _gu", "Fill at least one language (EN, HI, or GU). Only non-empty language blocks are imported."],
    ]
    for gr in guide_rows:
        guide.append(gr)
    guide.column_dimensions["A"].width = 24
    guide.column_dimensions["B"].width = 95

    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()


def export_questions_xlsx(questions: list[dict]) -> bytes:
    """Serialize serialized question dicts into an .xlsx workbook."""
    rows = [_question_to_row(q) for q in questions]
    return _build_workbook(rows)


def build_template_xlsx() -> bytes:
    """Return a sample Excel template with 2 example rows ready for bulk import."""
    sample_rows = [
        _question_to_row(
            {
                "id": "",
                "status": "pending",
                "exam_category": "school_exam",
                "exam_name": "CBSE",
                "state_name": "All",
                "grade": "Class 10",
                "stream": "All",
                "subject": "math",
                "topic": "Quadratic Equations",
                "qtype": "objective",
                "difficulty": "easy",
                "content_en": {
                    "prompt": "What is the discriminant of ax^2 + bx + c = 0?",
                    "options": ["b^2 + 4ac", "b^2 - 4ac", "4ac - b^2", "2a"],
                    "correctIndex": 1,
                    "explanation": "The discriminant D = b^2 - 4ac determines the nature of roots.",
                },
            }
        ),
        _question_to_row(
            {
                "id": "",
                "status": "pending",
                "exam_category": "competitive",
                "exam_name": "General GK",
                "state_name": "National",
                "grade": "All",
                "stream": "All",
                "subject": "gk",
                "topic": "Indian Polity",
                "qtype": "true_false",
                "difficulty": "easy",
                "content_en": {
                    "prompt": "The Rajya Sabha is a permanent house and cannot be dissolved.",
                    "correctBool": True,
                    "explanation": "One-third of members retire every two years.",
                },
            }
        ),
    ]
    return _build_workbook(sample_rows)


def _cell_str(val: Any) -> str:
    if val is None:
        return ""
    if isinstance(val, bool):
        return "TRUE" if val else "FALSE"
    if isinstance(val, float) and val.is_integer():
        return str(int(val))
    return str(val).strip()


def _parse_objective_index(raw_ans: str, options: list[str]) -> int:
    clean = raw_ans.strip()
    upper = clean.upper()
    letter_map = {"A": 0, "B": 1, "C": 2, "D": 3, "OPTION A": 0, "OPTION B": 1, "OPTION C": 2, "OPTION D": 3}
    if upper in letter_map:
        return letter_map[upper]
    if clean in {"0", "1", "2", "3"}:
        return int(clean)
    if clean == "4":
        return 3
    for idx, opt in enumerate(options):
        if opt.strip().casefold() == clean.casefold() and clean != "":
            return idx
    raise ValidationError(f"Invalid objective correct_answer '{raw_ans}'. Use A, B, C, or D.")


def _parse_bool_answer(raw_ans: str) -> bool:
    norm = raw_ans.strip().lower()
    if norm in {"true", "t", "yes", "1"}:
        return True
    if norm in {"false", "f", "no", "0"}:
        return False
    raise ValidationError(f"Invalid true_false correct_answer '{raw_ans}'. Use TRUE or FALSE.")


def parse_questions_xlsx(xlsx_bytes: bytes, default_status: str = "pending") -> tuple[list[dict], list[str]]:
    """Parse an uploaded .xlsx workbook into validated question import items and row errors."""
    if default_status not in ALLOWED_STATUSES:
        default_status = "pending"
    try:
        wb = load_workbook(io.BytesIO(xlsx_bytes), data_only=True)
    except Exception as exc:
        raise ValidationError("Could not read Excel file. Please upload a valid .xlsx file.") from exc

    ws = wb["Questions"] if "Questions" in wb.sheetnames else wb.active
    rows_iter = ws.iter_rows(values_only=True)
    try:
        header_raw = next(rows_iter)
    except StopIteration:
        raise ValidationError("Excel sheet is empty.")

    col_map: dict[str, int] = {}
    for idx, cell in enumerate(header_raw):
        norm_col = re.sub(r"[\s-]+", "_", _cell_str(cell).lower()).strip("_")
        canonical = HEADER_ALIASES.get(norm_col, norm_col)
        if canonical and canonical not in col_map:
            col_map[canonical] = idx

    if not any(k in col_map for k in ("prompt_en", "prompt_hi", "prompt_gu")):
        raise ValidationError("Missing question prompt column (expected 'prompt_en', 'prompt_hi', or 'prompt_gu').")

    parsed_items: list[dict] = []
    errors: list[str] = []

    for row_num, raw_row in enumerate(rows_iter, start=2):
        def get_val(name: str, default: str = "") -> str:
            col_idx = col_map.get(name)
            if col_idx is None or col_idx >= len(raw_row):
                return default
            val = _cell_str(raw_row[col_idx])
            return val if val != "" else default

        if all(_cell_str(c) == "" for c in raw_row):
            continue

        try:
            raw_id = get_val("id")
            existing_id: int | None = None
            if raw_id:
                if not raw_id.isdigit():
                    raise ValidationError(f"Invalid numeric id '{raw_id}'.")
                existing_id = int(raw_id)

            qtype = get_val("qtype", "objective").lower()
            raw_status = get_val("status", default_status).lower()
            if raw_status not in ALLOWED_STATUSES:
                raise ValidationError(f"Invalid status '{raw_status}'. Use pending, verified, or rejected.")

            correct_raw = get_val("correct_answer")

            def build_lang(lang: str) -> dict | None:
                prompt = get_val(f"prompt_{lang}")
                if not prompt:
                    return None
                explanation = get_val(f"explanation_{lang}")
                if qtype == "objective":
                    opts = [
                        get_val(f"option_a_{lang}"),
                        get_val(f"option_b_{lang}"),
                        get_val(f"option_c_{lang}"),
                        get_val(f"option_d_{lang}"),
                    ]
                    idx = _parse_objective_index(correct_raw, opts)
                    return {
                        "prompt": prompt,
                        "options": opts,
                        "correctIndex": idx,
                        "explanation": explanation,
                    }
                if qtype == "true_false":
                    return {
                        "prompt": prompt,
                        "correctBool": _parse_bool_answer(correct_raw),
                        "explanation": explanation,
                    }
                if qtype in {"one_word", "fill_blank"}:
                    ans = get_val(f"answer_{lang}") or correct_raw
                    return {
                        "prompt": prompt,
                        "answer": ans,
                        "acceptableAnswers": get_val(f"acceptable_answers_{lang}"),
                        "hint": get_val(f"hint_{lang}"),
                        "explanation": explanation,
                    }
                if qtype == "matching":
                    pair_str = get_val(f"answer_{lang}") or correct_raw
                    return {
                        "prompt": prompt,
                        "pairs": _parse_pairs(pair_str),
                        "explanation": explanation,
                    }
                raise ValidationError(f"Unsupported qtype '{qtype}'.")

            payload = {
                "qtype": qtype,
                "exam_category": get_val("exam_category", "competitive"),
                "exam_name": get_val("exam_name", "General GK"),
                "state_name": get_val("state_name", "All"),
                "grade": get_val("grade", "All"),
                "stream": get_val("stream", "All"),
                "subject": get_val("subject", "gk"),
                "topic": get_val("topic", "General"),
                "difficulty": get_val("difficulty", "medium"),
                "image_data": get_val("image_data") or None,
                "content_en": build_lang("en"),
                "content_hi": build_lang("hi"),
                "content_gu": build_lang("gu"),
            }
            normalized = validate_question_payload(payload)
            parsed_items.append(
                {
                    "row_num": row_num,
                    "existing_id": existing_id,
                    "status": raw_status,
                    "admin_note": get_val("admin_note")[:500],
                    "normalized": normalized,
                }
            )
        except ValidationError as exc:
            errors.append(f"Row {row_num}: {exc}")

    return parsed_items, errors
