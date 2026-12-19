"""Bootstrap seed helper for svlexamsaathi (Admin account only, zero pre-populated questions)."""


def get_seed_users() -> list[tuple[str, str, str, str, str, str]]:
    """Return initial bootstrap Admin user: (username, display_name, mobile_number, role, preferred_medium, password)."""
    return [
        ("admin", "Exam Admin", "9000000001", "admin", "en", "admin123"),
    ]
