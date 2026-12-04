from app.validators import validate_and_normalize


def _form(**extra):
    return {
        "full_name": "Casey Example",
        "email": "casey@example.com",
        **extra,
    }


def test_mode_defaults_to_polish_and_accepts_supported_values():
    assert validate_and_normalize(_form())["mode"] == "polish"
    assert validate_and_normalize(_form(mode="format"))["mode"] == "format"
    assert validate_and_normalize(_form(mode="polish"))["mode"] == "polish"


def test_invalid_mode_falls_back_to_polish():
    assert validate_and_normalize(_form(mode="other"))["mode"] == "polish"
