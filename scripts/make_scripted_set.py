"""Write the scripted test set: order messages with labels, one JSON per note.

Each label follows eval label format (bolorder/labels.py). The messages are written the
way shop owners talk; they double as the script for recording real voice notes. Once you
record a note, copy its JSON into eval/labels/ and fill speaker, noise and audio.

Expected outcomes come from the shop data, not from running the system:
- quantity or unit not said -> clarify (missing_qty)
- product not pinned down (size, brand or variant missing) -> clarify (ambiguous_sku)
- stock below the order -> clarify (short_stock)
- order above available credit, or above 3x the shop's average order -> owner_approval
- otherwise -> confirm (read-back)
scripts/check_scripted_set.py re-checks the stock and credit assumptions from the CSVs.

    python scripts/make_scripted_set.py            # writes eval/scripted/*.json
"""

from __future__ import annotations

import json
from pathlib import Path

OUT = Path(__file__).resolve().parents[1] / "eval" / "scripted"


def L(sku: str, qty: float, unit: str, mention: str | None = None) -> dict:
    d = {"sku": sku, "qty": qty, "unit": unit}
    if mention:
        d["mention"] = mention
    return d


def confirm(*lines, hint=None):
    return {"action": "confirm", "lines": list(lines), "delivery_hint": hint}


def clarify(reason, lines=(), candidates=()):
    return {"action": "clarify", "clarify_reason": reason, "lines": list(lines),
            "candidate_skus": list(candidates)}


def owner(*lines):
    return {"action": "owner_approval", "lines": list(lines)}


def question(must=(), must_not=()):
    return {"action": "answer_question", "answer_must": list(must),
            "answer_must_not": list(must_not)}

LAST_R007 = [L("OIL-CTS-5000", 4, "unit"), L("DET-CLQ-1000", 36, "unit"),
             L("SPC-RHL-100", 96, "unit"), L("NMK-MIX-400", 36, "unit"),
             L("TEA-MSL-250", 72, "unit"), L("SOP-SDL-75", 144, "unit")]
LAST_R018 = [L("DET-CLQ-1000", 24, "unit"), L("BIS-GLU-100", 48, "unit"),
             L("NMK-DBH-40", 120, "unit"), L("NMK-MIX-200", 24, "unit"),
             L("TEA-GRN-1000", 36, "unit"), L("STP-ATA-10000", 2, "unit")]
LAST_R009 = [L("SOP-NEM-75", 144, "unit"), L("BIS-GLU-100", 96, "unit"),
             L("SPC-JER-100", 144, "unit"), L("BIS-CHC-400", 24, "unit"),
             L("NMK-ALS-40", 60, "unit"), L("SPC-GRM-500", 36, "unit")]

# (note_id, category, language, retailer, message, expected)
NOTES = [
    # clean_single
    ("vn_101", "clean_single", "hi", "R-024", "Bhaiya teen peti Nimbus Marie sau gram wala bhej do",
     confirm(L("BIS-MAR-100", 3, "case", "Nimbus Marie sau gram wala"))),
    ("vn_102", "clean_single", "en", "R-013", "Send 2 cases of Chamak liquid 1 litre",
     confirm(L("DET-CLQ-1000", 2, "case", "Chamak liquid 1 litre"))),
    ("vn_103", "clean_single", "hi", "R-009", "Rasoi Raja kitchen king sau gram, do darjan",
     confirm(L("SPC-KTK-100", 2, "dozen", "Rasoi Raja kitchen king sau gram"))),
    ("vn_104", "clean_single", "hi", "R-028", "Khet Fresh atta paanch kilo wala, das packet",
     confirm(L("STP-ATA-5000", 10, "unit", "Khet Fresh atta paanch kilo wala"))),
    ("vn_105", "clean_single", "en", "R-006", "Need 5 dozen Crispo butter biscuit 100 gram",
     confirm(L("BIS-BTR-100", 5, "dozen", "Crispo butter biscuit 100 gram"))),
    ("vn_106", "clean_single", "hi", "R-024", "Tilak sunflower oil ek litre ki ek peti",
     confirm(L("OIL-SUN-1000", 1, "case", "Tilak sunflower oil ek litre"))),
    ("vn_121", "clean_single", "hi", "R-028", "Rasoi Raja haldi 200 gram, paanch",
     clarify("missing_qty")),
    # multi_item
    ("vn_107", "multi_item", "hi", "R-024",
     "Do peti Chatpata bhujia 200 gram, ek peti moong dal 200 gram aur teen darjan Desi Swad "
     "mathri 40 gram",
     confirm(L("NMK-BHJ-200", 2, "case"), L("NMK-MNG-200", 1, "case"),
             L("NMK-MTH-40", 3, "dozen"))),
    ("vn_108", "multi_item", "en", "R-013",
     "Please send 1 case Safedi powder 1 kg, 2 cases Safedi bar 150 gram and 1 case Chamak "
     "powder 500 gram",
     confirm(L("DET-PWD-1000", 1, "case"), L("DET-BAR-150", 2, "case"),
             L("DET-CPW-500", 1, "case"))),
    ("vn_109", "multi_item", "hi", "R-028",
     "Masala Mahal haldi 100 gram do darjan, mirch 100 gram do darjan, dhaniya 100 gram ek "
     "darjan",
     confirm(L("SPC-HAL-100", 2, "dozen"), L("SPC-MRC-100", 2, "dozen"),
             L("SPC-DHN-100", 1, "dozen"))),
    ("vn_110", "multi_item", "hi", "R-009",
     "Nimbus glucose 200 gram ek peti, Nimbus coconut 100 gram ek peti, aur Crispo jeera 200 "
     "gram ek peti",
     confirm(L("BIS-GLU-200", 1, "case"), L("BIS-CNT-100", 1, "case"),
             L("BIS-JRA-200", 1, "case"))),
    ("vn_111", "multi_item", "en", "R-006",
     "Order: 10 packets Khet Fresh basmati 5 kg, 20 packets poha 500 gram, 20 packets sooji "
     "500 gram",
     confirm(L("STP-BSM-5000", 10, "unit"), L("STP-PHA-500", 20, "unit"),
             L("STP-SJI-500", 20, "unit"))),
    ("vn_112", "multi_item", "hi", "R-024",
     "Kesar Glow haldi sabun 75 gram do peti aur Neelam neem 125 gram ek peti",
     confirm(L("SOP-HLD-75", 2, "case"), L("SOP-NEM-125", 1, "case"))),
    ("vn_113", "multi_item", "hi", "R-028",
     "Desi Swad navratan 200 gram aur Chatpata aloo sev 200 gram bhej dena, aur ek peti chana "
     "dal 40 gram",
     clarify("missing_qty", [L("NMK-CHD-40", 1, "case")])),
    ("vn_114", "multi_item", "en", "R-016",
     "2 cases Suraj masala chai 250 gram and 1 case Suraj elaichi 500 gram",
     confirm(L("TEA-MSL-250", 2, "case"), L("TEA-ELC-500", 1, "case"))),
    # aliases
    ("vn_115", "aliases", "hi", "R-009", "Bhujia ke 10 wale packet, Chatpata wale, paanch ladi",
     confirm(L("NMK-BHJ-40", 5, "strip"))),
    ("vn_116", "aliases", "hi", "R-024", "Marie ke dus rupaye wale Nimbus, chaar darjan",
     confirm(L("BIS-MAR-100", 4, "dozen"))),
    # "laal packet chai" is the nickname of every Suraj Chai product (premium, elaichi,
    # masala), so the bot must ask which one. (First labelled as premium by mistake.)
    ("vn_117", "aliases", "hi", "R-028", "Suraj ki laal packet wali chai paav kilo, ek peti",
     clarify("ambiguous_sku", candidates=["TEA-PRM-250", "TEA-ELC-250", "TEA-MSL-250"])),
    ("vn_118", "aliases", "en", "R-013", "1 case of the big Chamak powder, the 4 kilo bag",
     confirm(L("DET-CPW-4000", 1, "case"))),
    ("vn_119", "aliases", "hi", "R-024", "Swarn ka 15 litre wala mungfali tel, do dabba",
     confirm(L("OIL-GNT-15000", 2, "unit"))),
    ("vn_120", "aliases", "hi", "R-009",
     "Masala Mahal ka chai masala, chhota wala 50 gram, do darjan",
     confirm(L("SPC-CMS-50", 2, "dozen"))),
    # confusable
    ("vn_122", "confusable", "hi", "R-009", "Neelam sabun do peti bhejo",
     clarify("ambiguous_sku", candidates=["SOP-NEM-75", "SOP-SDL-75", "SOP-LIM-75",
                                          "SOP-ROS-75"])),
    ("vn_123", "confusable", "en", "R-013", "2 cases Crispo marie",
     clarify("ambiguous_sku", candidates=["BIS-MRL-100", "BIS-MRL-200", "BIS-MRL-400"])),
    ("vn_124", "confusable", "hi", "R-024",
     "Desi Swad bhujia 400 gram ek peti aur Chatpata bhujia 400 gram ek peti",
     confirm(L("NMK-DBH-400", 1, "case"), L("NMK-BHJ-400", 1, "case"))),
    ("vn_125", "confusable", "hi", "R-028", "Rasoi Raja mirch 200 gram ek peti",
     confirm(L("SPC-RMR-200", 1, "case"))),
    ("vn_126", "confusable", "hi", "R-009", "Bhujia ek peti bhej do",
     clarify("ambiguous_sku", candidates=["NMK-BHJ-40", "NMK-BHJ-200", "NMK-BHJ-400",
                                          "NMK-DBH-40", "NMK-DBH-200", "NMK-DBH-400"])),
    # gujarati
    ("vn_127", "gujarati", "gu", "R-007", "Swarn rai nu tel paanch litre vadu, be peti mokli dejo",
     confirm(L("OIL-MST-5000", 2, "case"))),
    ("vn_128", "gujarati", "gu", "R-018", "Nimbus Marie so gram na tran peti mokaljo",
     confirm(L("BIS-MAR-100", 3, "case"))),
    ("vn_129", "gujarati", "gu", "R-025", "Tilak kapasiya tel 15 litre na be dabba",
     confirm(L("OIL-CTS-15000", 2, "unit"))),
    ("vn_130", "gujarati", "gu", "R-007", "સૂરજ મસાલા ચા અડધો કિલો, એક પેટી મોકલજો",
     confirm(L("TEA-MSL-500", 1, "case"))),
    ("vn_131", "gujarati", "gu", "R-018", "Pahadi gold leaf chaa 250 gram, chaar darjan",
     confirm(L("TEA-GLD-250", 4, "dozen"))),
    ("vn_132", "gujarati", "gu", "R-025",
     "Khet Fresh besan ek kilo vadu, das packet ane basmati chokha ek kilo, das packet",
     confirm(L("STP-BSN-1000", 10, "unit"), L("STP-BSM-1000", 10, "unit"))),
    ("vn_133", "gujarati", "gu", "R-029", "ચમક લિક્વિડ ૫૦૦ એમએલ બે પેટી",
     confirm(L("DET-CLQ-500", 2, "case"))),
    # mixed_language
    ("vn_134", "mixed_language", "hi-en", "R-016",
     "Hello sir, Pahadi kadak dust 1 kg wala 1 case and Pahadi green tea 100 gram 2 dozen please",
     confirm(L("TEA-KDK-1000", 1, "case"), L("TEA-GRN-100", 2, "dozen"))),
    ("vn_135", "mixed_language", "gu-en", "R-022",
     "Sir, Chatpata mixture 400 gram 1 peti ane Desi Swad mixture 200 gram 1 peti, aaje j joie",
     confirm(L("NMK-MIX-400", 1, "case"), L("NMK-DMX-200", 1, "case"), hint="today")),
    ("vn_136", "mixed_language", "hi", "R-024",
     "भैया, रसोई राजा धनिया पाउडर 100 ग्राम दो पेटी और रसोई राजा हल्दी 100 ग्राम एक पेटी",
     confirm(L("SPC-RDN-100", 2, "case"), L("SPC-RHL-100", 1, "case"))),
    ("vn_137", "mixed_language", "hi-en", "R-013",
     "Bhai urgent hai, 3 cases Safedi bar 250 gram aur 1 case Swarn groundnut oil 5 litre",
     confirm(L("DET-BAR-250", 3, "case"), L("OIL-GNT-5000", 1, "case"))),
    ("vn_138", "mixed_language", "hi-en", "R-006", "Glucose biscuit Nimbus wala 400 gram, 2 cases",
     confirm(L("BIS-GLU-400", 2, "case"))),
    # correction
    ("vn_139", "correction", "hi", "R-024",
     "Teen peti Nimbus Marie sau gram... nahi nahi, do peti hi bhejna",
     confirm(L("BIS-MAR-100", 2, "case"))),
    ("vn_140", "correction", "hi", "R-009",
     "Masala Mahal jeera powder 100 gram ek peti, aur garam masala 200 gram, arre nahi, garam "
     "masala rehne do, sirf jeera",
     confirm(L("SPC-JER-100", 1, "case"))),
    ("vn_141", "correction", "en", "R-013",
     "2 cases Crispo chocolate 200 gram, sorry I mean 400 gram",
     confirm(L("BIS-CHC-400", 2, "case"))),
    ("vn_142", "correction", "gu", "R-018", "Nimbus cream orange 200 gram ek peti, na na, be peti",
     confirm(L("BIS-CRO-200", 2, "case"))),
    # reorder
    ("vn_143", "reorder", "hi", "R-007", "Pichli baar jaisa hi order bhej do", confirm(*LAST_R007)),
    ("vn_144", "reorder", "gu", "R-018", "Gaya vakhat jevu j order mokli do", confirm(*LAST_R018)),
    ("vn_145", "reorder", "hi-en", "R-009",
     "Same as last week, plus ek peti Crispo butter 200 gram extra",
     confirm(*LAST_R009, L("BIS-BTR-200", 1, "case"))),
    # short_stock
    ("vn_146", "short_stock", "hi", "R-024", "Pahadi green tea aadha kilo ek peti",
     clarify("short_stock", [L("TEA-GRN-500", 1, "case")])),
    ("vn_147", "short_stock", "en", "R-013", "1 case Swarn groundnut oil 1 litre",
     clarify("short_stock", [L("OIL-GNT-1000", 1, "case")])),
    ("vn_148", "short_stock", "hi", "R-028",
     "Masala Mahal garam masala 100 gram ek peti aur haldi 50 gram ek peti",
     clarify("short_stock", [L("SPC-GRM-100", 1, "case"), L("SPC-HAL-50", 1, "case")])),
    ("vn_154", "short_stock", "hi", "R-024", "Last time wala order repeat kar do",
     clarify("short_stock", [L("OIL-CTS-15000", 1, "unit"), L("BIS-CRO-400", 12, "unit"),
                             L("SOP-ALO-125", 144, "unit"), L("BIS-MAR-100", 144, "unit"),
                             L("DET-BAR-250", 72, "unit"), L("STP-PHA-500", 60, "unit"),
                             L("TEA-GRN-250", 24, "unit")])),
    # over_credit and large orders
    ("vn_149", "over_credit", "hi", "R-001", "Suraj premium kadak ek kilo wala, chaar peti",
     owner(L("TEA-PRM-1000", 4, "case"))),
    ("vn_150", "over_credit", "gu", "R-002", "Pahadi kadak 500 gram ek peti mokli do",
     owner(L("TEA-KDK-500", 1, "case"))),
    ("vn_151", "over_credit", "gu", "R-018",
     "Swarn groundnut oil 15 litre wala aath dabba aur Tilak cottonseed 15 litre das dabba",
     owner(L("OIL-GNT-15000", 8, "unit"), L("OIL-CTS-15000", 10, "unit"))),
    # question
    # R-024 is tier C; SCH-01 (buy 10 get 1) is for tiers A and B only
    ("vn_152", "question", "hi", "R-024",
     "Suraj premium aadha kilo pe abhi koi scheme chal rahi hai kya?",
     question(must=["नहीं|nahi|nahin|no scheme|no active|not "],
              must_not=["10 पर 1|10 खरीद|buy 10|10 kharid|10 lene"])),
    # R-007 is tier B; SCH-02 gives 3% off every soap
    ("vn_153", "question", "gu", "R-007", "Haldi sabun par koi offer chhe?",
     question(must=["3%|3 %|૩%|३%|3 ટકા|3 टका|3 percent"])),
]


# Added 2026-12-10 to check answers, not only that a question was answered.
NOTES += [
    # SCH-03: Nimbus Marie 100 g, buy 48 get 4 free, all tiers
    ("vn_155", "question", "hi", "R-024", "Nimbus Marie sau gram pe koi scheme hai kya?",
     question(must=["48|४८", "free|फ्री|मुफ्त|मुफ़्त|muft"])),
    # SCH-05 on 15 L groundnut oil ended on 2026-11-09
    ("vn_156", "question", "en", "R-013",
     "Is there any discount on Swarn 15 litre groundnut oil right now?",
     question(must=["no |not |isn't|there is no|no active|no current|expired|ended"],
              # not "5% off": it also matches "the 5% offer has ended"
              must_not=["you get 5|5% off on|5% discount on|currently 5%|is 5% off"])),
    # SCH-06: Safedi powder 1 kg, buy 12 get 1, all tiers
    ("vn_157", "question", "gu", "R-007", "Safedi powder ek kilo par koi scheme chhe?",
     question(must=["12|૧૨|१२"])),
]


def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    for i, (nid, cat, lang, rid, text, exp) in enumerate(NOTES):
        exp = {k: v for k, v in exp.items() if v not in (None, [], ())}
        label = {"note_id": nid, "audio": f"audio/{nid}.ogg", "speaker": "unrecorded",
                 "language": lang, "noise": "quiet", "category": cat,
                 "split": "test" if i % 3 == 2 else "dev", "retailer_id": rid,
                 "reference_transcript": text, "expected": exp}
        (OUT / f"{nid}.json").write_text(json.dumps(label, ensure_ascii=False, indent=2) + "\n",
                                         encoding="utf-8")
    print(f"wrote {len(NOTES)} labels to {OUT}")


if __name__ == "__main__":
    main()
