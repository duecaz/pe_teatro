"""Normalizar textos para comparar: sin tildes, minúsculas, guiones."""
import re
import unicodedata


def clave(texto: str) -> str:
    t = unicodedata.normalize("NFD", texto or "").encode("ascii", "ignore").decode().lower()
    return re.sub(r"[^a-z0-9]+", "-", t).strip("-")
