"""Email outreach service for job applications and networking.

Supports worldwide sending with rate limiting, personalization, tracking,
and integration with job application workflows.
"""

import os
import smtplib
import ssl
import time
import uuid
import logging
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from email.mime.text import MIMEText
from email.mime.multipart import MIMEMultipart
from email.mime.application import MIMEApplication
from typing import Optional, List, Dict, Any
from enum import Enum
from pathlib import Path

import jinja2
from pydantic import BaseModel, EmailStr, Field
from sqlalchemy import Column, String, DateTime, Text, Integer, Boolean, ForeignKey, Index
from sqlalchemy.orm import relationship, Session
from sqlalchemy.dialects.postgresql import UUID as PG_UUID

from app.database import Base
from app.config import settings

logger = logging.getLogger(__name__)


class EmailStatus(str, Enum):
    """Email delivery status."""
    DRAFT = "draft"
    QUEUED = "queued"
    SENDING = "sending"
    SENT = "sent"
    DELIVERED = "delivered"
    OPENED = "opened"
    CLICKED = "clicked"
    REPLIED = "replied"
    BOUNCED = "bounced"
    FAILED = "failed"
    SPAM_COMPLAINT = "spam_complaint"


class EmailType(str, Enum):
    """Type of email being sent."""
    JOB_APPLICATION = "job_application"
    NETWORKING = "networking"
    FOLLOW_UP = "follow_up"
    REFERRAL_REQUEST = "referral_request"
    THANK_YOU = "thank_you"
    CUSTOM = "custom"


@dataclass
class EmailTemplate:
    """Email template with subject and body."""
    name: str
    subject: str
    body_html: str
    body_text: str
    variables: List[str] = field(default_factory=list)


class EmailTrackingPixel(BaseModel):
    """Tracking pixel data for open/click tracking."""
    email_id: str
    tracking_type: str  # "open" or "click"
    timestamp: datetime = Field(default_factory=datetime.utcnow)
    ip_address: Optional[str] = None
    user_agent: Optional[str] = None
    metadata: Dict[str, Any] = Field(default_factory=dict)


class EmailLog(Base):
    """Database model for email logging and tracking."""
    __tablename__ = "email_logs"

    id = Column(PG_UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    message_id = Column(String(255), unique=True, index=True)  # SMTP Message-ID
    
    # Recipient info
    to_email = Column(String(255), index=True)
    to_name = Column(String(255), nullable=True)
    cc_emails = Column(Text, nullable=True)  # JSON array
    bcc_emails = Column(Text, nullable=True)  # JSON array
    
    # Sender info
    from_email = Column(String(255))
    from_name = Column(String(255), nullable=True)
    reply_to = Column(String(255), nullable=True)
    
    # Content
    subject = Column(String(500))
    body_text = Column(Text)
    body_html = Column(Text)
    email_type = Column(String(50), index=True)
    
    # Attachments
    attachments = Column(Text, nullable=True)  # JSON array of file paths
    
    # Status & tracking
    status = Column(String(30), default=EmailStatus.DRAFT.value, index=True)
    error_message = Column(Text, nullable=True)
    sent_at = Column(DateTime, nullable=True)
    delivered_at = Column(DateTime, nullable=True)
    opened_at = Column(DateTime, nullable=True)
    clicked_at = Column(DateTime, nullable=True)
    replied_at = Column(DateTime, nullable=True)
    
    # Tracking
    open_count = Column(Integer, default=0)
    click_count = Column(Integer, default=0)
    tracking_pixel_id = Column(String(64), unique=True, index=True)
    
    # Rate limiting
    retry_count = Column(Integer, default=0)
    last_retry_at = Column(DateTime, nullable=True)
    scheduled_at = Column(DateTime, nullable=True, index=True)
    
    # Relations
    application_id = Column(PG_UUID(as_uuid=True), ForeignKey("applications.id"), nullable=True, index=True)
    contact_id = Column(PG_UUID(as_uuid=True), ForeignKey("contacts.id"), nullable=True, index=True)
    campaign_id = Column(PG_UUID(as_uuid=True), ForeignKey("email_campaigns.id"), nullable=True, index=True)
    
    # Metadata
    meta = Column(Text, nullable=True)  # JSON for extensibility
    created_at = Column(DateTime, default=datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)

    # Relationships
    application = relationship("Application", back_populates="emails")
    contact = relationship("Contact", back_populates="emails")
    campaign = relationship("EmailCampaign", back_populates="emails")

    __table_args__ = (
        Index("ix_email_logs_status_scheduled", "status", "scheduled_at"),
        Index("ix_email_logs_to_email_status", "to_email", "status"),
    )


class EmailCampaign(Base):
    """Email campaign for bulk sending."""
    __tablename__ = "email_campaigns"

    id = Column(PG_UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    name = Column(String(255))
    description = Column(Text, nullable=True)
    email_type = Column(String(50))
    
    # Template
    template_name = Column(String(100))
    subject_template = Column(String(500))
    body_html_template = Column(Text)
    body_text_template = Column(Text)
    
    # Sending config
    from_email = Column(String(255))
    from_name = Column(String(255), nullable=True)
    reply_to = Column(String(255), nullable=True)
    daily_limit = Column(Integer, default=100)
    delay_between_sends = Column(Integer, default=30)  # seconds
    
    # Status
    status = Column(String(30), default="draft")  # draft, active, paused, completed
    total_recipients = Column(Integer, default=0)
    sent_count = Column(Integer, default=0)
    failed_count = Column(Integer, default=0)
    
    # Tracking
    track_opens = Column(Boolean, default=True)
    track_clicks = Column(Boolean, default=True)
    
    created_at = Column(DateTime, default=datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)
    started_at = Column(DateTime, nullable=True)
    completed_at = Column(DateTime, nullable=True)

    # Relationships
    emails = relationship("EmailLog", back_populates="campaign")


class Contact(Base):
    """Contact for outreach (humans only, per policy)."""
    __tablename__ = "contacts"

    id = Column(PG_UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    
    # Personal info
    first_name = Column(String(100))
    last_name = Column(String(100))
    email = Column(String(255), unique=True, index=True)
    linkedin_url = Column(String(500), nullable=True)
    twitter_handle = Column(String(100), nullable=True)
    
    # Professional info
    company = Column(String(255), nullable=True)
    title = Column(String(255), nullable=True)
    location = Column(String(255), nullable=True)
    timezone = Column(String(50), nullable=True)
    
    # Source & context
    source = Column(String(100))  # "linkedin", "referral", "company_website", "manual"
    source_url = Column(String(500), nullable=True)
    notes = Column(Text, nullable=True)
    tags = Column(Text, nullable=True)  # JSON array
    
    # Outreach status
    outreach_status = Column(String(30), default="new")  # new, contacted, replied, meeting, closed
    last_contacted_at = Column(DateTime, nullable=True)
    next_follow_up_at = Column(DateTime, nullable=True, index=True)
    follow_up_count = Column(Integer, default=0)
    
    # Consent & compliance
    consent_given = Column(Boolean, default=False)
    consent_date = Column(DateTime, nullable=True)
    unsubscribe_token = Column(String(64), unique=True, index=True)
    unsubscribed_at = Column(DateTime, nullable=True)
    
    created_at = Column(DateTime, default=datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)

    # Relationships
    emails = relationship("EmailLog", back_populates="contact")


class EmailService:
    """Core email sending service with SMTP support."""
    
    def __init__(self, db: Session):
        self.db = db
        self.smtp_host = settings.email_host
        self.smtp_port = int(settings.email_port) if settings.email_port else 587
        self.smtp_user = settings.email_user
        self.smtp_password = settings.email_password
        self.use_ssl = settings.email_use_ssl
        self.default_from = settings.email_user
        
        # Rate limiting
        self.daily_sent = 0
        self.daily_reset = datetime.utcnow().replace(hour=0, minute=0, second=0, microsecond=0) + timedelta(days=1)
        self.min_delay = 2  # seconds between sends
        self.last_send_time = 0
        
        # Jinja2 environment for templates
        template_dir = Path(__file__).parent / "templates" / "emails"
        template_dir.mkdir(parents=True, exist_ok=True)
        self.jinja_env = jinja2.Environment(
            loader=jinja2.FileSystemLoader(str(template_dir)),
            autoescape=jinja2.select_autoescape(["html", "xml"])
        )
        
        # Load default templates
        self._load_default_templates()
    
    def _load_default_templates(self):
        """Create default email templates if they don't exist."""
        templates_dir = Path(__file__).parent / "templates" / "emails"
        
        # Job application template
        job_app_html = templates_dir / "job_application.html"
        job_app_text = templates_dir / "job_application.txt"
        
        if not job_app_html.exists():
            job_app_html.write_text("""<!DOCTYPE html>
<html>
<head><meta charset="utf-8"><title>{{ subject }}</title></head>
<body style="font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, sans-serif; line-height: 1.6; color: #333; max-width: 600px; margin: 0 auto; padding: 20px;">
    <p>Hi {{ hiring_manager_name | default('Hiring Manager') }},</p>
    
    <p>I'm writing to express my strong interest in the <strong>{{ job_title }}</strong> position at <strong>{{ company_name }}</strong> (Job ID: {{ job_id | default('N/A') }}).</p>
    
    <p>With my background in <strong>{{ primary_skills }}</strong> and experience building {{ key_projects }}, I believe I can contribute meaningfully to your team.</p>
    
    <p>I've attached my resume and would welcome the opportunity to discuss how my skills align with your needs.</p>
    
    <p>Thank you for your time and consideration.</p>
    
    <p>Best regards,<br>
    {{ sender_name }}<br>
    {{ sender_email }}<br>
    {{ sender_phone | default('') }}<br>
    {{ sender_linkedin | default('') }}</p>
    
    <hr style="margin-top: 30px; border: none; border-top: 1px solid #eee;">
    <p style="font-size: 12px; color: #999;">
        This email was sent regarding job application for {{ job_title }} at {{ company_name }}.
        <br>If you'd prefer not to receive emails like this, you can <a href="{{ unsubscribe_url }}">unsubscribe</a>.
    </p>
</body>
</html>""")
        
        if not job_app_text.exists():
            job_app_text.write_text("""Hi {{ hiring_manager_name | default('Hiring Manager') }},

I'm writing to express my strong interest in the {{ job_title }} position at {{ company_name }} (Job ID: {{ job_id | default('N/A') }}).

With my background in {{ primary_skills }} and experience building {{ key_projects }}, I believe I can contribute meaningfully to your team.

I've attached my resume and would welcome the opportunity to discuss how my skills align with your needs.

Thank you for your time and consideration.

Best regards,
{{ sender_name }}
{{ sender_email }}
{{ sender_phone | default('') }}
{{ sender_linkedin | default('') }}

---
This email was sent regarding job application for {{ job_title }} at {{ company_name }}.
If you'd prefer not to receive emails like this, you can unsubscribe at {{ unsubscribe_url }}.""")
        
        # Networking template
        networking_html = templates_dir / "networking.html"
        networking_text = templates_dir / "networking.txt"
        
        if not networking_html.exists():
            networking_html.write_text("""<!DOCTYPE html>
<html>
<head><meta charset="utf-8"><title>{{ subject }}</title></head>
<body style="font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, sans-serif; line-height: 1.6; color: #333; max-width: 600px; margin: 0 auto; padding: 20px;">
    <p>Hi {{ contact_first_name }},</p>
    
    <p>{{ opening_line }}</p>
    
    <p>{{ body_content }}</p>
    
    <p>{{ closing_line }}</p>
    
    <p>Best regards,<br>
    {{ sender_name }}<br>
    {{ sender_email }}<br>
    {{ sender_linkedin | default('') }}</p>
    
    <hr style="margin-top: 30px; border: none; border-top: 1px solid #eee;">
    <p style="font-size: 12px; color: #999;">
        <a href="{{ unsubscribe_url }}">Unsubscribe</a>
    </p>
</body>
</html>""")
        
        if not networking_text.exists():
            networking_text.write_text("""Hi {{ contact_first_name }},

{{ opening_line }}

{{ body_content }}

{{ closing_line }}

Best regards,
{{ sender_name }}
{{ sender_email }}
{{ sender_linkedin | default('') }}

---
Unsubscribe: {{ unsubscribe_url }}""")
        
        # Follow-up template
        followup_html = templates_dir / "follow_up.html"
        followup_text = templates_dir / "follow_up.txt"
        
        if not followup_html.exists():
            followup_html.write_text("""<!DOCTYPE html>
<html>
<head><meta charset="utf-8"><title>{{ subject }}</title></head>
<body style="font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, sans-serif; line-height: 1.6; color: #333; max-width: 600px; margin: 0 auto; padding: 20px;">
    <p>Hi {{ contact_first_name | default('Hiring Manager') }},</p>
    
    <p>I wanted to follow up on my previous email regarding <strong>{{ reference_topic }}</strong>.</p>
    
    <p>{{ follow_up_message }}</p>
    
    <p>I'm still very interested and would appreciate any update you can share.</p>
    
    <p>Best regards,<br>
    {{ sender_name }}<br>
    {{ sender_email }}<br>
    {{ sender_linkedin | default('') }}</p>
    
    <hr style="margin-top: 30px; border: none; border-top: 1px solid #eee;">
    <p style="font-size: 12px; color: #999;">
        <a href="{{ unsubscribe_url }}">Unsubscribe</a>
    </p>
</body>
</html>""")
        
        if not followup_text.exists():
            followup_text.write_text("""Hi {{ contact_first_name | default('Hiring Manager') }},

I wanted to follow up on my previous email regarding {{ reference_topic }}.

{{ follow_up_message }}

I'm still very interested and would appreciate any update you can share.

Best regards,
{{ sender_name }}
{{ sender_email }}
{{ sender_linkedin | default('') }}

---
Unsubscribe: {{ unsubscribe_url }}""")
    
    def _get_smtp_connection(self) -> smtplib.SMTP:
        """Create and return an SMTP connection."""
        if self.use_ssl:
            context = ssl.create_default_context()
            conn = smtplib.SMTP_SSL(self.smtp_host, self.smtp_port, context=context)
        else:
            conn = smtplib.SMTP(self.smtp_host, self.smtp_port)
            conn.starttls(context=ssl.create_default_context())
        
        if self.smtp_user and self.smtp_password:
            conn.login(self.smtp_user, self.smtp_password)
        
        return conn
    
    def _build_message(
        self,
        to_email: str,
        to_name: str,
        subject: str,
        body_html: str,
        body_text: str,
        from_email: str,
        from_name: Optional[str] = None,
        reply_to: Optional[str] = None,
        cc: Optional[List[str]] = None,
        bcc: Optional[List[str]] = None,
        attachments: Optional[List[Dict[str, Any]]] = None,
        tracking_pixel_id: Optional[str] = None,
        tracking_base_url: str = ""
    ) -> MIMEMultipart:
        """Build a MIME multipart message."""
        msg = MIMEMultipart("alternative")
        msg["Subject"] = subject
        msg["From"] = f"{from_name} <{from_email}>" if from_name else from_email
        msg["To"] = f"{to_name} <{to_email}>" if to_name else to_email
        
        if reply_to:
            msg["Reply-To"] = reply_to
        
        if cc:
            msg["Cc"] = ", ".join(cc)
        
        # Generate Message-ID for tracking
        msg_id = f"<{uuid.uuid4()}@{from_email.split('@')[1]}>"
        msg["Message-ID"] = msg_id
        
        # Add tracking pixel to HTML if enabled
        if tracking_pixel_id and tracking_base_url:
            pixel_url = f"{tracking_base_url}/track/open/{tracking_pixel_id}"
            tracking_pixel = f'<img src="{pixel_url}" width="1" height="1" alt="" style="display:none;">'
            body_html = body_html.replace("</body>", f"{tracking_pixel}</body>")
        
        # Add click tracking to links
        if tracking_base_url:
            import re
            def replace_link(match):
                url = match.group(1)
                tracked_url = f"{tracking_base_url}/track/click/{tracking_pixel_id}?url={url}"
                return f'href="{tracked_url}"'
            body_html = re.sub(r'href="([^"]+)"', replace_link, body_html)
        
        # Attach parts
        msg.attach(MIMEText(body_text, "plain", "utf-8"))
        msg.attach(MIMEText(body_html, "html", "utf-8"))
        
        # Add attachments
        if attachments:
            for att in attachments:
                if "path" in att and os.path.exists(att["path"]):
                    with open(att["path"], "rb") as f:
                        part = MIMEApplication(f.read(), Name=att.get("filename", os.path.basename(att["path"])))
                    part["Content-Disposition"] = f'attachment; filename="{att.get("filename", os.path.basename(att["path"]))}"'
                    msg.attach(part)
        
        return msg
    
    def _apply_rate_limit(self):
        """Apply rate limiting between sends."""
        # Check daily reset
        now = datetime.utcnow()
        if now >= self.daily_reset:
            self.daily_sent = 0
            self.daily_reset = now.replace(hour=0, minute=0, second=0, microsecond=0) + timedelta(days=1)
        
        # Minimum delay between sends
        elapsed = time.time() - self.last_send_time
        if elapsed < self.min_delay:
            time.sleep(self.min_delay - elapsed)
        
        self.last_send_time = time.time()
    
    def send_email(
        self,
        to_email: str,
        subject: str,
        body_html: str,
        body_text: str,
        to_name: Optional[str] = None,
        from_email: Optional[str] = None,
        from_name: Optional[str] = None,
        reply_to: Optional[str] = None,
        cc: Optional[List[str]] = None,
        bcc: Optional[List[str]] = None,
        attachments: Optional[List[Dict[str, Any]]] = None,
        email_type: EmailType = EmailType.CUSTOM,
        application_id: Optional[uuid.UUID] = None,
        contact_id: Optional[uuid.UUID] = None,
        campaign_id: Optional[uuid.UUID] = None,
        track_opens: bool = True,
        track_clicks: bool = True,
        scheduled_at: Optional[datetime] = None,
    ) -> EmailLog:
        """Send a single email with tracking."""
        # Rate limiting
        self._apply_rate_limit()
        
        # Generate tracking ID
        tracking_pixel_id = uuid.uuid4().hex[:32] if (track_opens or track_clicks) else None
        tracking_base_url = os.environ.get("EMAIL_TRACKING_BASE_URL", "http://localhost:8000")
        
        # Build message
        from_addr = from_email or self.default_from
        message_id = f"<{uuid.uuid4()}@{from_addr.split('@')[1]}>"
        
        msg = self._build_message(
            to_email=to_email,
            to_name=to_name or "",
            subject=subject,
            body_html=body_html,
            body_text=body_text,
            from_email=from_addr,
            from_name=from_name,
            reply_to=reply_to,
            cc=cc,
            bcc=bcc,
            attachments=attachments,
            tracking_pixel_id=tracking_pixel_id,
            tracking_base_url=tracking_base_url,
        )
        
        # Create log entry
        email_log = EmailLog(
            message_id=message_id,
            to_email=to_email,
            to_name=to_name,
            cc_emails=str(cc) if cc else None,
            bcc_emails=str(bcc) if bcc else None,
            from_email=from_addr,
            from_name=from_name,
            reply_to=reply_to,
            subject=subject,
            body_text=body_text,
            body_html=body_html,
            email_type=email_type.value,
            attachments=str([a.get("filename") for a in attachments]) if attachments else None,
            status=EmailStatus.SENDING.value,
            application_id=application_id,
            contact_id=contact_id,
            campaign_id=campaign_id,
            tracking_pixel_id=tracking_pixel_id,
            scheduled_at=scheduled_at,
        )
        
        self.db.add(email_log)
        self.db.commit()
        
        try:
            # Send email
            recipients = [to_email]
            if cc:
                recipients.extend(cc)
            if bcc:
                recipients.extend(bcc)
            
            conn = self._get_smtp_connection()
            conn.sendmail(from_addr, recipients, msg.as_string())
            conn.quit()
            
            # Update log
            email_log.status = EmailStatus.SENT.value
            email_log.sent_at = datetime.utcnow()
            self.daily_sent += 1
            
            # Update contact last contacted
            if contact_id:
                contact = self.db.query(Contact).filter(Contact.id == contact_id).first()
                if contact:
                    contact.last_contacted_at = datetime.utcnow()
                    contact.follow_up_count += 1
            
            # Update campaign stats
            if campaign_id:
                campaign = self.db.query(EmailCampaign).filter(EmailCampaign.id == campaign_id).first()
                if campaign:
                    campaign.sent_count += 1
            
            self.db.commit()
            logger.info(f"Email sent successfully to {to_email}: {subject}")
            
        except Exception as e:
            email_log.status = EmailStatus.FAILED.value
            email_log.error_message = str(e)
            email_log.retry_count += 1
            email_log.last_retry_at = datetime.utcnow()
            self.db.commit()
            logger.error(f"Failed to send email to {to_email}: {e}")
            raise
        
        return email_log
    
    def send_from_template(
        self,
        template_name: str,
        to_email: str,
        variables: Dict[str, Any],
        to_name: Optional[str] = None,
        from_email: Optional[str] = None,
        from_name: Optional[str] = None,
        reply_to: Optional[str] = None,
        cc: Optional[List[str]] = None,
        bcc: Optional[List[str]] = None,
        attachments: Optional[List[Dict[str, Any]]] = None,
        email_type: EmailType = EmailType.CUSTOM,
        application_id: Optional[uuid.UUID] = None,
        contact_id: Optional[uuid.UUID] = None,
        campaign_id: Optional[uuid.UUID] = None,
        track_opens: bool = True,
        track_clicks: bool = True,
        scheduled_at: Optional[datetime] = None,
    ) -> EmailLog:
        """Send email using a template."""
        # Load templates
        subject_template = self.jinja_env.get_template(f"{template_name}_subject.txt")
        html_template = self.jinja_env.get_template(f"{template_name}.html")
        text_template = self.jinja_env.get_template(f"{template_name}.txt")
        
        # Render
        subject = subject_template.render(**variables)
        body_html = html_template.render(**variables)
        body_text = text_template.render(**variables)
        
        return self.send_email(
            to_email=to_email,
            subject=subject,
            body_html=body_html,
            body_text=body_text,
            to_name=to_name,
            from_email=from_email,
            from_name=from_name,
            reply_to=reply_to,
            cc=cc,
            bcc=bcc,
            attachments=attachments,
            email_type=email_type,
            application_id=application_id,
            contact_id=contact_id,
            campaign_id=campaign_id,
            track_opens=track_opens,
            track_clicks=track_clicks,
            scheduled_at=scheduled_at,
        )
    
    def send_job_application(
        self,
        to_email: str,
        job_data: Dict[str, Any],
        profile_data: Dict[str, Any],
        resume_path: Optional[str] = None,
        cover_letter_path: Optional[str] = None,
        contact_id: Optional[uuid.UUID] = None,
        application_id: Optional[uuid.UUID] = None,
    ) -> EmailLog:
        """Send a job application email."""
        variables = {
            "hiring_manager_name": job_data.get("hiring_manager", "Hiring Manager"),
            "job_title": job_data.get("title", "Software Engineer"),
            "company_name": job_data.get("company", "Company"),
            "job_id": job_data.get("id", "N/A"),
            "primary_skills": profile_data.get("primary_skills", "Python, TypeScript, React"),
            "key_projects": profile_data.get("key_projects", "production-grade applications"),
            "sender_name": profile_data.get("name", "Sumit Yadav"),
            "sender_email": profile_data.get("email", "sumitrao9991@gmail.com"),
            "sender_phone": profile_data.get("phone", ""),
            "sender_linkedin": profile_data.get("linkedin", "https://linkedin.com/in/sumit-yadav"),
            "unsubscribe_url": f"{os.environ.get('EMAIL_TRACKING_BASE_URL', 'http://localhost:8000')}/unsubscribe/{{tracking_pixel_id}}",
        }
        
        attachments = []
        if resume_path and os.path.exists(resume_path):
            attachments.append({"path": resume_path, "filename": f"{profile_data.get('name', 'Sumit_Yadav')}_Resume.pdf"})
        if cover_letter_path and os.path.exists(cover_letter_path):
            attachments.append({"path": cover_letter_path, "filename": f"{profile_data.get('name', 'Sumit_Yadav')}_Cover_Letter.pdf"})
        
        return self.send_from_template(
            template_name="job_application",
            to_email=to_email,
            variables=variables,
            to_name=job_data.get("hiring_manager"),
            email_type=EmailType.JOB_APPLICATION,
            application_id=application_id,
            contact_id=contact_id,
            attachments=attachments if attachments else None,
        )
    
    def send_networking_email(
        self,
        contact: Contact,
        template_variables: Dict[str, Any],
        email_type: EmailType = EmailType.NETWORKING,
    ) -> EmailLog:
        """Send a networking/outreach email to a contact."""
        variables = {
            "contact_first_name": contact.first_name,
            "contact_last_name": contact.last_name,
            "contact_company": contact.company,
            "contact_title": contact.title,
            "sender_name": template_variables.get("sender_name", "Sumit Yadav"),
            "sender_email": template_variables.get("sender_email", "sumitrao9991@gmail.com"),
            "sender_linkedin": template_variables.get("sender_linkedin", "https://linkedin.com/in/sumit-yadav"),
            "opening_line": template_variables.get("opening_line", f"I came across your profile and was impressed by your work at {contact.company or 'your company'}."),
            "body_content": template_variables.get("body_content", "I'd love to connect and learn more about your experience."),
            "closing_line": template_variables.get("closing_line", "Would you be open to a brief conversation?"),
            "unsubscribe_url": f"{os.environ.get('EMAIL_TRACKING_BASE_URL', 'http://localhost:8000')}/unsubscribe/{{tracking_pixel_id}}",
        }
        
        return self.send_from_template(
            template_name="networking",
            to_email=contact.email,
            variables=variables,
            to_name=f"{contact.first_name} {contact.last_name}",
            email_type=email_type,
            contact_id=contact.id,
        )
    
    def send_follow_up(
        self,
        original_email_log: EmailLog,
        follow_up_message: str,
        reference_topic: str,
    ) -> EmailLog:
        """Send a follow-up email to a previous email."""
        variables = {
            "contact_first_name": original_email_log.to_name or "Hiring Manager",
            "reference_topic": reference_topic,
            "follow_up_message": follow_up_message,
            "sender_name": "Sumit Yadav",
            "sender_email": "sumitrao9991@gmail.com",
            "sender_linkedin": "https://linkedin.com/in/sumit-yadav",
            "unsubscribe_url": f"{os.environ.get('EMAIL_TRACKING_BASE_URL', 'http://localhost:8000')}/unsubscribe/{{tracking_pixel_id}}",
        }
        
        return self.send_from_template(
            template_name="follow_up",
            to_email=original_email_log.to_email,
            variables=variables,
            to_name=original_email_log.to_name,
            email_type=EmailType.FOLLOW_UP,
            contact_id=original_email_log.contact_id,
            application_id=original_email_log.application_id,
        )


class EmailOutreachManager:
    """High-level manager for email outreach campaigns."""
    
    def __init__(self, db: Session):
        self.db = db
        self.email_service = EmailService(db)
    
    def create_campaign(
        self,
        name: str,
        email_type: EmailType,
        template_name: str,
        subject_template: str,
        body_html_template: str,
        body_text_template: str,
        from_email: str,
        from_name: Optional[str] = None,
        reply_to: Optional[str] = None,
        daily_limit: int = 100,
        delay_between_sends: int = 30,
        track_opens: bool = True,
        track_clicks: bool = True,
    ) -> EmailCampaign:
        """Create a new email campaign."""
        campaign = EmailCampaign(
            name=name,
            email_type=email_type.value,
            template_name=template_name,
            subject_template=subject_template,
            body_html_template=body_html_template,
            body_text_template=body_text_template,
            from_email=from_email,
            from_name=from_name,
            reply_to=reply_to,
            daily_limit=daily_limit,
            delay_between_sends=delay_between_sends,
            track_opens=track_opens,
            track_clicks=track_clicks,
        )
        self.db.add(campaign)
        self.db.commit()
        return campaign
    
    def add_contact(
        self,
        email: str,
        first_name: str,
        last_name: str,
        company: Optional[str] = None,
        title: Optional[str] = None,
        linkedin_url: Optional[str] = None,
        source: str = "manual",
        source_url: Optional[str] = None,
        notes: Optional[str] = None,
        tags: Optional[List[str]] = None,
        consent_given: bool = False,
    ) -> Contact:
        """Add a new contact for outreach."""
        # Check if contact exists
        existing = self.db.query(Contact).filter(Contact.email == email).first()
        if existing:
            return existing
        
        contact = Contact(
            email=email,
            first_name=first_name,
            last_name=last_name,
            company=company,
            title=title,
            linkedin_url=linkedin_url,
            source=source,
            source_url=source_url,
            notes=notes,
            tags=str(tags) if tags else None,
            consent_given=consent_given,
            consent_date=datetime.utcnow() if consent_given else None,
            unsubscribe_token=uuid.uuid4().hex[:32],
        )
        self.db.add(contact)
        self.db.commit()
        return contact
    
    def send_campaign_to_contacts(
        self,
        campaign_id: uuid.UUID,
        contact_ids: List[uuid.UUID],
        variables_per_contact: Dict[uuid.UUID, Dict[str, Any]],
    ) -> List[EmailLog]:
        """Send campaign emails to a list of contacts."""
        campaign = self.db.query(EmailCampaign).filter(EmailCampaign.id == campaign_id).first()
        if not campaign:
            raise ValueError("Campaign not found")
        
        campaign.status = "active"
        campaign.started_at = datetime.utcnow()
        campaign.total_recipients = len(contact_ids)
        self.db.commit()
        
        sent_emails = []
        
        for contact_id in contact_ids:
            contact = self.db.query(Contact).filter(Contact.id == contact_id).first()
            if not contact or contact.unsubscribed_at:
                continue
            
            # Check daily limit
            if self.email_service.daily_sent >= campaign.daily_limit:
                logger.warning(f"Daily limit reached ({campaign.daily_limit}), pausing campaign")
                campaign.status = "paused"
                self.db.commit()
                break
            
            # Get variables for this contact
            variables = variables_per_contact.get(contact_id, {})
            variables.update({
                "contact_first_name": contact.first_name,
                "contact_last_name": contact.last_name,
                "contact_company": contact.company,
                "contact_title": contact.title,
                "unsubscribe_url": f"{os.environ.get('EMAIL_TRACKING_BASE_URL', 'http://localhost:8000')}/unsubscribe/{{tracking_pixel_id}}",
            })
            
            try:
                email_log = self.email_service.send_from_template(
                    template_name=campaign.template_name,
                    to_email=contact.email,
                    variables=variables,
                    to_name=f"{contact.first_name} {contact.last_name}",
                    from_email=campaign.from_email,
                    from_name=campaign.from_name,
                    reply_to=campaign.reply_to,
                    email_type=EmailType(campaign.email_type),
                    campaign_id=campaign.id,
                    contact_id=contact.id,
                    track_opens=campaign.track_opens,
                    track_clicks=campaign.track_clicks,
                )
                sent_emails.append(email_log)
                
                # Delay between sends
                time.sleep(campaign.delay_between_sends)
                
            except Exception as e:
                logger.error(f"Failed to send to {contact.email}: {e}")
                campaign.failed_count += 1
                self.db.commit()
        
        campaign.status = "completed" if campaign.failed_count == 0 else "completed_with_errors"
        campaign.completed_at = datetime.utcnow()
        self.db.commit()
        
        return sent_emails
    
    def get_campaign_stats(self, campaign_id: uuid.UUID) -> Dict[str, Any]:
        """Get statistics for a campaign."""
        campaign = self.db.query(EmailCampaign).filter(EmailCampaign.id == campaign_id).first()
        if not campaign:
            return {}
        
        emails = self.db.query(EmailLog).filter(EmailLog.campaign_id == campaign_id).all()
        
        return {
            "campaign_id": str(campaign_id),
            "name": campaign.name,
            "status": campaign.status,
            "total_recipients": campaign.total_recipients,
            "sent": campaign.sent_count,
            "failed": campaign.failed_count,
            "delivered": len([e for e in emails if e.status in [EmailStatus.SENT.value, EmailStatus.DELIVERED.value, EmailStatus.OPENED.value, EmailStatus.CLICKED.value, EmailStatus.REPLIED.value]]),
            "opened": len([e for e in emails if e.opened_at]),
            "clicked": len([e for e in emails if e.clicked_at]),
            "replied": len([e for e in emails if e.replied_at]),
            "bounced": len([e for e in emails if e.status == EmailStatus.BOUNCED.value]),
            "open_rate": round(len([e for e in emails if e.opened_at]) / max(campaign.sent_count, 1) * 100, 2),
            "click_rate": round(len([e for e in emails if e.clicked_at]) / max(campaign.sent_count, 1) * 100, 2),
            "reply_rate": round(len([e for e in emails if e.replied_at]) / max(campaign.sent_count, 1) * 100, 2),
        }
    
    def schedule_follow_ups(self, days_after: int = 7):
        """Schedule follow-up emails for sent emails without replies."""
        # Find emails sent but not replied to
        cutoff = datetime.utcnow() - timedelta(days=days_after)
        emails = self.db.query(EmailLog).filter(
            EmailLog.sent_at <= cutoff,
            EmailLog.replied_at.is_(None),
            EmailLog.status.in_([EmailStatus.SENT.value, EmailStatus.DELIVERED.value, EmailStatus.OPENED.value]),
            EmailLog.email_type.in_([EmailType.JOB_APPLICATION.value, EmailType.NETWORKING.value]),
        ).all()
        
        for email in emails:
            # Check if follow-up already sent
            followup_exists = self.db.query(EmailLog).filter(
                EmailLog.contact_id == email.contact_id,
                EmailLog.application_id == email.application_id,
                EmailLog.email_type == EmailType.FOLLOW_UP.value,
                EmailLog.sent_at > email.sent_at,
            ).first()
            
            if not followup_exists and email.contact_id:
                contact = self.db.query(Contact).filter(Contact.id == email.contact_id).first()
                if contact and not contact.unsubscribed_at:
                    # Schedule follow-up
                    self.email_service.send_follow_up(
                        original_email_log=email,
                        follow_up_message="I wanted to follow up on my previous email. I'm still very interested and would appreciate any update.",
                        reference_topic=email.subject,
                    )


# Pydantic models for API
class EmailSendRequest(BaseModel):
    to_email: EmailStr
    to_name: Optional[str] = None
    subject: str
    body_html: str
    body_text: str
    from_email: Optional[EmailStr] = None
    from_name: Optional[str] = None
    reply_to: Optional[EmailStr] = None
    cc: Optional[List[EmailStr]] = None
    bcc: Optional[List[EmailStr]] = None
    email_type: EmailType = EmailType.CUSTOM
    application_id: Optional[str] = None
    contact_id: Optional[str] = None
    track_opens: bool = True
    track_clicks: bool = True


class EmailTemplateRequest(BaseModel):
    template_name: str
    to_email: EmailStr
    variables: Dict[str, Any]
    to_name: Optional[str] = None
    from_email: Optional[EmailStr] = None
    from_name: Optional[str] = None
    reply_to: Optional[EmailStr] = None
    email_type: EmailType = EmailType.CUSTOM
    application_id: Optional[str] = None
    contact_id: Optional[str] = None


class CampaignCreateRequest(BaseModel):
    name: str
    email_type: EmailType
    template_name: str
    subject_template: str
    body_html_template: str
    body_text_template: str
    from_email: EmailStr
    from_name: Optional[str] = None
    reply_to: Optional[EmailStr] = None
    daily_limit: int = 100
    delay_between_sends: int = 30
    track_opens: bool = True
    track_clicks: bool = True


class ContactCreateRequest(BaseModel):
    email: EmailStr
    first_name: str
    last_name: str
    company: Optional[str] = None
    title: Optional[str] = None
    linkedin_url: Optional[str] = None
    source: str = "manual"
    source_url: Optional[str] = None
    notes: Optional[str] = None
    tags: Optional[List[str]] = None
    consent_given: bool = False


class JobApplicationEmailRequest(BaseModel):
    to_email: EmailStr
    job_data: Dict[str, Any]
    profile_data: Dict[str, Any]
    resume_path: Optional[str] = None
    cover_letter_path: Optional[str] = None
    contact_id: Optional[str] = None
    application_id: Optional[str] = None