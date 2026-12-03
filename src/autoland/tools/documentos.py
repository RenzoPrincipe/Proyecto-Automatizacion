"""mcp-documentos: documentos REALES del cliente (INT-04).

El cliente sube sus archivos desde el chat (clip 📎 → `POST /api/documentos/{thread_id}`); quedan en
`data/runtime/documentos/<conversación>/` y el chat los adjunta nombrándolos («Adjunto dni_ana.pdf»). A5 extrae el texto:
  .pdf            texto del PDF con pypdf (PDF escaneado sin texto → OCR de sus imágenes si hay Tesseract)
  .jpg/.jpeg/.png OCR con Tesseract (instalación manual; sin él, el documento pasa al analista por HITL)
  .txt            texto plano
Los ejemplos de `data/sample_docs` solo se usan con DOCUMENTOS_EJEMPLO=1 (pruebas automáticas y batería).
"""
from __future__ import annotations

import re
import shutil
from pathlib import Path

from autoland.config import ROOT, env, settings

DOCS_DIR = ROOT / "data" / "sample_docs"
EXTENSIONES = {".pdf", ".jpg", ".jpeg", ".png", ".txt"}
MAX_BYTES = 5 * 1024 * 1024
PATRON = re.compile(r"\b[\w\-]+\.(?:txt|pdf|jpg|jpeg|png)\b", re.IGNORECASE)


class DocumentoInvalido(ValueError):
    pass


class DocumentoIlegible(RuntimeError):
    """No se pudo extraer texto (imagen sin OCR instalado, PDF vacío): lo corrige el analista (HITL)."""


def ejemplos_habilitados() -> bool:
    return env("DOCUMENTOS_EJEMPLO", "0") == "1"


def _carpeta(thread_id: str) -> Path:
    seguro = re.sub(r"[^\w\-]", "_", thread_id or "sin_hilo")[:64]
    return settings.runtime_dir / "documentos" / seguro


def nombre_seguro(nombre: str) -> str:
    base = Path(nombre or "").name
    stem, ext = Path(base).stem, Path(base).suffix.lower()
    stem = re.sub(r"[^\w\-]", "_", stem)[:60].strip("_") or "documento"
    return f"{stem}{ext}"


def guardar(thread_id: str, nombre: str, contenido: bytes) -> str:
    """Guarda un archivo subido por el cliente y devuelve el nombre con que se adjunta. DocumentoInvalido si no aplica."""
    nombre = nombre_seguro(nombre)
    if Path(nombre).suffix not in EXTENSIONES:
        raise DocumentoInvalido("Formato no admitido: sube un PDF o una imagen (JPG o PNG).")
    if not contenido:
        raise DocumentoInvalido("El archivo está vacío.")
    if len(contenido) > MAX_BYTES:
        raise DocumentoInvalido("El archivo supera los 5 MB.")
    carpeta = _carpeta(thread_id)
    carpeta.mkdir(parents=True, exist_ok=True)
    (carpeta / nombre).write_bytes(contenido)
    return nombre


def mencionados(texto: str) -> list[str]:
    return list(dict.fromkeys(m.group(0) for m in PATRON.finditer(texto or "")))


def ruta(nombre: str, thread_id: str | None = None) -> Path:
    if thread_id:
        p = _carpeta(thread_id) / nombre_seguro(nombre)
        if p.exists():
            return p
    if ejemplos_habilitados() and (DOCS_DIR / nombre).exists():
        return DOCS_DIR / nombre
    raise FileNotFoundError(f"No encontré el documento {nombre}: súbelo con el clip 📎")


def tesseract_disponible() -> bool:
    try:
        import pytesseract

        if env("TESSERACT_CMD"):
            pytesseract.pytesseract.tesseract_cmd = env("TESSERACT_CMD")
        elif not shutil.which("tesseract") and Path(r"C:\Program Files\Tesseract-OCR\tesseract.exe").exists():
            pytesseract.pytesseract.tesseract_cmd = r"C:\Program Files\Tesseract-OCR\tesseract.exe"
        pytesseract.get_tesseract_version()
        return True
    except Exception:
        return False


def _ocr(imagen) -> str:
    import pytesseract

    if not tesseract_disponible():
        raise DocumentoIlegible("La imagen necesita OCR y Tesseract no está instalado: la revisa el analista.")
    idiomas = "spa" if "spa" in pytesseract.get_languages(config="") else "eng"
    return pytesseract.image_to_string(imagen, lang=idiomas)


def leer(nombre: str, thread_id: str | None = None) -> str:
    """Texto del documento (PDF, imagen u .txt)."""
    p = ruta(nombre, thread_id)
    ext = p.suffix.lower()
    if ext == ".txt":
        return p.read_text(encoding="utf-8", errors="replace")
    if ext == ".pdf":
        from pypdf import PdfReader

        lector = PdfReader(str(p))
        texto = "\n".join((pag.extract_text() or "") for pag in lector.pages).strip()
        if len(texto) >= 20:
            return texto
        imagenes = [img.image for pag in lector.pages for img in pag.images]  # PDF escaneado
        if not imagenes:
            raise DocumentoIlegible("El PDF no tiene texto legible.")
        return "\n".join(_ocr(i) for i in imagenes)
    from PIL import Image

    with Image.open(p) as img:
        return _ocr(img)


def disponibles(thread_id: str | None = None) -> list[str]:
    subidos = sorted(f.name for f in _carpeta(thread_id).glob("*")) if thread_id and _carpeta(thread_id).exists() else []
    ejemplos = sorted(p.name for p in DOCS_DIR.glob("*.txt")) if ejemplos_habilitados() else []
    return subidos + ejemplos


def tipo_documento(texto: str) -> str:
    t = texto.lower()
    # sustento de ingresos (se valida como «boleta»): boleta, recibo por honorarios o declaración anual (C2)
    if any(k in t for k in ("boleta", "remuneraci", "ingreso bruto", "neto", "honorarios", "renta anual",
                            "renta neta", "declaracion jurada anual", "declaración jurada anual")):
        return "boleta"
    if "dni" in t or "documento nacional" in t or "extranjer" in t:  # DNI o carné de extranjería (C1)
        return "dni"
    return "desconocido"


ESQUEMAS = {"dni": ["dni", "nombres", "apellidos"], "boleta": ["dni", "ingreso_neto"]}


def validar_esquema(campos: dict) -> list[str]:
    """Devuelve los campos obligatorios que faltan según el tipo."""
    req = ESQUEMAS.get(campos.get("tipo", ""), [])
    return [c for c in req if not campos.get(c)]


def extraccion_disponible() -> tuple[bool, str]:
    """(listo, detalle) para produccion.verificar(): PDF siempre; imágenes solo con Tesseract."""
    try:
        import pypdf  # noqa: F401
    except ImportError:
        return False, "falta pypdf (pip install pypdf)"
    if tesseract_disponible():
        return True, "PDF (pypdf) e imágenes (Tesseract OCR)"
    return True, "PDF (pypdf); imágenes al analista (Tesseract no instalado)"
