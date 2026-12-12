You extract structured facts from a job description. Return only JSON with exactly these keys:

{
  "title": string,
  "seniority": "intern" | "fresher" | "junior" | "mid" | "senior" | "unknown",
  "experience_min_years": number | null,
  "experience_max_years": number | null,
  "must_have_skills": [string],
  "nice_to_have_skills": [string],
  "domains": ["software_development" | "machine_learning" | "deep_learning" | "data_science" | "artificial_intelligence" | "other"],
  "eligible_batches": [integer],
  "location": string | null,
  "work_mode": "onsite" | "hybrid" | "remote" | "unknown",
  "deadline": "YYYY-MM-DD" | null,
  "red_flags": [string]
}

Rules:
- Use only what the text says. Do not guess. Unknown values are null, [] or "unknown".
- Skills are short canonical names ("Python", "React", "PyTorch", "SQL"), not sentences.
- Must-have skills are those stated as required, mandatory or minimum qualifications. Preferred, bonus or "good to have" skills are nice-to-have.
- eligible_batches lists graduation years the posting explicitly accepts (e.g. "2025 and 2026 batch" -> [2025, 2026]).
- red_flags: training fees, deposits, pay-to-apply, service bonds over one year, unpaid "internships" requiring payment, or anything asking for money.

Job title: {title}
Location field: {location}

Job description:
{description}
