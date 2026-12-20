import os
import smtplib
from email.message import EmailMessage
from urllib.parse import quote


def _build_mailto_url(to_email: str, subject: str, body: str) -> str:
    recipient = quote((to_email or "").strip(), safe="@.+_-")
    return f"mailto:{recipient}?subject={quote(subject)}&body={quote(body)}"


def _clean_items(items) -> list[str]:
    if not items:
        return []
    return [str(item).strip() for item in items if str(item).strip()]


def build_decision_email(
    decision: str,
    candidate_name: str,
    candidate_email: str,
    ats_score,
    matched_skills,
    missing_skills,
    improvements,
    summary: str,
    role_title: str = "",
) -> dict:
    """
    Build a structured HR decision email ("selected" or "rejected") and its mailto URL.
    """
    norm_decision = (decision or "").strip().lower()
    if norm_decision not in {"selected", "rejected"}:
        raise ValueError("decision must be 'selected' or 'rejected'")

    name = (candidate_name or "").strip() or "Candidate"
    email = (candidate_email or "").strip()
    role = (role_title or "").strip()
    role_phrase = f"the {role} position" if role else "the role"
    role_subject = f" - {role}" if role else ""

    matched = _clean_items(matched_skills)
    missing = _clean_items(missing_skills)
    improvement_list = _clean_items(improvements)
    clean_summary = (summary or "").strip()

    try:
        score_text = f"{int(round(float(ats_score)))}%"
    except (TypeError, ValueError):
        score_text = "N/A"

    if norm_decision == "selected":
        subject = f"Interview Invitation{role_subject} - Application Shortlisted"
        lines = [
            f"Dear {name},",
            "",
            f"Thank you for applying for {role_phrase}. We are pleased to inform you that your application has been shortlisted for the next stage of our interview process.",
            "",
            f"Your resume achieved an ATS match score of {score_text} against our role requirements.",
        ]
        if matched:
            lines.append("")
            lines.append("Key Strengths & Matched Skills:")
            for skill in matched[:8]:
                lines.append(f"- {skill}")

        if clean_summary:
            lines.append("")
            lines.append("Evaluation Highlights:")
            lines.append(clean_summary)

        lines.extend([
            "",
            "Please reply to this email with your availability over the next few business days so we can schedule your interview.",
            "",
            "Best regards,",
            "Hiring Team",
        ])
    else:
        subject = f"Application Update{role_subject}"
        lines = [
            f"Dear {name},",
            "",
            f"Thank you for taking the time to apply for {role_phrase} and share your background with us.",
            "",
            f"After a careful review of your profile (ATS match score: {score_text}), we will not be moving forward with your application at this time. To support your future applications, here is specific feedback from our evaluation:",
        ]

        if missing:
            lines.append("")
            lines.append("Missing or Gap Skills for This Role:")
            for skill in missing[:10]:
                lines.append(f"- {skill}")

        if improvement_list:
            lines.append("")
            lines.append("Recommended Areas for Improvement:")
            for item in improvement_list[:6]:
                lines.append(f"- {item}")

        if clean_summary:
            lines.append("")
            lines.append("Evaluation Summary:")
            lines.append(clean_summary)

        if not (missing or improvement_list or clean_summary):
            lines.append("")
            lines.append("Other candidates' backgrounds aligned more closely with the specific technical requirements for this opening.")

        lines.extend([
            "",
            "We appreciate your interest and wish you every success in your job search.",
            "",
            "Best regards,",
            "Hiring Team",
        ])

    body = "\n".join(lines)
    mailto_url = _build_mailto_url(email, subject, body)
    return {
        "subject": subject,
        "body": body,
        "mailto_url": mailto_url,
    }


def send_decision_email(to_email: str, subject: str, body: str) -> dict:
    """
    Send a decision email via SMTP (STARTTLS) when configured, or return a
    mailto fallback payload without raising an error.
    """
    recipient = (to_email or "").strip()
    smtp_host = os.environ.get("SMTP_HOST", "").strip()
    smtp_user = os.environ.get("SMTP_USER", "").strip()
    smtp_pass = os.environ.get("SMTP_PASS", "").strip()
    smtp_from = os.environ.get("SMTP_FROM", "").strip() or smtp_user

    try:
        smtp_port = int(os.environ.get("SMTP_PORT", "587").strip() or "587")
    except ValueError:
        smtp_port = 587

    mailto_url = _build_mailto_url(recipient, subject, body)

    if not (smtp_host and smtp_user and smtp_pass):
        return {
            "sent": False,
            "mode": "mailto",
            "mailto_url": mailto_url,
            "message": "SMTP not configured; use the mailto link or copy the draft.",
        }

    msg = EmailMessage()
    msg["Subject"] = subject
    msg["From"] = smtp_from
    msg["To"] = recipient
    msg.set_content(body)

    with smtplib.SMTP(smtp_host, smtp_port, timeout=15) as server:
        server.ehlo()
        server.starttls()
        server.ehlo()
        server.login(smtp_user, smtp_pass)
        server.send_message(msg)

    return {
        "sent": True,
        "mode": "smtp",
        "message": f"Email sent to {recipient} via SMTP.",
    }
