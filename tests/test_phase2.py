import unittest

from job_bot.adapters.naukri import _build_search_urls, _naukri_experience_param
from job_bot.filler.fill_suggestions import build_fill_suggestions
from job_bot.discovery.dedupe import extract_naukri_job_id, is_duplicate_in_batch, normalize_url
from job_bot.discovery.matcher import match_job
from job_bot.models.profile import ParsedResume, UserProfile


def _sample_profile() -> UserProfile:
    return UserProfile(
        profile_id="test",
        personal={"name": "Test", "city": "Mumbai"},
        job_preferences={
            "role": "Senior Backend Engineer",
            "role_aliases": ["Backend Engineer"],
            "experience_years": 7,
            "cities": ["Mumbai", "Bangalore"],
            "remote_ok": True,
            "location_types": ["India", "Remote"],
        },
        compensation={"notice_period_days": 30},
        resume_path="resume.pdf",
        other_details={},
        platforms={"naukri": {"enabled": True}},
        bot_settings={},
        parsed_resume=ParsedResume(
            skills=["Python", "MongoDB", "AWS", "Microservices"],
            experience_years=7,
            latest_title="Senior Backend Developer",
            latest_company="Bankkeeping",
        ),
    )


class TestNaukriHelpers(unittest.TestCase):
    def test_experience_param_mapping(self):
        self.assertEqual(_naukri_experience_param(7), 6)
        self.assertEqual(_naukri_experience_param(3), 3)

    def test_build_search_urls_includes_remote_and_cities(self):
        profile = _sample_profile()
        urls = _build_search_urls(profile)
        locations = {u["location"].lower() for u in urls}
        self.assertIn("remote", locations)
        self.assertIn("mumbai", locations)
        self.assertTrue(any("senior-backend-engineer" in u["url"] for u in urls))

    def test_extract_job_id(self):
        url = "https://www.naukri.com/job-listings-senior-backend-dev-acme-123456789"
        self.assertEqual(extract_naukri_job_id(url), "123456789")
        slug_url = "https://www.naukri.com/job-listings-backend-developer-makemytrip-india"
        self.assertEqual(extract_naukri_job_id(slug_url), "backend-developer-makemytrip-india")


class TestDedupe(unittest.TestCase):
    def test_normalize_url(self):
        self.assertEqual(
            normalize_url("https://www.Naukri.com/job-listings-foo-123/?src=search"),
            "https://www.naukri.com/job-listings-foo-123",
        )

    def test_batch_dedupe(self):
        seen: set[str] = set()
        job = {
            "platform": "naukri",
            "external_id": "123",
            "url": "https://naukri.com/job-listings-x-123",
            "title": "Backend Engineer",
            "company": "Acme",
        }
        self.assertFalse(is_duplicate_in_batch(job, seen))
        self.assertTrue(is_duplicate_in_batch(job, seen))


class TestMatcher(unittest.TestCase):
    def test_matches_backend_role_in_mumbai(self):
        profile = _sample_profile()
        job = {
            "title": "Senior Backend Engineer",
            "location": "Mumbai, Maharashtra",
            "experience_required": "5-8 years",
            "description_snippet": "Python MongoDB AWS microservices",
            "skills_tags": ["Python", "Node.js"],
        }
        score, matched = match_job(job, profile)
        self.assertTrue(matched)
        self.assertGreaterEqual(score, 0.5)

    def test_skips_unrelated_role(self):
        profile = _sample_profile()
        job = {
            "title": "Frontend React Developer",
            "location": "Chennai, India",
            "experience_required": "2-4 years",
            "description_snippet": "React CSS HTML",
            "skills_tags": ["React"],
        }
        score, matched = match_job(job, profile)
        self.assertFalse(matched)


class TestFillSuggestions(unittest.TestCase):
    def test_builds_common_fields(self):
        profile = _sample_profile()
        profile.personal = {
            "name": "Test User",
            "email": "test@example.com",
            "phone": "+919999999999",
            "city": "Mumbai",
            "country": "India",
        }
        profile.compensation = {
            "current_ctc": {"lpa": 10},
            "expected_ctc": {"lpa": 15},
            "notice_period_days": 30,
        }
        profile.parsed_resume.experience = [
            {
                "title": "Backend Developer",
                "company": "Acme",
                "dates": "Jan 2022 – Present",
                "location": "Mumbai",
                "bullets": ["Built APIs in Node.js"],
            }
        ]
        profile.parsed_resume.education = [
            {"text": "Mumbai University"},
            {"text": "B.Tech Computer Science; CGPA: 8.5/10 Jan 2018 – May 2022"},
        ]
        job = {"title": "Backend Engineer", "company": "Acme"}
        result = build_fill_suggestions(profile, job)
        labels = {item.label for item in result.items if item.value}
        self.assertIn("Full name", labels)
        self.assertIn("Work experience (full history)", labels)
        self.assertIn("Education (full)", labels)
        self.assertIn("Degree / Qualification", labels)
        self.assertIn("College / University", labels)
        self.assertIn("Job 1 — Acme: Title", labels)
        self.assertIn("Job 1 — Acme: Description", labels)


if __name__ == "__main__":
    unittest.main()
