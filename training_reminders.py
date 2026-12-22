"""Notion-backed training reports and personalised reminder emails."""
import html
import json
import re
import urllib.error
import urllib.request

import pandas as pd

from training_data import calculate_training, course_link

REMINDER_STATUSES = ["Not completed", "Overdue", "Due soon"]


def valid_email(value: object) -> bool:
    return isinstance(value, str) and bool(re.fullmatch(r"[^\s@]+@[^\s@]+\.[^\s@]+", value.strip()))


def reminder_report(staff, courses, records, today, days_ahead):
    training, missing = calculate_training(staff, courses, records, today, days_ahead, include_ids=True)
    counts = training["Status"].value_counts()
    summary = pd.DataFrame({
        "Status": ["Due soon", "Outstanding", "Overdue", "Valid"],
        "Count": [int(counts.get(status, 0)) for status in ["Due soon", "Not completed", "Overdue", "Valid"]],
    })
    review_count = int(counts.get("Review", 0))
    report = training[training["Status"].isin(REMINDER_STATUSES)].copy()
    emails = {row["notion_page_id"]: row.get("Email") for row in staff.to_dict("records")}
    urls = {row["notion_page_id"]: course_link(row.get("course_url")) for row in courses.to_dict("records")}
    durations = {row["notion_page_id"]: row.get("time_to_complete_min") for row in courses.to_dict("records")}
    report["Email"] = report["Staff page ID"].map(emails)
    report["Course URL"] = report["Course page ID"].map(urls)
    report["Course duration"] = report["Course page ID"].map(durations)
    return report.sort_values(["Staff", "Status", "Course"]), missing, summary, review_count


def reminder_message(name: str, rows: pd.DataFrame, custom_message: str = "") -> tuple[str, str, str]:
    subject = "Action required: staff training reminder"
    lines, items = [], []
    for row in rows.to_dict("records"):
        course = str(row["Course"])
        status = str(row["Status"])
        due = row.get("Next due")
        detail = f"{status} · {due.strftime('%d/%m/%Y')}" if due else status
        url = course_link(row.get("Course URL"))
        label = f"<strong>{html.escape(course)}</strong>"
        if url:
            label = f'<a href="{html.escape(url, quote=True)}" style="color:#cc808e !important;text-decoration:underline;">{label}</a>'
        duration = pd.to_numeric(row.get("Course duration"), errors="coerce")
        duration_text = f" ({int(duration)} minutes)" if pd.notna(duration) and duration > 0 else ""
        duration_html = f' <span style="color:#64748b;">{duration_text.strip()}</span>' if duration_text else ""
        items.append(f'<li style="margin:8px 0;color:#334155;">{label}{duration_html} — {html.escape(detail)}</li>')
        lines.append(f"- {course}{f' ({url})' if url else ''}{duration_text} — {detail}")
    message = custom_message.strip()
    extra_html = f'<p style="color:#475569;line-height:1.6;">{html.escape(message).replace(chr(10), "<br>")}</p>' if message else ""
    body = f'''<style>a, a:visited {{ color:#cc808e !important; }}</style><div style="background:#f1f5f9;padding:32px 16px;font-family:Arial,sans-serif;color:#0f172a;">
<div style="max-width:620px;margin:0 auto;background:#ffffff;border-radius:16px;overflow:hidden;box-shadow:0 4px 18px rgba(15,23,42,.08);">
<table role="presentation" width="100%" cellpadding="0" cellspacing="0" border="0"><tr><td bgcolor="#b84d55" style="background-color:#b84d55;padding:28px 32px;color:#ffffff;"><div style="font-size:12px;letter-spacing:1.5px;text-transform:uppercase;opacity:.85;">Stanhope Staff Training</div><h1 style="margin:10px 0 0;font-size:25px;line-height:1.2;color:#ffffff;">Training reminder</h1></td></tr></table>
<div style="padding:28px 32px;"><p style="font-size:16px;">Hello {html.escape(name)},</p>{extra_html}<p style="color:#475569;line-height:1.6;">The following mandatory training needs your attention.</p>
<ul style="padding-left:20px;line-height:1.5;">{''.join(items)}</ul>
<p style="color:#475569;line-height:1.6;">Please complete or renew the courses listed above.</p><p style="margin-top:28px;">Kind regards,<br><strong>Stanhope Staff Training</strong></p></div></div></div>'''
    text = f"Hello {name},\n\n" + (f"{message}\n\n" if message else "")
    text += "The following mandatory training needs your attention.\n\n" + "\n".join(lines)
    text += "\n\nPlease complete or renew the courses listed above.\n\nKind regards,\nStanhope Staff Training"
    return subject, body, text


def send_reminder(api_key: str, to: str, subject: str, body: str, text: str) -> tuple[bool, str]:
    if not api_key or not valid_email(to):
        return False, "Missing API key or invalid recipient."
    payload = json.dumps({
        "from": "Stanhope Staff Training <hello@attribut.me>",
        "to": [to.strip()], "reply_to": ["sally.james@nhs.net"],
        "subject": subject, "html": body, "text": text,
    }).encode()
    request = urllib.request.Request(
        "https://api.resend.com/emails", data=payload, method="POST",
        headers={"Authorization": f"Bearer {api_key}", "Content-Type": "application/json",
                 "User-Agent": "StanhopeStaffTraining/1.0"},
    )
    try:
        with urllib.request.urlopen(request, timeout=20):
            return True, "Sent"
    except urllib.error.HTTPError as error:
        return False, f"Email service returned HTTP {error.code}."
    except urllib.error.URLError:
        return False, "Delivery could not be confirmed. Check Resend before retrying."
