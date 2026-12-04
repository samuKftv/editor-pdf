"""Firma digital con certificado (PKCS#12 .pfx/.p12) mediante pyHanko, y certificados autofirmados."""
from __future__ import annotations

import datetime as _dt
import io
import logging
import os
import warnings

import pymupdf as fitz

warnings.filterwarnings("ignore", message=".*DSA.*")
for _name in ("pyhanko", "pyhanko_certvalidator", "pyhanko.sign", "pyhanko.sign.validation"):
    logging.getLogger(_name).setLevel(logging.CRITICAL)


class SignError(Exception):
    pass


def create_self_signed(path: str, password: str, common_name: str, email: str = "", organization: str = "",
                       country: str = "ES", years: int = 5):
    """Crea un certificado personal autofirmado en formato .pfx."""
    from cryptography import x509
    from cryptography.hazmat.primitives import hashes, serialization
    from cryptography.hazmat.primitives.asymmetric import rsa
    from cryptography.hazmat.primitives.serialization import pkcs12
    from cryptography.x509.oid import ExtendedKeyUsageOID, NameOID

    key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    attrs = [x509.NameAttribute(NameOID.COMMON_NAME, common_name)]
    if organization:
        attrs.append(x509.NameAttribute(NameOID.ORGANIZATION_NAME, organization))
    if country and len(country) == 2:
        attrs.append(x509.NameAttribute(NameOID.COUNTRY_NAME, country.upper()))
    if email:
        attrs.append(x509.NameAttribute(NameOID.EMAIL_ADDRESS, email))
    name = x509.Name(attrs)
    now = _dt.datetime.now(_dt.timezone.utc)
    builder = (
        x509.CertificateBuilder()
        .subject_name(name)
        .issuer_name(name)
        .public_key(key.public_key())
        .serial_number(x509.random_serial_number())
        .not_valid_before(now - _dt.timedelta(minutes=5))
        .not_valid_after(now + _dt.timedelta(days=365 * years))
        .add_extension(x509.BasicConstraints(ca=False, path_length=None), critical=True)
        .add_extension(x509.KeyUsage(digital_signature=True, content_commitment=True, key_encipherment=False,
                                     data_encipherment=False, key_agreement=False, key_cert_sign=False,
                                     crl_sign=False, encipher_only=False, decipher_only=False), critical=True)
        .add_extension(x509.ExtendedKeyUsage([ExtendedKeyUsageOID.EMAIL_PROTECTION,
                                              x509.ObjectIdentifier("1.3.6.1.4.1.311.10.3.12")]), critical=False)
    )
    if email:
        builder = builder.add_extension(x509.SubjectAlternativeName([x509.RFC822Name(email)]), critical=False)
    cert = builder.sign(key, hashes.SHA256())
    enc = serialization.BestAvailableEncryption(password.encode("utf-8")) if password else serialization.NoEncryption()
    data = pkcs12.serialize_key_and_certificates(common_name.encode("utf-8"), key, cert, None, enc)
    with open(path, "wb") as fh:
        fh.write(data)
    return path


def certificate_info(pfx_path: str, password: str) -> dict:
    from cryptography.hazmat.primitives.serialization import pkcs12
    from cryptography.x509.oid import NameOID

    with open(pfx_path, "rb") as fh:
        data = fh.read()
    try:
        key, cert, _extra = pkcs12.load_key_and_certificates(data, password.encode("utf-8") if password else None)
    except ValueError as exc:
        raise SignError("La contraseña del certificado no es correcta o el archivo no es válido.") from exc
    if cert is None or key is None:
        raise SignError("El archivo no contiene un certificado con clave privada.")

    def _get(n, oid):
        try:
            return n.get_attributes_for_oid(oid)[0].value
        except (IndexError, Exception):  # noqa: BLE001
            return ""

    subj = cert.subject
    return {
        "name": _get(subj, NameOID.COMMON_NAME) or subj.rfc4514_string(),
        "issuer": _get(cert.issuer, NameOID.COMMON_NAME) or cert.issuer.rfc4514_string(),
        "org": _get(subj, NameOID.ORGANIZATION_NAME),
        "valid_from": cert.not_valid_before_utc,
        "valid_to": cert.not_valid_after_utc,
        "self_signed": cert.subject == cert.issuer,
        "serial": format(cert.serial_number, "X"),
    }


def _pdf_box(page: fitz.Page, rect: fitz.Rect) -> tuple[float, float, float, float]:
    """Rect de PyMuPDF (sin rotar, origen arriba) -> caja PDF (origen abajo-izquierda)."""
    r = fitz.Rect(rect) * ~page.transformation_matrix
    r.normalize()
    return (r.x0, r.y0, r.x1, r.y1)


def sign_pdf(pdf_bytes: bytes, out_path: str, pfx_path: str, password: str, *, page_index: int = 0,
             rect: fitz.Rect | None = None, reason: str = "", location: str = "", contact: str = "",
             field_name: str | None = None, image_png: bytes | None = None, show_text: bool = True,
             doc_password: str | None = None, existing_field: str | None = None) -> str:
    """Firma ``pdf_bytes`` y escribe el resultado en ``out_path``. ``rect`` None = firma invisible."""
    from pyhanko.pdf_utils import text as ph_text
    from pyhanko.pdf_utils.incremental_writer import IncrementalPdfFileWriter
    from pyhanko.pdf_utils.layout import SimpleBoxLayoutRule, AxisAlignment, Margins
    from pyhanko.sign import fields, signers
    from pyhanko.stamp import TextStampStyle

    try:
        signer = signers.SimpleSigner.load_pkcs12(pfx_path, passphrase=password.encode("utf-8") if password else None)
    except Exception as exc:  # noqa: BLE001
        raise SignError("No se pudo abrir el certificado. Revisa la contraseña.") from exc
    if signer is None:
        raise SignError("No se pudo abrir el certificado. Revisa la contraseña.")

    doc = fitz.open(stream=pdf_bytes, filetype="pdf")
    if doc.needs_pass:
        doc.authenticate(doc_password or "")
    existing = set()
    for pg in doc:
        for w in pg.widgets() or []:
            if w.field_name:
                existing.add(w.field_name)
    if existing_field:
        field_name = existing_field
    else:
        base = field_name or "Firma"
        field_name = base
        k = 1
        while field_name in existing:
            k += 1
            field_name = f"{base}{k}"
    box = None
    text_left_margin = 0.0
    if rect is not None and not existing_field:
        page = doc.load_page(page_index)
        box = _pdf_box(page, rect)
        if image_png:
            # la imagen de la firma manuscrita se coloca en la página, bajo el sello de texto
            r = fitz.Rect(rect)
            img_rect = fitz.Rect(r.x0, r.y0, r.x0 + r.width * (0.45 if show_text else 1.0), r.y1)
            rot = page.rotation
            if rot:
                page.set_rotation(0)
            page.insert_image(img_rect, stream=image_png, keep_proportion=True)
            if rot:
                page.set_rotation(rot)
            pdf_bytes = doc.tobytes(garbage=0, deflate=True)
            if show_text:
                text_left_margin = r.width * 0.47
    doc.close()

    w = IncrementalPdfFileWriter(io.BytesIO(pdf_bytes), strict=False)
    if doc_password:
        try:
            w.encrypt(doc_password)
        except Exception:  # noqa: BLE001
            pass
    if not existing_field:
        fields.append_signature_field(
            w, fields.SigFieldSpec(sig_field_name=field_name, on_page=page_index, box=box)
        )
    signer_name = ""
    try:
        signer_name = signer.signing_cert.subject.native.get("common_name", "") or ""
    except Exception:  # noqa: BLE001
        pass
    meta = signers.PdfSignatureMetadata(
        field_name=field_name, reason=reason or None, location=location or None,
        contact_info=contact or None, name=signer_name or None, md_algorithm="sha256",
    )
    style = None
    if box is not None or existing_field:
        lines = []
        if show_text:
            lines.append("Firmado digitalmente por:")
            lines.append("%(signer)s")
            lines.append("Fecha: %(ts)s")
            if reason:
                lines.append(f"Motivo: {reason}")
            if location:
                lines.append(f"Lugar: {location}")
        # tamaño de letra para que el texto quepa (la fuente por defecto es monoespaciada, 0,6 em)
        bw = (box[2] - box[0]) if box else 200
        bh = (box[3] - box[1]) if box else 60
        avail_w = max(bw - text_left_margin - 6, 30)
        sample = [ln.replace("%(signer)s", signer_name or "X" * 20).replace("%(ts)s", "00/00/0000 00:00")
                  for ln in lines] or [" "]
        longest = max(len(ln) for ln in sample)
        size = min(9.0, avail_w / (0.6 * max(longest, 1)), (bh - 6) / (1.25 * max(len(sample), 1)))
        size = max(4, int(size))
        tb_kwargs = dict(font_size=size, leading=int(round(size * 1.25)))
        kwargs = dict(
            stamp_text="\n".join(lines) if lines else " ",
            timestamp_format="%d/%m/%Y %H:%M",
            border_width=0,
            text_box_style=ph_text.TextBoxStyle(**tb_kwargs),
        )
        if text_left_margin:
            kwargs["inner_content_layout"] = SimpleBoxLayoutRule(
                x_align=AxisAlignment.ALIGN_MIN, y_align=AxisAlignment.ALIGN_MID,
                margins=Margins(left=int(text_left_margin), right=2, top=2, bottom=2))
        style = TextStampStyle(**kwargs)
    pdf_signer = signers.PdfSigner(meta, signer=signer, stamp_style=style)
    tmp_out = out_path + ".tmp"
    try:
        with open(tmp_out, "wb") as fh:
            pdf_signer.sign_pdf(w, output=fh)
        os.replace(tmp_out, out_path)
    except Exception as exc:  # noqa: BLE001
        try:
            os.remove(tmp_out)
        except OSError:
            pass
        raise SignError(f"No se pudo firmar el documento:\n{exc}") from exc
    return out_path


def verify_signatures(pdf_bytes: bytes) -> list[dict]:
    """Comprueba integridad de las firmas del documento."""
    from pyhanko.pdf_utils.reader import PdfFileReader
    from pyhanko.sign.validation import validate_pdf_signature
    from pyhanko_certvalidator import ValidationContext

    results = []
    try:
        reader = PdfFileReader(io.BytesIO(pdf_bytes), strict=False)
    except Exception as exc:  # noqa: BLE001
        raise SignError(f"No se pudo leer el documento: {exc}") from exc
    for sig in reader.embedded_signatures:
        entry = {"field": sig.field_name, "signer": "", "time": "", "intact": False, "valid": False,
                 "trusted": False, "covers_all": False, "summary": "", "reason": ""}
        try:
            cert = sig.signer_cert
            entry["signer"] = cert.subject.native.get("common_name", "") or cert.subject.human_friendly
        except Exception:  # noqa: BLE001
            pass
        try:
            st = sig.self_reported_timestamp
            if st:
                entry["time"] = st.astimezone().strftime("%d/%m/%Y %H:%M:%S")
        except Exception:  # noqa: BLE001
            pass
        try:
            sd = sig.sig_object
            entry["reason"] = str(sd.get("/Reason", "")) if sd else ""
        except Exception:  # noqa: BLE001
            pass
        try:
            status = validate_pdf_signature(sig, ValidationContext(allow_fetching=False))
            entry["intact"] = bool(status.intact)
            entry["valid"] = bool(status.valid)
            entry["trusted"] = bool(status.trusted)
            cov = str(getattr(status, "coverage", ""))
            entry["covers_all"] = "ENTIRE_FILE" in cov or "ENTIRE_REVISION" in cov
            entry["modified_after"] = "ENTIRE_REVISION" in cov and "ENTIRE_FILE" not in cov
        except Exception as exc:  # noqa: BLE001
            entry["summary"] = str(exc)
        if not entry["summary"]:
            if not entry["intact"]:
                entry["summary"] = "El documento se ha modificado después de firmarse: la firma NO es válida."
            elif entry["trusted"]:
                entry["summary"] = "Firma válida y de confianza."
            elif entry["valid"] or entry["intact"]:
                entry["summary"] = ("Documento íntegro desde la firma. El certificado no está en una lista de "
                                    "confianza (normal en certificados autofirmados).")
        results.append(entry)
    return results
