from pathlib import Path
from typing import Optional

from flask import Flask, flash, redirect, render_template, request, send_file, url_for

from job_bot.config.loader import load_profile, mongo_settings
from job_bot.db.client import get_db
from job_bot.db.repositories import (
    ensure_indexes,
    get_application,
    job_stats,
    list_applications,
    list_jobs,
    update_application_status,
)
from job_bot.orchestrator.runner import apply_to_job, apply_to_matched


def create_app(base_dir: Optional[Path] = None, profile_id: Optional[str] = None) -> Flask:
    base = base_dir or Path.cwd()
    default_profile_id = profile_id or "rohan"
    app = Flask(__name__, template_folder=str(Path(__file__).parent / "templates"))
    app.config["BASE_DIR"] = base
    app.config["DEFAULT_PROFILE_ID"] = default_profile_id
    app.secret_key = "job-bot-local-dashboard"

    def active_profile_id() -> str:
        return (
            request.args.get("profile")
            or request.form.get("profile_id")
            or app.config["DEFAULT_PROFILE_ID"]
        )

    def get_database():
        profile = load_profile(profile_id=active_profile_id(), base_dir=base)
        uri, db_name = mongo_settings(profile)
        db = get_db(uri, db_name)
        ensure_indexes(db)
        return db, profile.profile_id, profile

    @app.route("/screenshots/<path:filename>")
    def screenshot(filename: str):
        path = base / "logs" / "screenshots" / filename
        if not path.exists():
            return "Not found", 404
        return send_file(path)

    @app.route("/")
    def index():
        db, pid, _profile = get_database()
        pending = list_applications(db, profile_id=pid, status="pending_approval")
        recent = list_applications(db, profile_id=pid)[:20]
        matched = list_jobs(db, pid, status="matched", limit=30)
        stats = job_stats(db, pid)
        return render_template(
            "index.html",
            pending=pending,
            recent=recent,
            matched=matched,
            stats=stats,
            profile_id=pid,
        )

    @app.route("/apply-matched", methods=["POST"])
    def apply_matched_route():
        pid = active_profile_id()
        limit = int(request.form.get("limit", 5))
        try:
            app_ids = apply_to_matched(base, profile_id=pid, limit=limit)
            flash(f"Filled {len(app_ids)} application(s). Review them below.", "success")
        except Exception as exc:
            flash(f"Apply failed: {exc}", "error")
        return redirect(url_for("index", profile=pid))

    @app.route("/jobs/<job_id>/apply", methods=["POST"])
    def apply_job_route(job_id: str):
        pid = active_profile_id()
        try:
            app_id = apply_to_job(base, job_id, profile_id=pid)
            if app_id:
                flash("Application filled — review and approve below.", "success")
            else:
                flash("Apply failed for this job. Check logs for details.", "error")
        except Exception as exc:
            flash(f"Apply failed: {exc}", "error")
        return redirect(url_for("index", profile=pid))

    @app.route("/application/<app_id>")
    def application_detail(app_id: str):
        db, pid, _ = get_database()
        application = get_application(db, app_id)
        if not application:
            return "Application not found", 404
        application["_id"] = str(application["_id"])
        if application.get("job_id"):
            application["job_id"] = str(application["job_id"])
        return render_template("detail.html", application=application, profile_id=pid)

    @app.route("/application/<app_id>/approve", methods=["POST"])
    def approve(app_id: str):
        db, _, _ = get_database()
        update_application_status(db, app_id, "approved")
        return redirect(url_for("index", profile=active_profile_id()))

    @app.route("/application/<app_id>/reject", methods=["POST"])
    def reject(app_id: str):
        db, _, _ = get_database()
        update_application_status(db, app_id, "rejected_by_user")
        return redirect(url_for("index", profile=active_profile_id()))

    @app.route("/application/<app_id>/submit", methods=["POST"])
    def submit(app_id: str):
        db, _, _ = get_database()
        update_application_status(db, app_id, "submitted")
        return redirect(url_for("index", profile=active_profile_id()))

    return app
