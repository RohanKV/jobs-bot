from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Optional

from job_bot.adapters.base import PlatformAdapter
from job_bot.config.loader import load_profile, mongo_settings
from job_bot.db.client import get_db
from job_bot.db.repositories import (
    create_application,
    create_search_run,
    ensure_indexes,
    list_jobs as repo_list_jobs,
    save_profile,
    upsert_job,
)
from job_bot.discovery.dedupe import (
    is_duplicate_in_batch,
    job_already_applied,
    job_already_stored,
    job_fingerprint,
)
from job_bot.discovery.matcher import match_job, match_reasons
from job_bot.filler.text_generator import build_form_answers
from job_bot.models.profile import UserProfile

SCREENSHOTS_DIR = Path("logs/screenshots")
SCREENSHOTS_DIR.mkdir(parents=True, exist_ok=True)


@dataclass
class DiscoverStats:
    platform: str
    scraped: int = 0
    new: int = 0
    updated: int = 0
    duplicates: int = 0
    matched: int = 0
    skipped: int = 0
    already_applied: int = 0
    errors: list[str] = field(default_factory=list)


@dataclass
class DiscoverResult:
    profile_id: str = ""
    total_scraped: int = 0
    total_matched: int = 0
    total_skipped: int = 0
    by_platform: dict[str, DiscoverStats] = field(default_factory=dict)


def get_enabled_adapters(profile: UserProfile) -> list[PlatformAdapter]:
    from job_bot.adapters.naukri import NaukriAdapter
    from job_bot.adapters.instahyre import InstahyreAdapter
    from job_bot.adapters.iimjobs import IIMJobsAdapter
    from job_bot.adapters.wellfound import WellfoundAdapter
    from job_bot.adapters.angellist import AngelListAdapter
    from job_bot.adapters.foundit import FounditAdapter

    registry = {
        "naukri": NaukriAdapter,
        "instahyre": InstahyreAdapter,
        "iimjobs": IIMJobsAdapter,
        "wellfound": WellfoundAdapter,
        "angellist": AngelListAdapter,
        "foundit": FounditAdapter,
    }
    adapters: list[PlatformAdapter] = []
    for name, cls in registry.items():
        if (profile.platforms.get(name) or {}).get("enabled", False):
            adapters.append(cls())
    return adapters


def init_profile(base_dir: Path, profile_id: Optional[str] = None) -> dict[str, Any]:
    profile = load_profile(profile_id=profile_id, base_dir=base_dir)
    uri, db_name = mongo_settings(profile)
    db = get_db(uri, db_name)
    ensure_indexes(db)
    save_profile(db, profile)
    return {
        "profile_id": profile.profile_id,
        "skills_count": len(profile.all_skills),
        "skills": profile.all_skills[:20],
        "experience_years": profile.job_preferences.get("experience_years"),
        "name": profile.personal.get("name"),
    }


def discover_jobs(
    base_dir: Path,
    profile_id: Optional[str] = None,
    platform: Optional[str] = None,
) -> DiscoverResult:
    profile = load_profile(profile_id=profile_id, base_dir=base_dir)
    pid = profile.profile_id
    uri, db_name = mongo_settings(profile)
    db = get_db(uri, db_name)
    ensure_indexes(db)
    save_profile(db, profile)

    limit = profile.bot_settings.get("discover_limit_per_platform", 50)
    adapters = get_enabled_adapters(profile)
    if platform:
        adapters = [a for a in adapters if a.platform == platform]

    result = DiscoverResult(profile_id=pid)
    batch_seen: set[str] = set()

    for adapter in adapters:
        stats = DiscoverStats(platform=adapter.platform)
        try:
            jobs = adapter.search_jobs(profile, limit)
            stats.scraped = len(jobs)
        except Exception as exc:
            stats.errors.append(str(exc))
            result.by_platform[adapter.platform] = stats
            continue

        for job in jobs:
            fp = job_fingerprint(job)
            job["external_id"] = fp["external_id"]
            job["url_normalized"] = fp["url_normalized"]

            if is_duplicate_in_batch(job, batch_seen):
                stats.duplicates += 1
                continue

            if job_already_applied(db, job, pid):
                stats.already_applied += 1
                job["status"] = "already_applied"
                upsert_job(db, job, pid)
                continue

            existed = job_already_stored(db, job, pid)
            score, matched = match_job(job, profile)
            job["match_score"] = score
            job["match_details"] = match_reasons(job, profile)
            job["status"] = "matched" if matched else "skipped"

            upsert_job(db, job, pid)
            if existed:
                stats.updated += 1
            else:
                stats.new += 1
            if matched:
                stats.matched += 1
            else:
                stats.skipped += 1

        create_search_run(
            db, adapter.platform, profile.job_preferences,
            stats.scraped, pid, stats.matched, stats.skipped,
        )
        result.by_platform[adapter.platform] = stats
        result.total_scraped += stats.scraped
        result.total_matched += stats.matched
        result.total_skipped += stats.skipped

    return result


def _apply_to_job_record(
    db,
    profile,
    job: dict,
    adapters: dict,
) -> Optional[str]:
    pid = profile.profile_id
    adapter = adapters.get(job["platform"])
    if not adapter:
        return None
    try:
        result = adapter.fill_application(profile, job)
        answers = build_form_answers(profile, job)
        filled = {**result.get("filled_fields", {}), **answers}
        app_id = create_application(db, {
            "profile_id": pid,
            "job_id": str(job["_id"]),
            "platform": job["platform"],
            "job_title": job.get("title"),
            "company": job.get("company"),
            "job_url": job.get("url"),
            "filled_fields": filled,
            "screenshot_path": result.get("screenshot_path"),
            "status": "pending_approval",
        })
        db.jobs.update_one({"_id": job["_id"]}, {"$set": {"status": "pending_approval"}})
        return app_id
    except Exception as exc:
        create_application(db, {
            "profile_id": pid,
            "job_id": str(job["_id"]),
            "platform": job["platform"],
            "job_title": job.get("title"),
            "company": job.get("company"),
            "job_url": job.get("url"),
            "status": "failed",
            "error": str(exc),
        })
        return None


def apply_to_matched(
    base_dir: Path,
    profile_id: Optional[str] = None,
    limit: int = 10,
) -> list[str]:
    profile = load_profile(profile_id=profile_id, base_dir=base_dir)
    pid = profile.profile_id
    uri, db_name = mongo_settings(profile)
    db = get_db(uri, db_name)
    ensure_indexes(db)

    jobs = list(db.jobs.find({
        "profile_id": pid,
        "status": "matched",
    }).sort("match_score", -1).limit(limit))
    adapters = {a.platform: a for a in get_enabled_adapters(profile)}
    app_ids: list[str] = []
    for job in jobs:
        app_id = _apply_to_job_record(db, profile, job, adapters)
        if app_id:
            app_ids.append(app_id)
    return app_ids


def apply_to_job(
    base_dir: Path,
    job_id: str,
    profile_id: Optional[str] = None,
) -> Optional[str]:
    profile = load_profile(profile_id=profile_id, base_dir=base_dir)
    pid = profile.profile_id
    uri, db_name = mongo_settings(profile)
    db = get_db(uri, db_name)
    ensure_indexes(db)

    from bson import ObjectId

    job = db.jobs.find_one({"_id": ObjectId(job_id), "profile_id": pid})
    if not job:
        raise ValueError(f"Job not found: {job_id}")
    if job.get("status") != "matched":
        raise ValueError(f"Job is not in matched status (current: {job.get('status')})")

    adapters = {a.platform: a for a in get_enabled_adapters(profile)}
    return _apply_to_job_record(db, profile, job, adapters)


def list_stored_jobs(
    base_dir: Path,
    profile_id: Optional[str] = None,
    status: Optional[str] = None,
    limit: int = 50,
) -> list[dict]:
    profile = load_profile(profile_id=profile_id, base_dir=base_dir)
    uri, db_name = mongo_settings(profile)
    db = get_db(uri, db_name)
    return repo_list_jobs(db, profile.profile_id, status=status, limit=limit)
