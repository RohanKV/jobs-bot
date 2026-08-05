import re
from typing import Literal

from job_bot.models.profile import CTC

CTCFormat = Literal["lpa", "annual_inr"]


def detect_ctc_format(label: str) -> CTCFormat:
    lower = label.lower()
    if any(k in lower for k in ("lpa", "lakh", "lakhs", "ctc in lakhs")):
        return "lpa"
    if any(k in lower for k in ("annual", "per annum", "p.a", "pa", "yearly")):
        return "annual_inr"
    if "₹" in label or "inr" in lower or "rs" in lower:
        return "annual_inr"
    return "lpa"


def format_ctc(ctc: CTC, fmt: CTCFormat) -> str:
    synced = ctc.sync()
    if fmt == "lpa":
        return str(synced.lpa) if synced.lpa is not None else ""
    if synced.annual_inr is not None:
        return str(synced.annual_inr)
    return ""


def format_ctc_for_platform(platform: str, ctc: CTC, field_label: str = "") -> str:
    if field_label:
        fmt = detect_ctc_format(field_label)
    elif platform in ("naukri", "foundit", "iimjobs", "instahyre"):
        fmt = "lpa"
    else:
        fmt = "annual_inr"
    return format_ctc(ctc, fmt)
