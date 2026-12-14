from app.normalize import normalize_text
from app.pii import redact, verhoeff_check_digit, verhoeff_ok


def test_phone_email_masked():
    out, found = redact("call 9876543210 or a@b.com")
    assert out == "call [REDACTED_PII] or [REDACTED_PII]"
    assert set(found) == {"PHONE", "EMAIL"}


def test_aadhaar_checksum():
    base = "23456789012"
    valid = base + verhoeff_check_digit(base)
    assert verhoeff_ok(valid)
    assert redact(f"id {valid}")[1] == ["AADHAAR"]
    assert redact("order 123456789012 shipped")[1] == []


def test_hard_negatives_untouched():
    for t in ["the year 2024 was great", "price Rs 12,500", "version 2.4.1", "scored 98.5 marks", "300.1.1.1 is no ip"]:
        assert redact(t)[1] == [], t


def test_normalize():
    assert normalize_text("RT @a: sooooo good http://x.co/abc @bob") == "sooo good http @user"


def test_wider_formats():
    for t, typ in [("call +91 98765 43210", "PHONE"), ("98-765-43210", "PHONE"), ("௯௮௭௬௫௪௩௨௧௦", "PHONE"),
                   ("nine eight seven six five four three two one zero", "PHONE"), ("ravi at gmail dot com", "EMAIL"),
                   ("pay ravi99@oksbi", "UPI"), ("pan ABCDE1234F", "PAN"), ("TN09AB1234 car", "PLATE"),
                   ("pin 600042", "PIN"), ("ip 192.168.1.10", "IPV4")]:
        out, f = redact(t)
        assert f == [typ] and "[REDACTED_PII]" in out, (t, f)


def test_styles_and_tamil_text_preserved():
    assert redact("call 9876543210 இது", "typed")[0] == "call [PHONE] இது"
    assert redact("call 9876543210 ok", "delete")[0] == "call  ok"
    assert redact("௯௮௭௬௫௪௩௨௧௦ ௫ படம்")[0] == "[REDACTED_PII] ௫ படம்"
