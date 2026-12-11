"""Curated directory of free courses and free certifications by skill/topic."""

from __future__ import annotations

import re
from typing import Any

SKILL_TOPICS: list[dict[str, Any]] = [
    {
        "slug": "python",
        "topic": "Python",
        "category": "Programming",
        "summary": "Core programming, automation, scripting, and backend foundations.",
        "aliases": ["python", "python3", "py", "django", "fastapi"],
        "resources": [
            {
                "title": "CS50's Introduction to Programming with Python (CS50P)",
                "provider": "Harvard / edX (Audit Free)",
                "url": "https://cs50.harvard.edu/python/",
                "kind": "Free Course (Audit)",
                "level": "Beginner",
            },
            {
                "title": "Scientific Computing with Python",
                "provider": "freeCodeCamp",
                "url": "https://www.freecodecamp.org/learn/scientific-computing-with-python/",
                "kind": "Free Certification",
                "level": "Beginner",
            },
            {
                "title": "Python Course",
                "provider": "Kaggle Learn",
                "url": "https://www.kaggle.com/learn/python",
                "kind": "Free Course & Certificate",
                "level": "Beginner",
            },
        ],
    },
    {
        "slug": "flask",
        "topic": "Flask & Backend APIs",
        "category": "Web Development",
        "summary": "Build web apps, Jinja templates, and REST APIs with Python Flask.",
        "aliases": ["flask", "backend", "rest", "api", "apis"],
        "resources": [
            {
                "title": "CS50's Web Programming with Python and JavaScript",
                "provider": "Harvard / CS50",
                "url": "https://cs50.harvard.edu/web/",
                "kind": "Free Course",
                "level": "Intermediate",
            },
            {
                "title": "Official Flask Tutorial",
                "provider": "Pallets / Flask Docs",
                "url": "https://flask.palletsprojects.com/en/stable/tutorial/",
                "kind": "Free Course",
                "level": "Beginner",
            },
            {
                "title": "Back End Development and APIs",
                "provider": "freeCodeCamp",
                "url": "https://www.freecodecamp.org/learn/back-end-development-and-apis/",
                "kind": "Free Certification",
                "level": "Intermediate",
            },
        ],
    },
    {
        "slug": "html-css",
        "topic": "HTML & CSS",
        "category": "Web Development",
        "summary": "Semantic HTML5, responsive CSS Grid/Flexbox, and accessible layouts.",
        "aliases": ["html", "html5", "css", "css3", "responsive design", "web design"],
        "resources": [
            {
                "title": "Responsive Web Design Certification",
                "provider": "freeCodeCamp",
                "url": "https://www.freecodecamp.org/learn/2022/responsive-web-design/",
                "kind": "Free Certification",
                "level": "Beginner",
            },
            {
                "title": "Learn HTML & CSS",
                "provider": "MDN Web Docs",
                "url": "https://developer.mozilla.org/en-US/docs/Learn_web_development",
                "kind": "Free Course",
                "level": "Beginner",
            },
            {
                "title": "Learn CSS",
                "provider": "web.dev (Google)",
                "url": "https://web.dev/learn/css/",
                "kind": "Free Course",
                "level": "Intermediate",
            },
        ],
    },
    {
        "slug": "javascript",
        "topic": "JavaScript",
        "category": "Web Development",
        "summary": "Modern ES6+, DOM manipulation, async programming, and algorithms.",
        "aliases": ["javascript", "js", "es6", "typescript", "dom"],
        "resources": [
            {
                "title": "JavaScript Algorithms and Data Structures",
                "provider": "freeCodeCamp",
                "url": "https://www.freecodecamp.org/learn/javascript-algorithms-and-data-structures-v8/",
                "kind": "Free Certification",
                "level": "Beginner",
            },
            {
                "title": "The Modern JavaScript Tutorial",
                "provider": "javascript.info",
                "url": "https://javascript.info/",
                "kind": "Free Course",
                "level": "Beginner to Advanced",
            },
            {
                "title": "Full Stack Open (JavaScript & Web)",
                "provider": "University of Helsinki",
                "url": "https://fullstackopen.com/en/",
                "kind": "Free Course & Certificate",
                "level": "Intermediate",
            },
        ],
    },
    {
        "slug": "sql-databases",
        "topic": "SQL & Databases",
        "category": "Data & Backend",
        "summary": "Relational queries, joins, indexing, and NoSQL document modeling.",
        "aliases": ["sql", "mysql", "postgresql", "postgres", "sqlite", "database", "databases", "firestore"],
        "resources": [
            {
                "title": "Interactive SQL Lessons",
                "provider": "SQLBolt",
                "url": "https://sqlbolt.com/",
                "kind": "Free Course",
                "level": "Beginner",
            },
            {
                "title": "Intro to SQL & Advanced SQL",
                "provider": "Kaggle Learn",
                "url": "https://www.kaggle.com/learn/intro-to-sql",
                "kind": "Free Course & Certificate",
                "level": "Beginner",
            },
            {
                "title": "Relational Database Certification",
                "provider": "freeCodeCamp",
                "url": "https://www.freecodecamp.org/learn/relational-database/",
                "kind": "Free Certification",
                "level": "Intermediate",
            },
        ],
    },
    {
        "slug": "git-github",
        "topic": "Git & GitHub",
        "category": "Developer Tools",
        "summary": "Version control, branching, pull requests, and team workflows.",
        "aliases": ["git", "github", "version control"],
        "resources": [
            {
                "title": "GitHub Skills Interactive Courses",
                "provider": "GitHub",
                "url": "https://skills.github.com/",
                "kind": "Free Course",
                "level": "Beginner",
            },
            {
                "title": "Introduction to Version Control with Git",
                "provider": "Microsoft Learn",
                "url": "https://learn.microsoft.com/en-us/training/modules/intro-to-git/",
                "kind": "Free Course & Badge",
                "level": "Beginner",
            },
            {
                "title": "Learn Git Branching",
                "provider": "Interactive Sandbox",
                "url": "https://learngitbranching.js.org/",
                "kind": "Free Course",
                "level": "Beginner",
            },
        ],
    },
    {
        "slug": "data-science-ml",
        "topic": "Data Science & Machine Learning",
        "category": "Data & AI",
        "summary": "Pandas, data visualization, statistics, and introductory ML models.",
        "aliases": ["data science", "machine learning", "ml", "ai", "pandas", "numpy", "data analysis", "excel"],
        "resources": [
            {
                "title": "Intro to Machine Learning & Pandas",
                "provider": "Kaggle Learn",
                "url": "https://www.kaggle.com/learn",
                "kind": "Free Course & Certificate",
                "level": "Beginner",
            },
            {
                "title": "Data Analysis with Python",
                "provider": "freeCodeCamp",
                "url": "https://www.freecodecamp.org/learn/data-analysis-with-python/",
                "kind": "Free Certification",
                "level": "Intermediate",
            },
            {
                "title": "Machine Learning Crash Course",
                "provider": "Google Developers",
                "url": "https://developers.google.com/machine-learning/crash-course",
                "kind": "Free Course",
                "level": "Intermediate",
            },
        ],
    },
    {
        "slug": "cloud-devops",
        "topic": "Cloud & DevOps",
        "category": "Infrastructure",
        "summary": "Linux fundamentals, Docker containers, CI/CD pipelines, and cloud basics.",
        "aliases": ["cloud", "devops", "docker", "linux", "aws", "gcp", "azure", "ci/cd"],
        "resources": [
            {
                "title": "Cloud Foundations & Azure Fundamentals",
                "provider": "Microsoft Learn",
                "url": "https://learn.microsoft.com/en-us/training/paths/microsoft-azure-fundamentals-describe-cloud-concepts/",
                "kind": "Free Course & Badge",
                "level": "Beginner",
            },
            {
                "title": "AWS Skill Builder Free Tier",
                "provider": "AWS Training",
                "url": "https://explore.skillbuilder.aws/learn",
                "kind": "Free Course & Badge",
                "level": "Beginner",
            },
            {
                "title": "Linux & Docker Basics",
                "provider": "Linux Foundation (edX Audit Free)",
                "url": "https://training.linuxfoundation.org/resources/?_sft_topic_area=free-courses",
                "kind": "Free Course",
                "level": "Beginner",
            },
        ],
    },
    {
        "slug": "ui-ux-design",
        "topic": "UI/UX Design",
        "category": "Design",
        "summary": "Wireframing, Figma prototyping, typography, and accessible interfaces.",
        "aliases": ["ui", "ux", "ui/ux", "figma", "wireframing", "typography", "design"],
        "resources": [
            {
                "title": "Figma Learn Design",
                "provider": "Figma",
                "url": "https://www.figma.com/resource-library/design-basics/",
                "kind": "Free Course",
                "level": "Beginner",
            },
            {
                "title": "Digital Accessibility Foundations",
                "provider": "W3C WAI (edX Audit Free)",
                "url": "https://www.w3.org/WAI/courses/foundations-course/",
                "kind": "Free Course",
                "level": "Beginner",
            },
            {
                "title": "UI/UX & Product Design Curriculum",
                "provider": "Great Learning Academy (Free)",
                "url": "https://www.mygreatlearning.com/academy/learn-for-free/courses/ui-ux",
                "kind": "Free Course & Certificate",
                "level": "Beginner",
            },
        ],
    },
    {
        "slug": "cybersecurity",
        "topic": "Cybersecurity",
        "category": "Security",
        "summary": "Network security fundamentals, OWASP web safety, and threat awareness.",
        "aliases": ["cybersecurity", "security", "networking", "owasp", "cyber"],
        "resources": [
            {
                "title": "Introduction to Cybersecurity",
                "provider": "Cisco Networking Academy",
                "url": "https://www.netacad.com/courses/introduction-to-cybersecurity",
                "kind": "Free Course & Badge",
                "level": "Beginner",
            },
            {
                "title": "Information Security Certification",
                "provider": "freeCodeCamp",
                "url": "https://www.freecodecamp.org/learn/information-security/",
                "kind": "Free Certification",
                "level": "Intermediate",
            },
            {
                "title": "Cybersecurity Fundamentals",
                "provider": "IBM SkillsBuild",
                "url": "https://skillsbuild.org/students/course-catalog/cybersecurity",
                "kind": "Free Course & Badge",
                "level": "Beginner",
            },
        ],
    },
    {
        "slug": "communication-career",
        "topic": "Communication & Career Readiness",
        "category": "Career Skills",
        "summary": "Resume writing, interview prep, workplace communication, and teamwork.",
        "aliases": ["communication", "resume", "interview", "soft skills", "leadership", "teamwork"],
        "resources": [
            {
                "title": "Tech Interview Preparation",
                "provider": "freeCodeCamp",
                "url": "https://www.freecodecamp.org/learn/coding-interview-prep/",
                "kind": "Free Course",
                "level": "All Levels",
            },
            {
                "title": "Workplace & Career Skills",
                "provider": "IBM SkillsBuild",
                "url": "https://skillsbuild.org/students/course-catalog",
                "kind": "Free Course & Badge",
                "level": "Beginner",
            },
            {
                "title": "CS50's Understanding Technology",
                "provider": "Harvard / CS50",
                "url": "https://cs50.harvard.edu/technology/",
                "kind": "Free Course",
                "level": "Beginner",
            },
        ],
    },
]


def _matches_topic(term: str, aliases: set[str]) -> bool:
    """Match a profile term to an alias as a whole phrase, not a substring."""
    normalized = " ".join(term.casefold().split())
    return any(
        normalized == alias
        or re.search(
            rf"(?<![a-z0-9]){re.escape(alias)}(?![a-z0-9])",
            normalized,
        )
        is not None
        for alias in aliases
    )


def _topic_match(item: dict[str, Any], skills: list[str], interests: list[str]) -> dict[str, Any]:
    aliases = {alias.casefold() for alias in item["aliases"]}
    aliases.add(item["topic"].casefold())
    aliases.add(item["category"].casefold())
    matched_skills = [skill for skill in skills if _matches_topic(skill, aliases)]
    matched_interests = [interest for interest in interests if _matches_topic(interest, aliases)]

    active_dimensions = []
    if skills:
        active_dimensions.append((matched_skills, len(skills), 0.7 if interests else 1.0))
    if interests:
        active_dimensions.append((matched_interests, len(interests), 0.3 if skills else 1.0))

    if not active_dimensions:
        score = None
        match_level = None
    else:
        score = round(
            sum((len(matches) / total) * weight * 100 for matches, total, weight in active_dimensions)
        )
        match_level = "high" if score >= 70 else "medium" if score >= 35 else "low"

    return {
        "score": score,
        "match_level": match_level,
        "matched_skills": matched_skills,
        "matched_interests": matched_interests,
        "in_profile": bool(matched_skills or matched_interests),
    }


def filter_skill_topics(
    query: str = "",
    category: str = "",
    user_skills: list[str] | None = None,
    user_interests: list[str] | None = None,
) -> list[dict[str, Any]]:
    """Filter topics and score each course against the learner's profile."""
    q = (query or "").strip().lower()
    cat = (category or "").strip().lower()
    skills = [skill.strip() for skill in (user_skills or []) if skill and skill.strip()]
    interests = [interest.strip() for interest in (user_interests or []) if interest and interest.strip()]

    results: list[dict[str, Any]] = []
    for item in SKILL_TOPICS:
        if cat and item["category"].lower() != cat:
            continue

        if q:
            haystack = " ".join(
                [item["topic"], item["category"], item["summary"], " ".join(item["aliases"])]
                + [r["title"] + " " + r["provider"] for r in item["resources"]]
            ).lower()
            if q not in haystack:
                continue

        enriched = dict(item)
        match = _topic_match(item, skills, interests)
        enriched.update(match)
        enriched["resources"] = [
            {
                **resource,
                "score": match["score"],
                "match_level": match["match_level"],
                "matched_skills": match["matched_skills"],
                "matched_interests": match["matched_interests"],
            }
            for resource in item["resources"]
        ]
        results.append(enriched)

    if skills or interests:
        results.sort(key=lambda topic: (-(topic["score"] or 0), topic["topic"].casefold()))

    return results


def get_skill_categories() -> list[str]:
    """Return sorted unique categories from SKILL_TOPICS."""
    return sorted({item["category"] for item in SKILL_TOPICS})
