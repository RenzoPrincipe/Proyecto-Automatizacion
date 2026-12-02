import re
import unicodedata


def norm(text: str) -> str:
    """minúsculas sin tildes, para reglas y regex."""
    t = unicodedata.normalize("NFD", text or "").encode("ascii", "ignore").decode()
    return re.sub(r"\s+", " ", t.lower()).strip()
