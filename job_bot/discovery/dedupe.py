import re
from typing import Any, Optional
from urllib.parse import urlparse, parse_qs

from pymongo.database import Database


def normalize_url(url: str) -> str:
    if not url:
        return ""
    parsed = urlparse(url.split("?")[0].rstrip("/"))
    return f"{parsed.scheme}://{parsed.netloc}{parsed.path}".lower()


def normalize_title_company(title: str, company: str) -> str:
    t = re.sub(r"\s+", " ", title.lower()).strip()
    c = re.sub(r"\s+", " ", company.lower()).strip()
    return f"{t}|{c}"


def extract_naukri_job_id(url: str) -> Optional[str]:
    if not url:
        return None
    match = re.search(r"-(\d{6,})(?:\?|$|/)", url)
    if match:
        return match.group(1)
    match = re.search(r"jobId=(\d+)", url)
    if match:
        return match.group(1)
    # Modern Naukri URLs use slug paths without numeric IDs
    match = re.search(r"naukri\.com/job-listings-([^/?#]+)", url, re.I)
    if match:
        return match.group(1).rstrip("/")
    return None


def job_fingerprint(job: dict[str, Any]) -> dict[str, str]:
    url = job.get("url", "")
    platform = job.get("platform", "")
    external_id = str(job.get("external_id", ""))
    if platform == "naukri" and not external_id.startswith("naukri-"):
        extracted = extract_naukri_job_id(url)
        if extracted:
            external_id = extracted
    return {
        "platform": platform,
        "external_id": external_id,
        "url_normalized": normalize_url(url),
        "title_company": normalize_title_company(
            job.get("title", ""),
            job.get("company", ""),
        ),
    }


def is_duplicate_in_batch(job: dict[str, Any], seen: set[str]) -> bool:
    fp = job_fingerprint(job)
    keys = {f"{fp['platform']}:{fp['external_id']}", fp["url_normalized"], fp["title_company"]}
    keys.discard("")
    keys.discard(":")
    if keys & seen:
        return True
    seen.update(keys)
    return False


def job_already_stored(db: Database, job: dict[str, Any], profile_id: str) -> bool:
    fp = job_fingerprint(job)
    if fp["external_id"] and fp["platform"]:
        existing = db.jobs.find_one({
            "profile_id": profile_id,
            "platform": fp["platform"],
            "external_id": fp["external_id"],
        })
        if existing:
            return True
    if fp["url_normalized"]:
        existing = db.jobs.find_one({"profile_id": profile_id, "url_normalized": fp["url_normalized"]})
        if existing:
            return True
    return False


def job_already_applied(db: Database, job: dict[str, Any], profile_id: str) -> bool:
    fp = job_fingerprint(job)
    statuses = ["pending_approval", "approved", "submitted"]
    if fp["external_id"]:
        found = db.applications.find_one({
            "profile_id": profile_id,
            "platform": fp["platform"],
            "status": {"$in": statuses},
            "job_url": {"$regex": fp["external_id"]},
        })
        if found:
            return True
    found = db.applications.find_one({
        "profile_id": profile_id,
        "platform": fp["platform"],
        "status": {"$in": statuses},
        "job_title": job.get("title"),
        "company": job.get("company"),
    })
    return found is not None
