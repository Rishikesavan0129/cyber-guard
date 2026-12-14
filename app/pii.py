"""Anti-doxxing PII redaction: regex rules + Verhoeff checksum for Aadhaar-format numbers."""
import re

_d = [[0,1,2,3,4,5,6,7,8,9],[1,2,3,4,0,6,7,8,9,5],[2,3,4,0,1,7,8,9,5,6],[3,4,0,1,2,8,9,5,6,7],[4,0,1,2,3,9,5,6,7,8],
      [5,9,8,7,6,0,4,3,2,1],[6,5,9,8,7,1,0,4,3,2],[7,6,5,9,8,2,1,0,4,3],[8,7,6,5,9,3,2,1,0,4],[9,8,7,6,5,4,3,2,1,0]]
_p = [[0,1,2,3,4,5,6,7,8,9],[1,5,7,6,2,8,3,0,9,4],[5,8,0,3,7,9,6,1,4,2],[8,9,1,6,0,4,3,5,2,7],
      [9,4,5,3,1,2,6,8,7,0],[4,2,8,6,5,7,3,9,0,1],[2,7,9,3,8,0,6,4,1,5],[7,0,4,6,9,1,3,2,5,8]]
_inv = [0,4,3,2,1,5,6,7,8,9]


def verhoeff_ok(num: str) -> bool:
    c = 0
    for i, ch in enumerate(reversed(num)):
        c = _d[c][_p[i % 8][int(ch)]]
    return c == 0


def verhoeff_check_digit(num: str) -> str:
    c = 0
    for i, ch in enumerate(reversed(num)):
        c = _d[c][_p[(i + 1) % 8][int(ch)]]
    return str(_inv[c])


# Tamil digits (U+0BE6..U+0BEF) are mapped 1:1 to ASCII so patterns match; text is replaced by span in the original.
_TAMIL_DIGITS = {0x0BE6 + i: ord(str(i)) for i in range(10)}
_WORDS = "zero|oh|one|two|three|four|five|six|seven|eight|nine"
_PROV = "gmail|yahoo|outlook|hotmail|rediffmail|icloud"
_UPI = "ybl|oksbi|okhdfcbank|okicici|okaxis|paytm|upi|ibl|axl|apl|sbi|icici|hdfcbank|axisbank"

# Order matters: more specific patterns run first. A pattern with one group redacts only that group.
PATTERNS = {
    "UPI":     re.compile(rf"(?<![\w.-])[\w.-]{{2,}}@(?:{_UPI})\b", re.I),
    "EMAIL":   re.compile(r"\b[\w.+-]+@[\w-]+\.[\w.-]+\b"),
    "EMAIL_OBF": re.compile(rf"\b[\w.+-]+\s*(?:\(at\)|\[at\]|\bat\b)\s*(?:{_PROV})\s*(?:\(dot\)|\[dot\]|\bdot\b)\s*(?:com|in|co\s*(?:\(dot\)|\bdot\b)\s*in)\b", re.I),
    "IPV4":    re.compile(r"\b(?:\d{1,3}\.){3}\d{1,3}\b"),
    "AADHAAR": re.compile(r"(?<!\d)\d{4}[\s-]?\d{4}[\s-]?\d{4}(?!\d)"),
    "PHONE":   re.compile(r"(?<!\d)(?:(?:\+|00)?91[\s.-]*)?(?:0[\s-]*)?[6-9](?:[\s.-]{0,2}\d){9}(?!\d)"),
    "PHONE_WORDS": re.compile(rf"\b(?:(?:{_WORDS})[\s,-]+){{9,}}(?:{_WORDS})\b", re.I),
    "PAN":     re.compile(r"\b[A-Z]{5}\d{4}[A-Z]\b", re.I),
    "PLATE":   re.compile(r"\b(?:TN|KA|KL|AP|TS|MH|DL|PY)[\s-]?\d{1,2}[\s-]?[A-Z]{1,3}[\s-]?\d{4}\b", re.I),
    "PIN":     re.compile(r"\b(?:pin\s?code|pincode|pin|zip)\s*[:\-]?\s*([1-9]\d{2}\s?\d{3})(?!\d)", re.I),
}
# Types reported under one name.
_ALIAS = {"EMAIL_OBF": "EMAIL", "PHONE_WORDS": "PHONE"}
STYLES = ("generic", "typed", "delete")


def _valid(label: str, s: str) -> bool:
    if label == "AADHAAR":
        return verhoeff_ok(re.sub(r"\D", "", s))
    if label == "IPV4":
        return all(int(x) <= 255 for x in s.split("."))
    return True


def redact(text: str, style: str = "generic"):
    """Return (redacted_text, list_of_pii_types_found). style: generic | typed | delete."""
    found = []
    work = text.translate(_TAMIL_DIGITS)          # same length as text
    for label, pat in PATTERNS.items():
        out_w, out_t, pos = [], [], 0
        for m in pat.finditer(work):
            a, b = m.span(1) if pat.groups else m.span()
            if not _valid(label, work[a:b]):
                continue
            name = _ALIAS.get(label, label)
            rep = {"generic": "[REDACTED_PII]", "typed": f"[{name}]", "delete": ""}[style]
            out_w.append(work[pos:a] + rep)
            out_t.append(text[pos:a] + rep)
            pos = b
            found.append(name)
        if pos:
            work = "".join(out_w) + work[pos:]
            text = "".join(out_t) + text[pos:]
    return text, found
