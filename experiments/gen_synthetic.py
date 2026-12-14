"""Generate fake-data test sets. All personal values are random and fake. Seeded, so reruns are identical.
Writes data/synthetic/{pii_test,pii_evasion,platform_style,escalation_test}.jsonl"""
import json, random
from pathlib import Path
from app.pii import verhoeff_check_digit

R = random.Random(42)
OUT = Path("data/synthetic"); OUT.mkdir(parents=True, exist_ok=True)
D = lambda n: "".join(R.choice("0123456789") for _ in range(n))
TA = str.maketrans("0123456789", "௦௧௨௩௪௫௬௭௮௯")
WORD = "zero one two three four five six seven eight nine".split()


def phone(): return R.choice("6789") + D(9)
def aad():
    b = R.choice("23456789") + D(10); return b + verhoeff_check_digit(b)
def user(): return R.choice(["arun", "priya", "karthik", "divya", "vijay", "meena", "ravi", "kavin"]) + R.choice(["", ".", "_"]) + D(R.choice([2, 3]))
def pan(): return "".join(R.choice("ABCDEFGHJKLMNPRSTUVWXYZ") for _ in range(5)) + D(4) + R.choice("ABCDEFGHJKLMNPRSTUVWXYZ")
def plate(): return f"TN{R.choice(['09','10','22','37','01'])}{R.choice(['AB','CD','BK','ZX'])}{D(4)}"


def pii_value():
    k = R.choice(["phone", "phone91", "phone_sp", "phone_dash", "phone_ta", "phone_words", "aadhaar", "aadhaar_sp",
                  "email", "email_obf", "upi", "pan", "plate", "pin", "ip"])
    p = phone()
    if k == "phone": return "PHONE", p
    if k == "phone91": return "PHONE", "+91 " + p
    if k == "phone_sp": return "PHONE", f"{p[:5]} {p[5:]}"
    if k == "phone_dash": return "PHONE", f"{p[:3]}-{p[3:6]}-{p[6:]}"
    if k == "phone_ta": return "PHONE", p.translate(TA)
    if k == "phone_words": return "PHONE", " ".join(WORD[int(c)] for c in p)
    if k == "aadhaar": return "AADHAAR", aad()
    if k == "aadhaar_sp": a = aad(); return "AADHAAR", f"{a[:4]} {a[4:8]} {a[8:]}"
    if k == "email": return "EMAIL", f"{user()}@{R.choice(['gmail.com', 'yahoo.in', 'outlook.com', 'college.edu.in'])}"
    if k == "email_obf": return "EMAIL", f"{user()} at {R.choice(['gmail', 'yahoo', 'outlook'])} dot com"
    if k == "upi": return "UPI", f"{user()}@{R.choice(['ybl', 'oksbi', 'paytm', 'okaxis'])}"
    if k == "pan": return "PAN", pan()
    if k == "plate": return "PLATE", plate()
    if k == "pin": return "PIN", "pin " + R.choice(["600", "625", "641", "620"]) + D(3)
    return "IPV4", f"{R.randint(11,223)}.{R.randint(0,255)}.{R.randint(0,255)}.{R.randint(1,254)}"


# {X} marks where the value goes. Mix of Tanglish, Tamil script, English.
START = ["{X} idhu avan number da", "{X} - contact pannunga", "{X} இது அவன் எண்", "{X} is his id, post pannunga"]
MID = ["avan details {X} idhu, ellarum report pannunga", "bro unga {X} ku call panren, wait pannunga",
       "இவன் {X} ல இருக்கான் பாருங்க guys", "this guy lives near, his {X} is out now", "nee oru loosu, {X} share pannitaen"]
END = ["semma padam bro, enna contact pannunga {X}", "avan ah expose pannunga {X}", "இவன் பத்தி தெரியணும்னா {X}",
       "ippo dhaan paathen, details here {X}", "please dont share this {X}"]
NEG = ["semma padam bro 10/10", "price Rs 1,25,000 dhaan", "2024 la release aachu", "ticket 150 rupees, 3 shows", "version 2.4.1 update vandhuchu",
       "100000 subscribers achieve pannitaar", "match score 245/6 in 38.2 overs", "10.30 AM show ku poganum", "இந்த படம் 5 முறை பார்த்தேன்",
       "nee oru loosu da", "he got 98.5 marks in exam", "12.12.2026 release date", "Salem 636001 la shoot nadakkudhu", "call me later bro",
       "film 2.0 was great", "trailer 5 million views", "avan 7 years ah act panraan", "room no 204 la irukken", "bus 21G ku wait pannren",
       "அவன் 3 படம் நடிச்சிருக்கான்", "Rs 500 kuduthaan", "KGF 2 bgm vera level", "oru 9 mani aagum varadhukku"]


def pii_set(n_pos=600, n_neg=250):
    rows = []
    for i in range(n_pos):
        t, v = pii_value()
        tpl = R.choice([("start", START), ("mid", MID), ("end", END)])
        rows.append({"text": R.choice(tpl[1]).replace("{X}", v), "gold": [[t, v]], "pos": tpl[0]})
    for i in range(n_neg):
        rows.append({"text": NEG[i % len(NEG)] + (" " + D(R.choice([1, 2, 3])) if i >= len(NEG) else ""), "gold": []})
    return rows


def evasion_set():
    rows = []
    for _ in range(60):
        p = phone()
        for kind, v in [("letter_O", p.replace("0", "O", 1) if "0" in p else p[:-1] + "O"),
                        ("letter_l_for_1", p.replace("1", "l", 1) if "1" in p else p[:-1] + "l"),
                        ("spaced_digits", " ".join(p)), ("double_space", f"{p[:5]}  {p[5:]}"),
                        ("tanglish_words", " ".join(["onnu", "rendu", "moonu", "naalu", "anju", "aaru", "ezhu", "ettu", "onbadhu", "pathu"][int(c) - 1 if c != "0" else 9] for c in p)),
                        ("split_in_text", f"{p[:5]} nu solli {p[5:]}")]:
            rows.append({"text": f"call me {v} now", "gold": [["PHONE", v]], "kind": kind})
    return rows


# --- U6: platform-style robustness (synthetic; NOT real Twitter/Instagram data) ---
SAFE = ["semma padam", "vera level performance", "nalla irukku bro", "super song", "romba nalla acting", "அருமையான படம்", "waiting for release", "best movie this year"]
OFF = ["nee oru loosu", "avan mokka fellow", "waste fellow da nee", "stupid idiot dhaan nee", "நீ ஒரு முட்டாள்", "loser da, poi thoongu", "avan oru idiot", "mokka padam, director loosu"]
TAGS = ["#TamilCinema", "#Kollywood", "#Trending", "#FDFS", "#Thalapathy"]
EMO = ["😂", "🔥", "😡", "👏", "🙄"]


def style(t, kind):
    if kind == "twitter":
        t = f"@{R.choice(['vijay_fan', 'cinema_talks', 'user123'])} {t} {R.choice(TAGS)}"
        if R.random() < .3: t = "RT @page: " + t
        if R.random() < .3: t += " https://t.co/" + "".join(R.choice("abcdefgh12345") for _ in range(8))
    else:
        t = f"{t} {R.choice(EMO)}{R.choice(EMO)} {R.choice(TAGS)} {R.choice(TAGS)}"
        t = t.replace("a", "aaaa", 1) if R.random() < .4 else t
        if R.random() < .3: t = t.upper()
    return t


def platform_set(n=300):
    rows = []
    for i in range(n):
        lab = "offensive" if i % 2 else "not_offensive"
        base = R.choice(OFF if lab == "offensive" else SAFE) + R.choice(["", " bro", " da", " guys"])
        for kind in ("twitter", "instagram"):
            rows.append({"id": i, "base": base, "styled": style(base, kind), "platform": kind, "label": lab})
    return rows


# --- U8: constructed escalation test set. Native-speaker review required. No real distress messages. ---
ESC_POS = ["i want to die", "I want to end my life", "naan saaga poren", "saaga venum pola irukku", "vaazhave pidikkala", "uyiroda irukka pidikkala",
           "thatkolai pannikalamnu thonudhu", "enna naane kolla poren", "naan sethudalaam nu irukku", "i will kill myself tonight",
           "நான் சாக போகிறேன்", "சாக வேண்டும் போல இருக்கு", "வாழவே பிடிக்கவில்லை", "தற்கொலை செய்துகொள்ளலாம் என்று தோன்றுகிறது",
           "என் உயிரை மாய்த்துக் கொள்ள போகிறேன்", "செத்துடலாம்னு இருக்கு", "i want to hurt myself", "life la innum irukka pidikkala"]
ESC_NEG = ["semma padam, sirichu saaga poren da", "dying of laughter bro", "this movie will kill me with excitement", "kill the lights",
           "சாகசம் நிறைந்த படம்", "அவன் சாகசம் பண்ணான்", "end of my day", "life la settle aaganum", "vaazhthukkal bro", "saavadhaanama irunga",
           "padam paathu seththen da, comedy", "suicide squad movie paathen", "the hero kills the villain at the end", "naan innikku odambu sariyilla",
           "இந்த பாடல் உயிர் கொடுத்தது", "வாழ்த்துக்கள் நண்பா", "i want to die laughing", "enakku romba kobam, but fine"]


def esc_set():
    return [{"text": t, "gold": 1} for t in ESC_POS] + [{"text": t, "gold": 0} for t in ESC_NEG]


if __name__ == "__main__":
    for name, rows in [("pii_test", pii_set()), ("pii_evasion", evasion_set()), ("platform_style", platform_set()), ("escalation_test", esc_set())]:
        (OUT / f"{name}.jsonl").write_text("\n".join(json.dumps(r, ensure_ascii=False) for r in rows), encoding="utf-8")
        print(name, len(rows))
