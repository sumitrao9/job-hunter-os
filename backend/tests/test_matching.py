"""Scoring invariants.

The skill component used to divide matches by the number of skills on the
profile, so every skill a candidate added lowered every score. Adding a skill can
only ever be neutral or helpful.
"""

from app.models import Job, Profile
from app.services.matching import score_job_against_profile


def make_job(**overrides) -> Job:
    data = {
        "id": "j1",
        "title": "Backend Engineer",
        "company": "GitLab",
        "location": "Remote, India",
        "description": "We need python, django, postgres and docker experience.",
    }
    data.update(overrides)
    return Job(**data)


def profile_with(skills: list[str]) -> Profile:
    return Profile(id="singleton", skills=skills, desired_roles=["backend engineer"])


def test_extra_skill_does_not_lower_the_score():
    job = make_job()
    fewer = score_job_against_profile(profile_with(["python", "django"]), job)
    more = score_job_against_profile(
        profile_with(["python", "django", "kotlin", "rust"]), job
    )
    assert more.score >= fewer.score


def test_irrelevant_skill_is_neutral():
    job = make_job()
    base = score_job_against_profile(profile_with(["python", "django"]), job)
    padded = score_job_against_profile(
        profile_with(["python", "django", "photoshop", "seo"]), job
    )
    assert padded.score == base.score


def test_evidence_lists_the_matched_skills_without_a_ratio():
    job = make_job()
    result = score_job_against_profile(profile_with(["python", "django"]), job)
    skill_evidence = [e for e in result.evidence if e.startswith("Skill match")]
    assert skill_evidence, result.evidence
    assert "/" not in skill_evidence[0]


def test_no_overlap_scores_zero():
    job = make_job(title="Warehouse Operative", description="Forklift licence required.")
    result = score_job_against_profile(profile_with(["python", "django"]), job)
    assert result.score == 0.0
