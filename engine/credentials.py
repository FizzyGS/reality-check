"""Layer 1: does the file itself say where it came from?

Reads C2PA Content Credentials (signed) and plain IPTC / generator metadata (unsigned).
No credentials found is NOT evidence of a fake: most platforms strip them on upload.
"""
import io
import json

import c2pa

AI_SOURCES = ("trainedAlgorithmicMedia", "compositeWithTrainedAlgorithmicMedia", "algorithmicMedia")
CAMERA_SOURCES = ("digitalCapture", "computationalCapture")


def _source_types(node, out):
    if isinstance(node, dict):
        for k, v in node.items():
            if k == "digitalSourceType" and isinstance(v, str):
                out.append(v.rsplit("/", 1)[-1])
            else:
                _source_types(v, out)
    elif isinstance(node, list):
        for v in node:
            _source_types(v, out)


def _none(detail):
    return {"found": False, "declares": None, "signed": False, "issuer": None, "detail": detail}


def read_credentials(data: bytes, mime: str):
    """-> found, declares ('ai' | 'camera' | None), signed (signature is intact), issuer, detail."""
    try:
        with c2pa.Reader(mime, io.BytesIO(data)) as reader:
            store = json.loads(reader.json())
    except Exception:
        store = None

    if store and store.get("manifests"):
        active = store["manifests"].get(store.get("active_manifest"), {})
        sig = active.get("signature_info") or {}
        issuer = sig.get("issuer") or sig.get("common_name")
        state = str(store.get("validation_state", "")).lower()
        signed = state in ("valid", "trusted")
        types = []
        _source_types(store["manifests"], types)
        declares = None
        if any(t in AI_SOURCES for t in types):
            declares = "ai"
        elif signed and any(t in CAMERA_SOURCES for t in types):
            declares = "camera"
        return {
            "found": True,
            "declares": declares,
            "signed": signed,
            "issuer": issuer,
            "detail": f"Content Credentials from {issuer or 'unknown issuer'}"
            + ("" if signed else " (signature could not be confirmed)"),
        }

    # Unsigned labels. Anyone can remove them, but nobody adds "this is AI" to a real photo by accident.
    if b"trainedAlgorithmicMedia" in data or b"TrainedAlgorithmicMedia" in data:
        return {
            "found": True,
            "declares": "ai",
            "signed": False,
            "issuer": None,
            "detail": "File metadata says it was made with AI (IPTC label, not signed)",
        }
    if data[:8] == b"\x89PNG\r\n\x1a\n" and (b"tEXtparameters\x00" in data and b"Sampler:" in data):
        return {
            "found": True,
            "declares": "ai",
            "signed": False,
            "issuer": None,
            "detail": "File metadata contains Stable Diffusion generation settings",
        }
    return _none("No Content Credentials in this file")
