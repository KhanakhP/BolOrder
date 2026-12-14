"""Money formatting shared by messages, the owner alerts and the dashboard."""


def money(x: float) -> str:
    """Rupees with paise kept exactly: 844.8 -> '844.8', 21409.25 -> '21409.25',
    1000000 -> '1000000'. (Python's :g keeps only 6 digits: 21409.25 -> '21409.2',
    1000000 -> '1e+06'.)"""
    return f"{round(float(x), 2):.2f}".rstrip("0").rstrip(".")


def rupees_spoken(total: float, paise_word: str, rupee_word: str) -> str:
    """5824.8 -> '5824 rupee_word 80 paise_word': a decimal point is easy to mishear."""
    paise = round(round(float(total), 2) * 100)
    r, p = divmod(paise, 100)
    return f"{r} {rupee_word}" + (f" {p} {paise_word}" if p else "")


def spoken_read_back(language: str, items: int, total: float) -> str:
    """What the voice reply says for a read-back. Text-to-speech of the whole list took
    about 7 s on 2 CPU cores, and a list is easier to check by reading, so the voice says
    only how many items and the total and points to the text for the rest."""
    if language.startswith("hi"):
        verb = "है" if items == 1 else "हैं"
        return (f"आपके ऑर्डर में {items} आइटम {verb}, कुल {rupees_spoken(total, 'पैसे', 'रुपये')}। "
                "पूरी लिस्ट मैसेज में है, देखकर कन्फर्म दबाइए।")
    if language.startswith("gu"):
        return (f"તમારા ઓર્ડરમાં {items} આઇટમ છે, કુલ {rupees_spoken(total, 'પૈસા', 'રૂપિયા')}. "
                "આખી યાદી મેસેજમાં છે, જોઈને કન્ફર્મ દબાવો.")
    noun = "item" if items == 1 else "items"
    return (f"Your order has {items} {noun}, total {rupees_spoken(total, 'paise', 'rupees')}. "
            "The full list is in the message; please check it and press Confirm.")
