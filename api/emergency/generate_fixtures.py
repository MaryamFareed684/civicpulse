"""Generate 35 fake flood emergency reports (Week 1, Member 3).

Output: fixtures/emergency/emergency_reports.json
Format: contracts.md section 11 (a Report plus an `expected` block).
Run from the repo root:  python api\\emergency\\generate_fixtures.py
"""
import json
import random
import uuid
from collections import Counter
from datetime import datetime, timedelta, timezone
from pathlib import Path

OUTPUT = (
    Path(__file__).resolve().parents[2] / "fixtures" / "emergency" / "emergency_reports.json"
)

# Allowed values copied from contracts.md section 2
LANGUAGES = {"en", "ur", "roman_ur", "ps"}
NEEDS = {"rescue_stranded", "medical", "food_water", "shelter", "road_blocked", "other"}
VULNERABLE = {"children", "elderly", "injured", "pregnant", "disabled"}

# Approximate centres (lat, lng) of flood-prone areas around Peshawar
AREAS = {
    "charsadda": (34.1453, 71.7308),
    "charsadda_village": (34.1900, 71.7100),
    "nowshera": (34.0159, 71.9747),
    "pabbi": (34.0089, 71.7956),
    "shabqadar": (34.2167, 71.5667),
    "warsak_road": (34.0300, 71.4600),
    "hayatabad": (33.9900, 71.4300),
    "chamkani": (34.0237, 71.6226),
}

NAMESPACE = uuid.NAMESPACE_URL


def e(area, lang, text, needs, people, vulnerable, severity, group, minute):
    """One fake report. The first need in `needs` is the expected category."""
    return {
        "area": area, "language": lang, "text": text, "needs": needs,
        "people": people, "vulnerable": vulnerable, "severity": severity,
        "group": group, "minute": minute,
    }


REPORTS = [
    # --- Group 1: school in Charsadda, many people trapped (3 reports) ---
    e("charsadda", "roman_ur",
      "Charsadda mein school ki building ke ird gird paani bhar gaya hai, 40 log phanse hue hain, bache aur bujurg bhi hain, boat chahiye",
      ["rescue_stranded"], 40, ["children", "elderly"], 5, "stranded-charsadda-school-01", 5),
    e("charsadda", "en",
      "Around 35 people including many children are trapped in the government school in Charsadda. Water is rising around the building. We need a boat.",
      ["rescue_stranded"], 35, ["children"], 5, "stranded-charsadda-school-01", 22),
    e("charsadda", "ur",
      "چارسدہ کے سرکاری اسکول میں تقریباً 40 افراد پھنسے ہوئے ہیں، بچے اور بزرگ بھی ہیں، فوری کشتی بھیجیں",
      ["rescue_stranded"], 40, ["children", "elderly"], 5, "stranded-charsadda-school-01", 41),

    # --- Group 2: pregnant woman in labour, Nowshera (2 reports) ---
    e("nowshera", "roman_ur",
      "Nowshera ke mohallay mein ek hamila aurat ko dard shuru ho gaya hai, gali mein paani hai, ambulance nahi pohanch rahi, foran madad chahiye",
      ["medical", "rescue_stranded"], 1, ["pregnant"], 5, "medical-nowshera-pregnant-01", 12),
    e("nowshera", "en",
      "A pregnant woman is in labour at our home in Nowshera. Streets are flooded and the ambulance cannot reach us. Please send a boat or help to take her to hospital.",
      ["medical", "rescue_stranded"], 1, ["pregnant"], 5, "medical-nowshera-pregnant-01", 30),

    # --- Group 3: no food or water at Pabbi relief camp (3 reports) ---
    e("pabbi", "roman_ur",
      "Pabbi ke relief camp mein pichle 2 din se khana aur peene ka saaf paani nahi aaya, 120 log hain, bache beemar ho rahe hain",
      ["food_water"], 120, ["children"], 4, "food-water-pabbi-camp-01", 60),
    e("pabbi", "en",
      "No food or clean drinking water for two days at the Pabbi relief camp. Around 100 people, many children.",
      ["food_water"], 100, ["children"], 4, "food-water-pabbi-camp-01", 75),
    e("pabbi", "ps",
      "په پبي کمپ کې دوه ورځې کېږي چې خواړه او پاکې اوبه نشته، ماشومان هم دلته دي",
      ["food_water"], None, ["children"], 4, "food-water-pabbi-camp-01", 95),

    # --- Group 4: GT Road blocked near Pabbi (2 reports) ---
    e("pabbi", "en",
      "GT Road is completely under water near Pabbi. Trucks and cars are stuck, nobody can pass in either direction.",
      ["road_blocked"], None, [], 2, "road-blocked-gt-road-01", 18),
    e("pabbi", "roman_ur",
      "Pabbi ke paas GT Road par paani aa gaya hai, gaariyan phans gayi hain, rasta bilkul band hai",
      ["road_blocked"], None, [], 2, "road-blocked-gt-road-01", 44),

    # --- Group 5: family on a rooftop, Warsak Road (3 reports) ---
    e("warsak_road", "roman_ur",
      "Warsak Road par hamare ghar mein paani chhat tak aa raha hai, hum 7 log chhat par hain, 2 bache aur ek bujurg hain, jaldi rescue karo",
      ["rescue_stranded"], 7, ["children", "elderly"], 5, "stranded-warsak-road-roof-01", 8),
    e("warsak_road", "ur",
      "وارسک روڈ پر ہمارے گھر میں پانی بھر گیا ہے، ہم سات لوگ چھت پر ہیں، دو بچے اور ایک بزرگ ہیں، براہِ کرم فوری مدد بھیجیں",
      ["rescue_stranded"], 7, ["children", "elderly"], 5, "stranded-warsak-road-roof-01", 15),
    e("warsak_road", "en",
      "My neighbours on Warsak Road, a family of seven, are on their rooftop with two small children. Water is still rising.",
      ["rescue_stranded"], 7, ["children"], 5, "stranded-warsak-road-roof-01", 33),

    # --- Group 6: homeless families in the cold, Hayatabad (2 reports) ---
    e("hayatabad", "roman_ur",
      "Hayatabad mein 5 families ke ghar paani mein doob gaye hain, raat khule asmaan ke neeche guzar rahi hai, sardi hai, shelter chahiye",
      ["shelter"], 25, ["children", "elderly"], 4, "shelter-hayatabad-families-01", 120),
    e("hayatabad", "en",
      "Around 25 people from five flooded homes in Hayatabad are sleeping outside in the cold. We urgently need tents or a shelter.",
      ["shelter"], 25, ["children", "elderly"], 4, "shelter-hayatabad-families-01", 150),

    # --- Group 7: bridge collapse with injured people, Shabqadar (2 reports) ---
    e("shabqadar", "roman_ur",
      "Shabqadar mein pul toot gaya, 2 log zakhmi hain aur paani ke beech phanse hain, foran rescue aur doctor bhejo",
      ["rescue_stranded", "medical"], 2, ["injured"], 5, "injured-shabqadar-bridge-01", 55),
    e("shabqadar", "en",
      "Part of a small bridge collapsed near Shabqadar. Two injured men are stuck on the other side of the water, one is bleeding.",
      ["rescue_stranded", "medical"], 2, ["injured"], 5, "injured-shabqadar-bridge-01", 70),

    # --- Group 8: village without food or water, Charsadda (2 reports) ---
    e("charsadda_village", "roman_ur",
      "Charsadda ke gaon mein 3 din se aata, daal aur paani khatam hai, 60 log hain, rasta band hone ki wajah se koi nahi pohancha",
      ["food_water"], 60, ["children", "elderly"], 4, "food-water-charsadda-village-01", 180),
    e("charsadda_village", "ur",
      "چارسدہ کے ایک گاؤں میں تین دن سے آٹا اور پینے کا پانی ختم ہے، تقریباً ساٹھ افراد ہیں اور راستہ بند ہے",
      ["food_water"], 60, ["children", "elderly"], 4, "food-water-charsadda-village-01", 205),

    # --- Single reports (no duplicates) ---
    e("chamkani", "roman_ur",
      "Chamkani mein ek bujurg ko dil ka dora pada hai, gali mein paani hai, gaari nahi ja sakti, oxygen aur ambulance chahiye",
      ["medical"], 1, ["elderly"], 5, None, 25),
    e("hayatabad", "en",
      "A diabetic man in Hayatabad has run out of insulin and the nearest pharmacy is cut off by water.",
      ["medical"], 1, [], 4, None, 90),
    e("nowshera", "ur",
      "نوشہرہ میں پل کے قریب سڑک پانی میں بہہ گئی ہے، کئی بسیں پھنسی ہوئی ہیں اور راستہ بند ہے",
      ["road_blocked"], None, [], 2, None, 38),
    e("shabqadar", "roman_ur",
      "Shabqadar road par ek bada darakht gir gaya hai aur paani bhi hai, ambulance guzar nahi sakti",
      ["road_blocked"], None, [], 3, None, 65),
    e("charsadda", "ps",
      "زموږ کور ته اوبه ننوتلې دي، ماشومان په چت ولاړ دي، مهرباني وکړئ مرسته وکړئ",
      ["rescue_stranded"], None, ["children"], 5, None, 10),
    e("nowshera", "roman_ur",
      "Nowshera mein ek bus mein 15 musafir phanse hue hain, paani bus ke darwaze tak aa gaya hai",
      ["rescue_stranded"], 15, [], 5, None, 48),
    e("hayatabad", "en",
      "Our street in Hayatabad has had no drinking water since the flood. Can someone send bottled water? About 10 families.",
      ["food_water"], None, [], 3, None, 130),
    e("pabbi", "roman_ur",
      "Pabbi mein hamari chhat gir gayi hai, 4 log bina chhat ke hain, bacha bukhaar mein hai",
      ["shelter", "medical"], 4, ["children"], 4, None, 100),
    e("charsadda", "ur",
      "چارسدہ میں ایک زخمی شخص کو فوری طبی امداد چاہیے، اس کی ٹانگ زخمی ہے اور پانی کی وجہ سے ہسپتال نہیں پہنچ سکتے",
      ["medical"], 1, ["injured"], 4, None, 72),
    # Near group 5 on purpose: a DIFFERENT problem the duplicate finder must not merge
    e("warsak_road", "en",
      "Elderly couple alone in a ground-floor house near Warsak Road, water is waist-high. They cannot walk. Please send help.",
      ["rescue_stranded"], 2, ["elderly"], 5, None, 52),
    e("nowshera", "roman_ur",
      "Nowshera mein chhote bachon ke liye doodh aur dawa chahiye, 6 bache hain, bahar nikalna mushkil hai",
      ["food_water"], 6, ["children"], 3, None, 160),
    # Vague reports: should be flagged for human check
    e("chamkani", "en",
      "Please help, flood everywhere",
      ["other"], None, [], 2, None, 20),
    e("hayatabad", "roman_ur",
      "Sab kuch khatam ho gaya hai, kisi ko bhejo",
      ["other"], None, [], 2, None, 140),
    e("charsadda", "en",
      "A mosque in Charsadda is hosting 30 flood-affected people but has no blankets or mattresses.",
      ["shelter"], 30, ["children", "elderly"], 3, None, 110),
    e("hayatabad", "ur",
      "حیات آباد میں نالے کا پانی سڑک پر آ گیا ہے، گاڑیاں نہیں گزر سکتیں",
      ["road_blocked"], None, [], 2, None, 85),
    e("chamkani", "roman_ur",
      "Chamkani mein ek wheelchair wale shakhs ka ghar paani mein hai, woh khud bahar nahi aa sakta",
      ["rescue_stranded"], 1, ["disabled"], 4, None, 35),
]


def build_items():
    rng = random.Random(42)  # fixed seed, so every run gives the same file
    base = datetime(2026, 12, 20, 6, 0, 0, tzinfo=timezone.utc)
    group_centres = {}
    items = []

    for r in sorted(REPORTS, key=lambda x: x["minute"]):
        lat0, lng0 = AREAS[r["area"]]
        if r["group"]:
            # reports of the same problem are only a few metres apart
            if r["group"] not in group_centres:
                group_centres[r["group"]] = (
                    lat0 + rng.uniform(-0.004, 0.004),
                    lng0 + rng.uniform(-0.004, 0.004),
                )
            clat, clng = group_centres[r["group"]]
            lat = clat + rng.uniform(-0.0003, 0.0003)
            lng = clng + rng.uniform(-0.0003, 0.0003)
        else:
            lat = lat0 + rng.uniform(-0.006, 0.006)
            lng = lng0 + rng.uniform(-0.006, 0.006)

        created = (base + timedelta(minutes=r["minute"])).strftime("%Y-%m-%dT%H:%M:%SZ")
        item = {
            "report": {
                "id": str(uuid.uuid5(NAMESPACE, "report:" + r["text"])),
                "module": "emergency",
                "reporter_id": str(uuid.uuid5(NAMESPACE, "reporter:" + r["text"])),
                "text": r["text"],
                "voice_url": None,
                "photo_urls": [],
                "lat": round(lat, 5),
                "lng": round(lng, 5),
                "language": r["language"],
                "emergency": {
                    "people_count": r["people"],
                    "needs": r["needs"],
                    "vulnerable": r["vulnerable"],
                },
                "created_at": created,
            },
            "expected": {
                "category": r["needs"][0],
                "severity": r["severity"],
                "duplicate_group": r["group"],
                "people_count": r["people"],
                "needs": r["needs"],
            },
        }
        items.append(item)
    return items


def validate(items):
    """Check every item against the contract's allowed values."""
    assert len(items) == 35, f"expected 35 reports, got {len(items)}"
    ids = [i["report"]["id"] for i in items]
    assert len(set(ids)) == len(ids), "duplicate report ids"
    for i in items:
        rep, exp = i["report"], i["expected"]
        assert rep["language"] in LANGUAGES, rep["language"]
        assert set(rep["emergency"]["needs"]) <= NEEDS, rep["emergency"]["needs"]
        assert set(rep["emergency"]["vulnerable"]) <= VULNERABLE
        assert exp["category"] in NEEDS
        assert 1 <= exp["severity"] <= 5
        pc = rep["emergency"]["people_count"]
        assert pc is None or isinstance(pc, int)
    groups = Counter(i["expected"]["duplicate_group"] for i in items if i["expected"]["duplicate_group"])
    assert all(n >= 2 for n in groups.values()), "a duplicate group has only one report"
    return groups


def main():
    items = build_items()
    groups = validate(items)
    OUTPUT.parent.mkdir(parents=True, exist_ok=True)
    OUTPUT.write_text(json.dumps(items, ensure_ascii=False, indent=2), encoding="utf-8")

    cats = Counter(i["expected"]["category"] for i in items)
    langs = Counter(i["report"]["language"] for i in items)
    in_groups = sum(groups.values())
    print(f"Saved {len(items)} reports to {OUTPUT}")
    print(f"Duplicate groups: {len(groups)} ({in_groups} reports), singles: {len(items) - in_groups}")
    print("Categories:", dict(cats))
    print("Languages:", dict(langs))


if __name__ == "__main__":
    main()