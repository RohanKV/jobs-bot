from datetime import datetime, timezone
from typing import Any, Optional

from bson import ObjectId
from pymongo.database import Database

from job_bot.models.profile import ParsedResume, UserProfile


def _now() -> datetime:
    return datetime.now(timezone.utc)


def ensure_indexes(db: Database) -> None:
    db.profiles.create_index([("_id", 1)])
    db.jobs.create_index([("profile_id", 1), ("platform", 1), ("external_id", 1)], unique=True)
    db.jobs.create_index([("profile_id", 1), ("status", 1), ("match_score", -1)])
    db.jobs.create_index([("url_normalized", 1)])
    db.applications.create_index([("profile_id", 1), ("status", 1)])
    db.applications.create_index([("job_id", 1)])


def save_profile(db: Database, profile: UserProfile) -> str:
    parsed = profile.parsed_resume
    profile_id = profile.profile_id
    doc = {
        "_id": profile_id,
        "profile_id": profile_id,
        "personal": profile.personal,
        "job_preferences": profile.job_preferences,
        "compensation": profile.compensation,
        "resume_path": profile.resume_path,
        "other_details": profile.other_details,
        "platforms": profile.platforms,
        "bot_settings": profile.bot_settings,
        "parsed_resume": _parsed_resume_doc(parsed) if parsed else None,
        "updated_at": _now(),
    }
    db.profiles.replace_one({"_id": profile_id}, doc, upsert=True)
    return profile_id


def _parsed_resume_doc(parsed: ParsedResume) -> dict[str, Any]:
    return {
        "name": parsed.name,
        "email": parsed.email,
        "phone": parsed.phone,
        "linkedin": parsed.linkedin,
        "location": parsed.location,
        "summary": parsed.summary,
        "skills": parsed.skills,
        "skills_by_category": parsed.skills_by_category,
        "experience": parsed.experience,
        "education": parsed.education,
        "community": parsed.community,
        "experience_years": parsed.experience_years,
        "latest_title": parsed.latest_title,
        "latest_company": parsed.latest_company,
    }


def get_profile(db: Database) -> Optional[dict[str, Any]]:
    return db.profiles.find_one({"_id": "default"})


def upsert_job(db: Database, job: dict[str, Any], profile_id: str) -> str:
    job = {**job, "profile_id": profile_id, "updated_at": _now()}
    if "discovered_at" not in job:
        job["discovered_at"] = _now()
    result = db.jobs.update_one(
        {"profile_id": profile_id, "platform": job["platform"], "external_id": job["external_id"]},
        {"$set": job, "$setOnInsert": {"created_at": _now()}},
        upsert=True,
    )
    if result.upserted_id:
        return str(result.upserted_id)
    existing = db.jobs.find_one({
        "profile_id": profile_id,
        "platform": job["platform"],
        "external_id": job["external_id"],
    })
    return str(existing["_id"])


def list_jobs(db: Database, profile_id: str, status: Optional[str] = None, limit: int = 100) -> list[dict]:
    query: dict[str, Any] = {"profile_id": profile_id}
    if status:
        query["status"] = status
    jobs = list(db.jobs.find(query).sort("match_score", -1).limit(limit))
    for job in jobs:
        job["_id"] = str(job["_id"])
    return jobs


def job_stats(db: Database, profile_id: str) -> dict[str, int]:
    pipeline = [
        {"$match": {"profile_id": profile_id}},
        {"$group": {"_id": "$status", "count": {"$sum": 1}}},
    ]
    rows = list(db.jobs.aggregate(pipeline))
    return {row["_id"]: row["count"] for row in rows if row["_id"]}


def create_search_run(
    db: Database,
    platform: str,
    filters: dict,
    count: int,
    profile_id: str,
    matched: int = 0,
    skipped: int = 0,
) -> str:
    doc = {
        "platform": platform,
        "profile_id": profile_id,
        "filters": filters,
        "jobs_found": count,
        "matched": matched,
        "skipped": skipped,
        "started_at": _now(),
        "completed_at": _now(),
    }
    result = db.search_runs.insert_one(doc)
    return str(result.inserted_id)


def create_application(db: Database, application: dict[str, Any]) -> str:
    doc = {
        **application,
        "status": application.get("status", "pending_approval"),
        "created_at": _now(),
        "approval_requested_at": _now(),
    }
    result = db.applications.insert_one(doc)
    return str(result.inserted_id)


def list_applications(db: Database, profile_id: Optional[str] = None, status: Optional[str] = None) -> list[dict]:
    query: dict[str, Any] = {}
    if profile_id:
        query["profile_id"] = profile_id
    if status:
        query["status"] = status
    apps = list(db.applications.find(query).sort("created_at", -1))
    for app in apps:
        app["_id"] = str(app["_id"])
        if app.get("job_id"):
            app["job_id"] = str(app["job_id"])
    return apps


def get_application(db: Database, app_id: str) -> Optional[dict]:
    return db.applications.find_one({"_id": ObjectId(app_id)})


def update_application_status(db: Database, app_id: str, status: str, **extra: Any) -> bool:
    update: dict[str, Any] = {"status": status, "updated_at": _now(), **extra}
    if status == "submitted":
        update["submitted_at"] = _now()
    result = db.applications.update_one({"_id": ObjectId(app_id)}, {"$set": update})
    return result.modified_count > 0

