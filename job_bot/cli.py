import argparse
import json
import sys
from dataclasses import asdict
from pathlib import Path

from job_bot.approval.app import create_app
from job_bot.browser.session import (
    ALL_PLATFORMS,
    login_all_platforms,
    login_platform,
    session_exists,
)
from job_bot.config.loader import DEFAULT_PROFILE_ID, load_profile, mongo_settings
from job_bot.db.client import get_db
from job_bot.db.repositories import ensure_indexes, job_stats
from job_bot.orchestrator.runner import (
    apply_to_matched,
    discover_jobs,
    init_profile,
    list_stored_jobs,
)


def _check_ctc_warnings(base_dir: Path, profile_id: str) -> list[str]:
    profile = load_profile(profile_id=profile_id, base_dir=base_dir)
    warnings: list[str] = []
    current = profile.compensation.get("current_ctc") or {}
    expected = profile.compensation.get("expected_ctc") or {}
    if not current.get("lpa") and not current.get("annual_inr"):
        warnings.append("compensation.current_ctc is empty — fill lpa or annual_inr in profile.yaml")
    if not expected.get("lpa") and not expected.get("annual_inr"):
        warnings.append("compensation.expected_ctc is empty — fill lpa or annual_inr in profile.yaml")
    return warnings


def _add_profile_arg(parser: argparse.ArgumentParser) -> None:
    parser.add_argument(
        "--profile",
        default=DEFAULT_PROFILE_ID,
        help="Profile id (rohan, himanshu, etc.)",
    )


def main() -> None:
    parser = argparse.ArgumentParser(description="Job application bot")
    sub = parser.add_subparsers(dest="command")

    init_cmd = sub.add_parser("init", help="Parse resume + save profile to MongoDB")
    _add_profile_arg(init_cmd)

    parse_cmd = sub.add_parser("parse-resume", help="Parse resume and print extracted data")
    _add_profile_arg(parse_cmd)

    setup_cmd = sub.add_parser("setup", help="Install Playwright browser (one-time)")
    setup_cmd.add_argument("--browser", default="chromium", choices=["chromium"])

    login_cmd = sub.add_parser("login", help="Open browser for one-time manual login")
    login_cmd.add_argument("--platform", choices=ALL_PLATFORMS)
    login_cmd.add_argument("--all", action="store_true")
    login_cmd.add_argument("--enabled", action="store_true")
    login_cmd.add_argument("--timeout", type=int, default=600, help="Seconds to wait (default: 600)")
    login_cmd.add_argument("--force", action="store_true", help="Show login page even if session looks valid")
    login_cmd.add_argument("--verify", action="store_true", help="Open browser briefly to verify logged-in account")
    login_cmd.add_argument("--reset-session", action="store_true", help="Clear saved cookies and start fresh login")
    _add_profile_arg(login_cmd)

    discover_cmd = sub.add_parser("discover", help="Search job portals for matching roles")
    discover_cmd.add_argument("--platform", help="Single platform (naukri, instahyre, etc.)")
    _add_profile_arg(discover_cmd)

    jobs_cmd = sub.add_parser("jobs", help="List discovered jobs from MongoDB")
    jobs_cmd.add_argument("--status", help="Filter: matched, skipped, new, pending_approval")
    jobs_cmd.add_argument("--limit", type=int, default=20)
    _add_profile_arg(jobs_cmd)

    apply_cmd = sub.add_parser("apply", help="Fill applications for matched jobs (waits for approval)")
    apply_cmd.add_argument("--limit", type=int, default=10)
    _add_profile_arg(apply_cmd)

    dash_cmd = sub.add_parser("dashboard", help="Start Flask approval dashboard")
    dash_cmd.add_argument("--port", type=int, default=5050)
    _add_profile_arg(dash_cmd)

    profiles_cmd = sub.add_parser("profiles", help="List available profiles")
    profiles_cmd.add_argument("--init-all", action="store_true", help="Initialize all profiles in MongoDB")

    args = parser.parse_args()
    base_dir = Path.cwd()

    if args.command == "init":
        for warning in _check_ctc_warnings(base_dir, args.profile):
            print(f"WARNING: {warning}")
        result = init_profile(base_dir, profile_id=args.profile)
        print(f"Profile '{args.profile}' initialized in MongoDB.")
        print(json.dumps(result, indent=2))

    elif args.command == "parse-resume":
        profile = load_profile(profile_id=args.profile, base_dir=base_dir)
        parsed = profile.parsed_resume
        if not parsed:
            print("No parsed resume data.")
            return
        print(json.dumps({
            "profile_id": profile.profile_id,
            "name": parsed.name,
            "email": parsed.email,
            "experience_years": parsed.experience_years,
            "skills_count": len(parsed.skills),
            "skills": parsed.skills,
            "latest_title": parsed.latest_title,
            "latest_company": parsed.latest_company,
            "summary": parsed.summary,
            "experience": parsed.experience,
        }, indent=2))

    elif args.command == "setup":
        import subprocess
        print("Installing Playwright Chromium (mac-arm64)...")
        subprocess.check_call([sys.executable, "-m", "playwright", "install", "chromium"])
        print("Done. Verify with:")
        print("  python -m job_bot.cli login --platform naukri --profile himanshu")

    elif args.command == "login":
        skip_if_logged_in = not args.force
        if args.all:
            results = login_all_platforms(platforms=ALL_PLATFORMS, timeout_seconds=args.timeout, skip_if_logged_in=skip_if_logged_in)
            sys.exit(1 if any(not v for v in results.values()) else 0)
        elif args.enabled:
            profile = load_profile(profile_id=args.profile, base_dir=base_dir)
            platforms = [n for n in ALL_PLATFORMS if (profile.platforms.get(n) or {}).get("enabled")]
            if not platforms:
                print("No platforms enabled in profile.")
                sys.exit(1)
            results = login_all_platforms(platforms=platforms, timeout_seconds=args.timeout, skip_if_logged_in=skip_if_logged_in)
            sys.exit(1 if any(not v for v in results.values()) else 0)
        elif args.platform:
            ok = login_platform(
                args.platform,
                timeout_seconds=args.timeout,
                skip_if_logged_in=skip_if_logged_in,
                profile_id=args.profile,
                verify=args.verify,
                reset=args.reset_session,
            )
            sys.exit(0 if ok else 1)
        else:
            print("Specify --platform naukri, --all, or --enabled")
            sys.exit(1)

    elif args.command == "discover":
        for warning in _check_ctc_warnings(base_dir, args.profile):
            print(f"WARNING: {warning}")
        result = discover_jobs(base_dir, profile_id=args.profile, platform=args.platform)
        print(f"\n=== Discovery complete ({result.profile_id}) ===")
        print(f"Total scraped: {result.total_scraped}")
        print(f"Total matched: {result.total_matched}")
        print(f"Total skipped: {result.total_skipped}")
        for name, stats in result.by_platform.items():
            print(f"\n{name}:")
            print(json.dumps(asdict(stats), indent=2))
        profile = load_profile(profile_id=args.profile, base_dir=base_dir)
        uri, db_name = mongo_settings(profile)
        db = get_db(uri, db_name)
        print(f"\nJob counts in DB: {job_stats(db, profile.profile_id)}")

    elif args.command == "jobs":
        jobs = list_stored_jobs(base_dir, profile_id=args.profile, status=args.status, limit=args.limit)
        for job in jobs:
            print(
                f"[{job.get('match_score', '?'):>4}] {job.get('status', '?'):<18} "
                f"{job.get('title', '')[:50]:<50} @ {job.get('company', '')} ({job.get('platform')})"
            )
        print(f"\nShowing {len(jobs)} jobs for profile '{args.profile}'.")

    elif args.command == "apply":
        for warning in _check_ctc_warnings(base_dir, args.profile):
            print(f"WARNING: {warning}")
        app_ids = apply_to_matched(base_dir, profile_id=args.profile, limit=args.limit)
        print(f"Created {len(app_ids)} application(s) pending approval for '{args.profile}'.")
        for app_id in app_ids:
            print(f"  - {app_id}")
        print(f"Open dashboard: python -m job_bot.cli dashboard --profile {args.profile}")

    elif args.command == "dashboard":
        app = create_app(base_dir, profile_id=args.profile)
        print(f"Dashboard for profile: {args.profile} — http://localhost:{args.port}/?profile={args.profile}")
        app.run(debug=True, port=args.port)

    elif args.command == "profiles":
        found = []
        if (base_dir / "profile.yaml").exists():
            found.append("rohan")
        profiles_dir = base_dir / "profiles"
        if profiles_dir.exists():
            for p in sorted(profiles_dir.iterdir()):
                if p.is_dir() and (p / "profile.yaml").exists():
                    found.append(p.name)
        print("Available profiles:", ", ".join(found) or "(none)")
        if args.init_all:
            for pid in found:
                result = init_profile(base_dir, profile_id=pid)
                print(f"  initialized {pid}: {result.get('name')} ({result.get('skills_count')} skills)")

    else:
        parser.print_help()


if __name__ == "__main__":
    main()
