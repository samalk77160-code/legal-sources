"""Public fallback for servers that omit intermediate certificates.

Fetches the missing intermediate via the leaf certificate's Authority
Information Access (AIA) URL and returns a CA bundle path that includes it.
Requires the ``cryptography`` package; without it ``ca_bundle_for`` returns
None and callers re-raise the original SSL error.
"""

from __future__ import annotations

import logging
import os
import socket
import ssl
import tempfile
from typing import Optional
from urllib.parse import urlparse

logger = logging.getLogger("legal-data-hunter")
_cache: dict[str, Optional[str]] = {}


def is_missing_issuer_error(exc: BaseException) -> bool:
    msg = str(exc).lower()
    return "unable to get local issuer certificate" in msg or "unable to verify the first certificate" in msg


def ca_bundle_for(url: str) -> Optional[str]:
    host = urlparse(url).hostname
    if not host:
        return None
    if host in _cache:
        return _cache[host]
    _cache[host] = bundle = _build_bundle(host, urlparse(url).port or 443)
    return bundle


def _build_bundle(host: str, port: int) -> Optional[str]:
    try:
        import certifi
        import requests
        from cryptography import x509
        from cryptography.hazmat.primitives.serialization import Encoding
        from cryptography.x509.oid import AuthorityInformationAccessOID, ExtensionOID

        ctx = ssl.create_default_context()
        ctx.check_hostname = False
        ctx.verify_mode = ssl.CERT_NONE
        with socket.create_connection((host, port), timeout=15) as sock:
            with ctx.wrap_socket(sock, server_hostname=host) as tls:
                der = tls.getpeercert(binary_form=True)
        cert = x509.load_der_x509_certificate(der)
        aia = cert.extensions.get_extension_for_oid(ExtensionOID.AUTHORITY_INFORMATION_ACCESS).value
        pems = []
        for desc in aia:
            if desc.access_method != AuthorityInformationAccessOID.CA_ISSUERS:
                continue
            data = requests.get(desc.access_location.value, timeout=15).content
            try:
                issuer = x509.load_der_x509_certificate(data)
            except ValueError:
                issuer = x509.load_pem_x509_certificate(data)
            pems.append(issuer.public_bytes(Encoding.PEM).decode())
        if not pems:
            return None
        with open(certifi.where(), encoding="utf-8") as f:
            base = f.read()
        fd, path = tempfile.mkstemp(prefix=f"aia-{host}-", suffix=".pem")
        with os.fdopen(fd, "w", encoding="utf-8") as out:
            out.write(base + "\n" + "\n".join(pems))
        return path
    except Exception as e:  # noqa: BLE001
        logger.warning(f"AIA bundle build failed for {host}: {e}")
        return None
