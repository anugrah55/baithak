"""Takes names and contact details out of what people said, on this computer."""

import re
from collections.abc import Sequence

CONTACT = re.compile(r"[\w.+-]*@[\w.-]+")  # emails, UPI ids and handles
# Ten digits or more, unless a currency sign shows that it is a price range.
PHONE = re.compile(r"((?:₹|\brs\.?|\binr)\s*)?\+?\d(?:[\s().-]{0,2}\d){9,14}(?!\d)", re.IGNORECASE)


def without_personal_details(text: str, names: Sequence[str]) -> str:
    text = CONTACT.sub("[contact]", text)
    text = PHONE.sub(lambda found: found[0] if found[1] else "[phone]", text)
    for name in sorted(names, key=len, reverse=True):
        text = re.sub(rf"(?<!\w){re.escape(name)}(?!\w)", "[name]", text, flags=re.IGNORECASE)
    return " ".join(text.split())
