"""Email outreach API endpoints."""

from typing import List, Optional
from uuid import UUID
from datetime import datetime

from fastapi import APIRouter, Depends, HTTPException, BackgroundTasks, Query
from sqlalchemy.orm import Session
from pydantic import EmailStr

from app.database import get_db
from app.email_outreach import (
    EmailService,
    EmailOutreachManager,
    EmailLog,
    EmailCampaign,
    Contact,
    EmailType,
    EmailStatus,
    EmailSendRequest,
    EmailTemplateRequest,
    CampaignCreateRequest,
    ContactCreateRequest,
    JobApplicationEmailRequest,
)

router = APIRouter(prefix="/email", tags=["email-outreach"])


# Email sending endpoints
@router.post("/send", response_model=dict)
def send_email(
    request: EmailSendRequest,
    background_tasks: BackgroundTasks,
    db: Session = Depends(get_db),
):
    """Send a single email."""
    service = EmailService(db)
    
    email_log = service.send_email(
        to_email=request.to_email,
        subject=request.subject,
        body_html=request.body_html,
        body_text=request.body_text,
        to_name=request.to_name,
        from_email=request.from_email,
        from_name=request.from_name,
        reply_to=request.reply_to,
        cc=request.cc,
        bcc=request.bcc,
        email_type=request.email_type,
        application_id=UUID(request.application_id) if request.application_id else None,
        contact_id=UUID(request.contact_id) if request.contact_id else None,
        track_opens=request.track_opens,
        track_clicks=request.track_clicks,
    )
    
    return {
        "success": True,
        "email_id": str(email_log.id),
        "message_id": email_log.message_id,
        "status": email_log.status,
    }


@router.post("/send-template", response_model=dict)
def send_from_template(
    request: EmailTemplateRequest,
    background_tasks: BackgroundTasks,
    db: Session = Depends(get_db),
):
    """Send email using a template."""
    service = EmailService(db)
    
    email_log = service.send_from_template(
        template_name=request.template_name,
        to_email=request.to_email,
        variables=request.variables,
        to_name=request.to_name,
        from_email=request.from_email,
        from_name=request.from_name,
        reply_to=request.reply_to,
        email_type=request.email_type,
        application_id=UUID(request.application_id) if request.application_id else None,
        contact_id=UUID(request.contact_id) if request.contact_id else None,
    )
    
    return {
        "success": True,
        "email_id": str(email_log.id),
        "message_id": email_log.message_id,
        "status": email_log.status,
    }


@router.post("/send-job-application", response_model=dict)
def send_job_application(
    request: JobApplicationEmailRequest,
    background_tasks: BackgroundTasks,
    db: Session = Depends(get_db),
):
    """Send a job application email with resume/cover letter."""
    service = EmailService(db)
    
    email_log = service.send_job_application(
        to_email=request.to_email,
        job_data=request.job_data,
        profile_data=request.profile_data,
        resume_path=request.resume_path,
        cover_letter_path=request.cover_letter_path,
        contact_id=UUID(request.contact_id) if request.contact_id else None,
        application_id=UUID(request.application_id) if request.application_id else None,
    )
    
    return {
        "success": True,
        "email_id": str(email_log.id),
        "message_id": email_log.message_id,
        "status": email_log.status,
    }


# Email log endpoints
@router.get("/logs", response_model=List[dict])
def get_email_logs(
    status: Optional[EmailStatus] = None,
    email_type: Optional[EmailType] = None,
    to_email: Optional[str] = None,
    application_id: Optional[str] = None,
    contact_id: Optional[str] = None,
    campaign_id: Optional[str] = None,
    limit: int = Query(50, le=200),
    offset: int = 0,
    db: Session = Depends(get_db),
):
    """Get email logs with filtering."""
    query = db.query(EmailLog)
    
    if status:
        query = query.filter(EmailLog.status == status.value)
    if email_type:
        query = query.filter(EmailLog.email_type == email_type.value)
    if to_email:
        query = query.filter(EmailLog.to_email.ilike(f"%{to_email}%"))
    if application_id:
        query = query.filter(EmailLog.application_id == UUID(application_id))
    if contact_id:
        query = query.filter(EmailLog.contact_id == UUID(contact_id))
    if campaign_id:
        query = query.filter(EmailLog.campaign_id == UUID(campaign_id))
    
    emails = query.order_by(EmailLog.created_at.desc()).offset(offset).limit(limit).all()
    
    return [
        {
            "id": str(e.id),
            "message_id": e.message_id,
            "to_email": e.to_email,
            "to_name": e.to_name,
            "subject": e.subject,
            "email_type": e.email_type,
            "status": e.status,
            "sent_at": e.sent_at.isoformat() if e.sent_at else None,
            "delivered_at": e.delivered_at.isoformat() if e.delivered_at else None,
            "opened_at": e.opened_at.isoformat() if e.opened_at else None,
            "clicked_at": e.clicked_at.isoformat() if e.clicked_at else None,
            "replied_at": e.replied_at.isoformat() if e.replied_at else None,
            "open_count": e.open_count,
            "click_count": e.click_count,
            "error_message": e.error_message,
            "application_id": str(e.application_id) if e.application_id else None,
            "contact_id": str(e.contact_id) if e.contact_id else None,
            "campaign_id": str(e.campaign_id) if e.campaign_id else None,
            "created_at": e.created_at.isoformat(),
        }
        for e in emails
    ]


@router.get("/logs/{email_id}", response_model=dict)
def get_email_log(email_id: str, db: Session = Depends(get_db)):
    """Get a single email log by ID."""
    email = db.query(EmailLog).filter(EmailLog.id == UUID(email_id)).first()
    if not email:
        raise HTTPException(status_code=404, detail="Email log not found")
    
    return {
        "id": str(email.id),
        "message_id": email.message_id,
        "to_email": email.to_email,
        "to_name": email.to_name,
        "cc_emails": email.cc_emails,
        "bcc_emails": email.bcc_emails,
        "from_email": email.from_email,
        "from_name": email.from_name,
        "reply_to": email.reply_to,
        "subject": email.subject,
        "body_text": email.body_text,
        "body_html": email.body_html,
        "email_type": email.email_type,
        "status": email.status,
        "attachments": email.attachments,
        "sent_at": email.sent_at.isoformat() if email.sent_at else None,
        "delivered_at": email.delivered_at.isoformat() if email.delivered_at else None,
        "opened_at": email.opened_at.isoformat() if email.opened_at else None,
        "clicked_at": email.clicked_at.isoformat() if email.clicked_at else None,
        "replied_at": email.replied_at.isoformat() if email.replied_at else None,
        "open_count": email.open_count,
        "click_count": email.click_count,
        "error_message": email.error_message,
        "retry_count": email.retry_count,
        "application_id": str(email.application_id) if email.application_id else None,
        "contact_id": str(email.contact_id) if email.contact_id else None,
        "campaign_id": str(email.campaign_id) if email.campaign_id else None,
        "meta": email.meta,
        "created_at": email.created_at.isoformat(),
        "updated_at": email.updated_at.isoformat(),
    }


# Campaign endpoints
@router.post("/campaigns", response_model=dict)
def create_campaign(
    request: CampaignCreateRequest,
    db: Session = Depends(get_db),
):
    """Create a new email campaign."""
    manager = EmailOutreachManager(db)
    
    campaign = manager.create_campaign(
        name=request.name,
        email_type=request.email_type,
        template_name=request.template_name,
        subject_template=request.subject_template,
        body_html_template=request.body_html_template,
        body_text_template=request.body_text_template,
        from_email=request.from_email,
        from_name=request.from_name,
        reply_to=request.reply_to,
        daily_limit=request.daily_limit,
        delay_between_sends=request.delay_between_sends,
        track_opens=request.track_opens,
        track_clicks=request.track_clicks,
    )
    
    return {
        "success": True,
        "campaign_id": str(campaign.id),
        "name": campaign.name,
        "status": campaign.status,
    }


@router.get("/campaigns", response_model=List[dict])
def list_campaigns(
    status: Optional[str] = None,
    limit: int = Query(50, le=200),
    offset: int = 0,
    db: Session = Depends(get_db),
):
    """List email campaigns."""
    query = db.query(EmailCampaign)
    
    if status:
        query = query.filter(EmailCampaign.status == status)
    
    campaigns = query.order_by(EmailCampaign.created_at.desc()).offset(offset).limit(limit).all()
    
    return [
        {
            "id": str(c.id),
            "name": c.name,
            "description": c.description,
            "email_type": c.email_type,
            "template_name": c.template_name,
            "status": c.status,
            "daily_limit": c.daily_limit,
            "delay_between_sends": c.delay_between_sends,
            "total_recipients": c.total_recipients,
            "sent_count": c.sent_count,
            "failed_count": c.failed_count,
            "track_opens": c.track_opens,
            "track_clicks": c.track_clicks,
            "created_at": c.created_at.isoformat(),
            "started_at": c.started_at.isoformat() if c.started_at else None,
            "completed_at": c.completed_at.isoformat() if c.completed_at else None,
        }
        for c in campaigns
    ]


@router.get("/campaigns/{campaign_id}", response_model=dict)
def get_campaign(campaign_id: str, db: Session = Depends(get_db)):
    """Get campaign details with stats."""
    manager = EmailOutreachManager(db)
    stats = manager.get_campaign_stats(UUID(campaign_id))
    
    if not stats:
        raise HTTPException(status_code=404, detail="Campaign not found")
    
    return stats


@router.post("/campaigns/{campaign_id}/send", response_model=dict)
def send_campaign(
    campaign_id: str,
    contact_ids: List[str],
    variables_per_contact: dict,
    background_tasks: BackgroundTasks,
    db: Session = Depends(get_db),
):
    """Send campaign to a list of contacts."""
    manager = EmailOutreachManager(db)
    
    sent_emails = manager.send_campaign_to_contacts(
        campaign_id=UUID(campaign_id),
        contact_ids=[UUID(cid) for cid in contact_ids],
        variables_per_contact={UUID(k): v for k, v in variables_per_contact.items()},
    )
    
    return {
        "success": True,
        "sent_count": len(sent_emails),
        "email_ids": [str(e.id) for e in sent_emails],
    }


# Contact endpoints
@router.post("/contacts", response_model=dict)
def create_contact(
    request: ContactCreateRequest,
    db: Session = Depends(get_db),
):
    """Add a new contact for outreach."""
    manager = EmailOutreachManager(db)
    
    contact = manager.add_contact(
        email=request.email,
        first_name=request.first_name,
        last_name=request.last_name,
        company=request.company,
        title=request.title,
        linkedin_url=request.linkedin_url,
        source=request.source,
        source_url=request.source_url,
        notes=request.notes,
        tags=request.tags,
        consent_given=request.consent_given,
    )
    
    return {
        "success": True,
        "contact_id": str(contact.id),
        "email": contact.email,
        "name": f"{contact.first_name} {contact.last_name}",
    }


@router.get("/contacts", response_model=List[dict])
def list_contacts(
    outreach_status: Optional[str] = None,
    company: Optional[str] = None,
    source: Optional[str] = None,
    search: Optional[str] = None,
    limit: int = Query(50, le=200),
    offset: int = 0,
    db: Session = Depends(get_db),
):
    """List contacts with filtering."""
    query = db.query(Contact)
    
    if outreach_status:
        query = query.filter(Contact.outreach_status == outreach_status)
    if company:
        query = query.filter(Contact.company.ilike(f"%{company}%"))
    if source:
        query = query.filter(Contact.source == source)
    if search:
        query = query.filter(
            (Contact.first_name.ilike(f"%{search}%")) |
            (Contact.last_name.ilike(f"%{search}%")) |
            (Contact.email.ilike(f"%{search}%")) |
            (Contact.company.ilike(f"%{search}%"))
        )
    
    contacts = query.order_by(Contact.created_at.desc()).offset(offset).limit(limit).all()
    
    return [
        {
            "id": str(c.id),
            "email": c.email,
            "first_name": c.first_name,
            "last_name": c.last_name,
            "company": c.company,
            "title": c.title,
            "linkedin_url": c.linkedin_url,
            "source": c.source,
            "outreach_status": c.outreach_status,
            "last_contacted_at": c.last_contacted_at.isoformat() if c.last_contacted_at else None,
            "follow_up_count": c.follow_up_count,
            "next_follow_up_at": c.next_follow_up_at.isoformat() if c.next_follow_up_at else None,
            "consent_given": c.consent_given,
            "unsubscribed_at": c.unsubscribed_at.isoformat() if c.unsubscribed_at else None,
            "tags": c.tags,
            "created_at": c.created_at.isoformat(),
        }
        for c in contacts
    ]


@router.get("/contacts/{contact_id}", response_model=dict)
def get_contact(contact_id: str, db: Session = Depends(get_db)):
    """Get contact details."""
    contact = db.query(Contact).filter(Contact.id == UUID(contact_id)).first()
    if not contact:
        raise HTTPException(status_code=404, detail="Contact not found")
    
    return {
        "id": str(contact.id),
        "email": contact.email,
        "first_name": contact.first_name,
        "last_name": contact.last_name,
        "company": contact.company,
        "title": contact.title,
        "location": contact.location,
        "timezone": contact.timezone,
        "linkedin_url": contact.linkedin_url,
        "twitter_handle": contact.twitter_handle,
        "source": contact.source,
        "source_url": contact.source_url,
        "notes": contact.notes,
        "tags": contact.tags,
        "outreach_status": contact.outreach_status,
        "last_contacted_at": contact.last_contacted_at.isoformat() if contact.last_contacted_at else None,
        "next_follow_up_at": contact.next_follow_up_at.isoformat() if contact.next_follow_up_at else None,
        "follow_up_count": contact.follow_up_count,
        "consent_given": contact.consent_given,
        "consent_date": contact.consent_date.isoformat() if contact.consent_date else None,
        "unsubscribed_at": contact.unsubscribed_at.isoformat() if contact.unsubscribed_at else None,
        "created_at": contact.created_at.isoformat(),
        "updated_at": contact.updated_at.isoformat(),
    }


@router.post("/contacts/{contact_id}/unsubscribe")
def unsubscribe_contact(contact_id: str, db: Session = Depends(get_db)):
    """Mark contact as unsubscribed."""
    contact = db.query(Contact).filter(Contact.id == UUID(contact_id)).first()
    if not contact:
        raise HTTPException(status_code=404, detail="Contact not found")
    
    contact.unsubscribed_at = datetime.utcnow()
    contact.outreach_status = "unsubscribed"
    db.commit()
    
    return {"success": True, "message": "Contact unsubscribed"}


# Tracking endpoints (for pixel/click tracking)
@router.get("/track/open/{tracking_id}")
def track_open(tracking_id: str, db: Session = Depends(get_db)):
    """Track email open via pixel."""
    email = db.query(EmailLog).filter(EmailLog.tracking_pixel_id == tracking_id).first()
    if email:
        if not email.opened_at:
            email.opened_at = datetime.utcnow()
        email.open_count += 1
        email.status = EmailStatus.OPENED.value
        db.commit()
    
    # Return 1x1 transparent pixel
    from fastapi.responses import Response
    pixel = b'\x47\x49\x46\x38\x39\x61\x01\x00\x01\x00\x80\x00\x00\xff\xff\xff\x00\x00\x00\x21\xf9\x04\x01\x00\x00\x00\x00\x2c\x00\x00\x00\x00\x01\x00\x01\x00\x00\x02\x02\x44\x01\x00\x3b'
    return Response(content=pixel, media_type="image/gif")


@router.get("/track/click/{tracking_id}")
def track_click(tracking_id: str, url: str, db: Session = Depends(get_db)):
    """Track email click and redirect."""
    email = db.query(EmailLog).filter(EmailLog.tracking_pixel_id == tracking_id).first()
    if email:
        if not email.clicked_at:
            email.clicked_at = datetime.utcnow()
        email.click_count += 1
        email.status = EmailStatus.CLICKED.value
        db.commit()
    
    # Redirect to original URL
    from fastapi.responses import RedirectResponse
    return RedirectResponse(url=url)


@router.get("/unsubscribe/{tracking_id}")
def unsubscribe_page(tracking_id: str, db: Session = Depends(get_db)):
    """Unsubscribe landing page."""
    email = db.query(EmailLog).filter(EmailLog.tracking_pixel_id == tracking_id).first()
    if email and email.contact_id:
        contact = db.query(Contact).filter(Contact.id == email.contact_id).first()
        if contact:
            contact.unsubscribed_at = datetime.utcnow()
            contact.outreach_status = "unsubscribed"
            db.commit()
    
    from fastapi.responses import HTMLResponse
    return HTMLResponse("""
    <html>
    <head><title>Unsubscribed</title></head>
    <body style="font-family: sans-serif; max-width: 600px; margin: 50px auto; padding: 20px;">
        <h1>You've been unsubscribed</h1>
        <p>You will no longer receive emails from this sender.</p>
        <p>If this was a mistake, please contact us directly.</p>
    </body>
    </html>
    """)


# Utility endpoints
@router.post("/schedule-followups")
def schedule_followups(
    days_after: int = 7,
    db: Session = Depends(get_db),
):
    """Schedule follow-up emails for stale conversations."""
    manager = EmailOutreachManager(db)
    manager.schedule_follow_ups(days_after=days_after)
    return {"success": True, "message": "Follow-ups scheduled"}


@router.get("/stats")
def get_email_stats(
    days: int = 30,
    db: Session = Depends(get_db),
):
    """Get email statistics for the last N days."""
    from sqlalchemy import func
    from datetime import timedelta
    
    cutoff = datetime.utcnow() - timedelta(days=days)
    
    total_sent = db.query(func.count(EmailLog.id)).filter(
        EmailLog.sent_at >= cutoff,
        EmailLog.status.in_([EmailStatus.SENT.value, EmailStatus.DELIVERED.value, EmailStatus.OPENED.value, EmailStatus.CLICKED.value, EmailStatus.REPLIED.value])
    ).scalar()
    
    total_opened = db.query(func.count(EmailLog.id)).filter(
        EmailLog.opened_at >= cutoff
    ).scalar()
    
    total_clicked = db.query(func.count(EmailLog.id)).filter(
        EmailLog.clicked_at >= cutoff
    ).scalar()
    
    total_replied = db.query(func.count(EmailLog.id)).filter(
        EmailLog.replied_at >= cutoff
    ).scalar()
    
    total_failed = db.query(func.count(EmailLog.id)).filter(
        EmailLog.status == EmailStatus.FAILED.value,
        EmailLog.sent_at >= cutoff
    ).scalar()
    
    by_type = db.query(
        EmailLog.email_type,
        func.count(EmailLog.id)
    ).filter(
        EmailLog.sent_at >= cutoff
    ).group_by(EmailLog.email_type).all()
    
    return {
        "period_days": days,
        "total_sent": total_sent or 0,
        "total_opened": total_opened or 0,
        "total_clicked": total_clicked or 0,
        "total_replied": total_replied or 0,
        "total_failed": total_failed or 0,
        "open_rate": round((total_opened or 0) / max(total_sent or 1, 1) * 100, 2),
        "click_rate": round((total_clicked or 0) / max(total_sent or 1, 1) * 100, 2),
        "reply_rate": round((total_replied or 0) / max(total_sent or 1, 1) * 100, 2),
        "by_type": {t: c for t, c in by_type},
    }