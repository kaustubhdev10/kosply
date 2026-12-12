Classify this email a job applicant received. Return only JSON: {"category": one of "acknowledgement", "assessment_invite", "interview_invite", "rejection", "offer", "other"}.

- acknowledgement: confirms an application was received.
- assessment_invite: asks the applicant to take a test, coding challenge or assignment.
- interview_invite: asks to schedule or attend an interview or call.
- rejection: says the applicant will not move forward.
- offer: extends a job offer.
- other: anything else, including newsletters, job alerts and marketing.

Subject: {subject}

Body:
{body}
