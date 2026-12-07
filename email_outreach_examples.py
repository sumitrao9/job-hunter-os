#!/usr/bin/env python3
"""
Email Outreach Usage Examples for job-hunter-os

This script demonstrates how to use the email outreach system for:
1. Sending job application emails worldwide
2. Managing networking contacts
3. Running email campaigns
4. Tracking opens/clicks/replies
5. Automated follow-ups

Run with: python email_outreach_examples.py
"""

import os
import sys
from uuid import uuid4
from datetime import datetime, timedelta

# Add backend to path
sys.path.insert(0, os.path.join(os.path.dirname(__file__), 'backend'))

from app.database import SessionLocal, Base, engine
from app.email_outreach import (
    EmailService,
    EmailOutreachManager,
    EmailType,
    Contact,
    EmailCampaign,
    EmailLog,
    EmailStatus,
)
from app.models import Application, Job, Resume

# Create tables
Base.metadata.create_all(bind=engine)

db = SessionLocal()


def setup_smtp_config():
    """Configure SMTP settings via environment variables."""
    # These should be set in your .env file or environment
    os.environ.setdefault("EMAIL_HOST", "smtp.gmail.com")
    os.environ.setdefault("EMAIL_PORT", "587")
    os.environ.setdefault("EMAIL_USER", "your-email@gmail.com")
    os.environ.setdefault("EMAIL_PASSWORD", "your-app-password")  # Use app password for Gmail
    os.environ.setdefault("EMAIL_USE_SSL", "false")
    os.environ.setdefault("EMAIL_TRACKING_BASE_URL", "http://localhost:8000")


def example_1_send_job_application():
    """Example: Send a job application email with resume attachment."""
    print("\n=== Example 1: Send Job Application ===")
    
    service = EmailService(db)
    
    job_data = {
        "title": "Senior Python Engineer",
        "company": "TechCorp Inc",
        "hiring_manager": "Sarah Johnson",
        "id": "TC-2024-042",
        "location": "San Francisco, CA (Remote OK)",
    }
    
    profile_data = {
        "name": "Sumit Yadav",
        "email": "sumitrao9991@gmail.com",
        "phone": "+91-XXXXXXXXXX",
        "linkedin": "https://linkedin.com/in/sumit-yadav",
        "primary_skills": "Python, FastAPI, Django, React, TypeScript, PostgreSQL, Docker",
        "key_projects": "production-grade MCP servers, browser automation tools, full-stack SaaS applications",
    }
    
    # Note: Provide actual paths to your resume and cover letter PDFs
    resume_path = "/path/to/Sumit_Yadav_Resume.pdf"
    cover_letter_path = "/path/to/Sumit_Yadav_Cover_Letter.pdf"
    
    try:
        email_log = service.send_job_application(
            to_email="hiring@techcorp.com",
            job_data=job_data,
            profile_data=profile_data,
            resume_path=resume_path if os.path.exists(resume_path) else None,
            cover_letter_path=cover_letter_path if os.path.exists(cover_letter_path) else None,
        )
        print(f"✓ Job application sent! Email ID: {email_log.id}")
        print(f"  Status: {email_log.status}")
        print(f"  Message-ID: {email_log.message_id}")
    except Exception as e:
        print(f"✗ Failed to send: {e}")


def example_2_create_contact_and_network():
    """Example: Add a contact and send a networking email."""
    print("\n=== Example 2: Networking Outreach ===")
    
    manager = EmailOutreachManager(db)
    
    # Add a contact (human only, per policy)
    contact = manager.add_contact(
        email="engineering-lead@startup.io",
        first_name="Alex",
        last_name="Chen",
        company="Startup.io",
        title="Engineering Lead",
        linkedin_url="https://linkedin.com/in/alexchen",
        source="linkedin",
        source_url="https://linkedin.com/in/alexchen",
        notes="Met at PyCon 2024, interested in browser automation",
        tags=["python", "browser-automation", "mcp", "networking"],
        consent_given=True,  # Important: only contact people who've consented
    )
    print(f"✓ Contact created: {contact.first_name} {contact.last_name} ({contact.email})")
    
    # Send networking email
    service = EmailService(db)
    
    try:
        email_log = service.send_networking_email(
            contact=contact,
            template_variables={
                "sender_name": "Sumit Yadav",
                "sender_email": "sumitrao9991@gmail.com",
                "sender_linkedin": "https://linkedin.com/in/sumit-yadav",
                "opening_line": "I came across your profile and was impressed by your work leading engineering at Startup.io.",
                "body_content": "I'm building browser automation MCP servers (hound, zlibrary-mcp) and would love to connect with fellow engineers in this space. Your experience with scaling engineering teams is particularly relevant to what I'm working on.",
                "closing_line": "Would you be open to a brief 15-min call to exchange ideas?",
            },
            email_type=EmailType.NETWORKING,
        )
        print(f"✓ Networking email sent! Email ID: {email_log.id}")
    except Exception as e:
        print(f"✗ Failed to send: {e}")


def example_3_create_and_run_campaign():
    """Example: Create an email campaign and send to multiple contacts."""
    print("\n=== Example 3: Email Campaign ===")
    
    manager = EmailOutreachManager(db)
    
    # Create campaign
    campaign = manager.create_campaign(
        name="MCP Server Outreach - Q1 2025",
        email_type=EmailType.NETWORKING,
        template_name="networking",
        subject_template="Connecting: Browser Automation & MCP Servers",
        body_html_template="""
        <p>Hi {{ contact_first_name }},</p>
        <p>{{ opening_line }}</p>
        <p>{{ body_content }}</p>
        <p>{{ closing_line }}</p>
        <p>Best regards,<br>{{ sender_name }}<br>{{ sender_email }}</p>
        """,
        body_text_template="""
        Hi {{ contact_first_name }},
        
        {{ opening_line }}
        
        {{ body_content }}
        
        {{ closing_line }}
        
        Best regards,
        {{ sender_name }}
        {{ sender_email }}
        """,
        from_email="sumitrao9991@gmail.com",
        from_name="Sumit Yadav",
        reply_to="sumitrao9991@gmail.com",
        daily_limit=50,  # Respect rate limits
        delay_between_sends=60,  # 1 minute between sends
        track_opens=True,
        track_clicks=True,
    )
    print(f"✓ Campaign created: {campaign.name} (ID: {campaign.id})")
    
    # Add multiple contacts
    contacts_data = [
        {
            "email": "cto@company1.com",
            "first_name": "Jane",
            "last_name": "Smith",
            "company": "Company1",
            "title": "CTO",
            "source": "linkedin",
        },
        {
            "email": "vp-engineering@company2.com",
            "first_name": "Bob",
            "last_name": "Wilson",
            "company": "Company2",
            "title": "VP Engineering",
            "source": "referral",
        },
    ]
    
    contact_ids = []
    for cdata in contacts_data:
        contact = manager.add_contact(
            email=cdata["email"],
            first_name=cdata["first_name"],
            last_name=cdata["last_name"],
            company=cdata["company"],
            title=cdata["title"],
            source=cdata["source"],
            consent_given=True,
        )
        contact_ids.append(contact.id)
    
    print(f"✓ Added {len(contact_ids)} contacts")
    
    # Send campaign (variables per contact for personalization)
    variables_per_contact = {
        contact_ids[0]: {
            "opening_line": "I've been following Company1's work in AI infrastructure.",
            "body_content": "Your recent blog post on scaling Python services resonated with my work on MCP servers.",
            "closing_line": "Would love to connect and discuss potential collaboration.",
        },
        contact_ids[1]: {
            "opening_line": "I was referred to you by a mutual connection.",
            "body_content": "I'm building browser automation tools for AI agents and would value your perspective.",
            "closing_line": "Open to a quick chat if you're available.",
        },
    }
    
    try:
        sent_emails = manager.send_campaign_to_contacts(
            campaign_id=campaign.id,
            contact_ids=contact_ids,
            variables_per_contact=variables_per_contact,
        )
        print(f"✓ Campaign sent! {len(sent_emails)} emails delivered")
    except Exception as e:
        print(f"✗ Campaign failed: {e}")


def example_4_track_engagement():
    """Example: Check email engagement statistics."""
    print("\n=== Example 4: Engagement Tracking ===")
    
    manager = EmailOutreachManager(db)
    
    # Get campaign stats
    # Replace with actual campaign ID
    campaign_id = "your-campaign-id-here"
    
    try:
        stats = manager.get_campaign_stats(campaign_id)
        print(f"Campaign Stats:")
        print(f"  Sent: {stats.get('sent', 0)}")
        print(f"  Delivered: {stats.get('delivered', 0)}")
        print(f"  Opened: {stats.get('opened', 0)} ({stats.get('open_rate', 0)}%)")
        print(f"  Clicked: {stats.get('clicked', 0)} ({stats.get('click_rate', 0)}%)")
        print(f"  Replied: {stats.get('replied', 0)} ({stats.get('reply_rate', 0)}%)")
        print(f"  Bounced: {stats.get('bounced', 0)}")
    except Exception as e:
        print(f"  (No campaign data yet: {e})")
    
    # Get overall stats
    from app.email_outreach import EmailService
    service = EmailService(db)
    
    # Query recent emails
    recent = db.query(EmailLog).filter(
        EmailLog.sent_at >= datetime.utcnow() - timedelta(days=7)
    ).order_by(EmailLog.sent_at.desc()).limit(10).all()
    
    print(f"\nRecent emails (last 7 days): {len(recent)}")
    for email in recent:
        print(f"  - {email.to_email}: {email.subject[:50]}... [{email.status}]")
        if email.opened_at:
            print(f"    Opened: {email.opened_at}, Clicks: {email.click_count}")


def example_5_automated_followups():
    """Example: Schedule automated follow-ups."""
    print("\n=== Example 5: Automated Follow-ups ===")
    
    manager = EmailOutreachManager(db)
    
    # Schedule follow-ups for emails sent 7+ days ago without replies
    manager.schedule_follow_ups(days_after=7)
    print("✓ Follow-ups scheduled for stale conversations")
    
    # Manual follow-up for a specific email
    # email_log = db.query(EmailLog).filter(EmailLog.id == "some-id").first()
    # if email_log:
    #     service = EmailService(db)
    #     service.send_follow_up(
    #         original_email_log=email_log,
    #         follow_up_message="Just checking in - I'm still very interested in connecting.",
    #         reference_topic=email_log.subject,
    #     )


def example_6_worldwide_sending_tips():
    """Example: Best practices for worldwide email sending."""
    print("\n=== Example 6: Worldwide Sending Best Practices ===")
    
    tips = [
        "1. Use a reputable email service (SendGrid, Mailgun, AWS SES) for high volume",
        "2. Warm up new domains/IPs gradually (start with 50/day, increase slowly)",
        "3. Set up SPF, DKIM, DMARC records for your domain",
        "4. Respect timezone - send during business hours in recipient's timezone",
        "5. Include unsubscribe link in every email (legal requirement: CAN-SPAM, GDPR)",
        "6. Only email people who have given consent (opt-in)",
        "7. Monitor bounce rates - keep under 2%",
        "8. Monitor spam complaints - keep under 0.1%",
        "9. Use dedicated IP for high-volume sending",
        "10. Segment by geography for better deliverability",
        "11. Test with seed lists before major campaigns",
        "12. Keep email lists clean - remove bounces/unsubscribes immediately",
    ]
    
    for tip in tips:
        print(f"  {tip}")


def example_7_integration_with_job_applications():
    """Example: Integrate email outreach with job application flow."""
    print("\n=== Example 7: Job Application Integration ===")
    
    # This shows how to tie email sending to application status changes
    
    # When application status changes to "applied"
    def on_application_submitted(application_id: str):
        """Triggered when an application is submitted."""
        app = db.query(Application).filter(Application.id == application_id).first()
        if not app:
            return
        
        job = db.query(Job).filter(Job.id == app.job_id).first()
        if not job:
            return
        
        # Find hiring manager contact
        contact = db.query(Contact).filter(
            Contact.company == job.company,
            Contact.consent_given == True,
        ).first()
        
        if contact:
            service = EmailService(db)
            service.send_job_application(
                to_email=contact.email,
                job_data={
                    "title": job.title,
                    "company": job.company,
                    "hiring_manager": f"{contact.first_name} {contact.last_name}",
                    "id": job.id,
                },
                profile_data={
                    "name": "Sumit Yadav",
                    "email": "sumitrao9991@gmail.com",
                    "linkedin": "https://linkedin.com/in/sumit-yadav",
                    "primary_skills": "Python, FastAPI, Django, React, TypeScript",
                    "key_projects": "MCP servers, browser automation, full-stack apps",
                },
                application_id=app.id,
                contact_id=contact.id,
            )
            print(f"✓ Application confirmation sent to {contact.email}")


def main():
    """Run all examples."""
    print("=" * 60)
    print("Email Outreach System - Usage Examples")
    print("=" * 60)
    
    setup_smtp_config()
    
    # Check if SMTP is configured
    if os.environ.get("EMAIL_USER") == "your-email@gmail.com":
        print("\n⚠️  WARNING: SMTP not configured!")
        print("   Set EMAIL_HOST, EMAIL_PORT, EMAIL_USER, EMAIL_PASSWORD in .env")
        print("   Examples will show structure but won't actually send emails.\n")
    
    # Run examples (comment out ones you don't want to run)
    example_1_send_job_application()
    example_2_create_contact_and_network()
    example_3_create_and_run_campaign()
    example_4_track_engagement()
    example_5_automated_followups()
    example_6_worldwide_sending_tips()
    example_7_integration_with_job_applications()
    
    print("\n" + "=" * 60)
    print("Examples completed!")
    print("=" * 60)
    
    # API Endpoints Summary
    print("\n📡 API Endpoints Available:")
    print("  POST   /api/email/send                    - Send single email")
    print("  POST   /api/email/send-template           - Send from template")
    print("  POST   /api/email/send-job-application    - Send job application")
    print("  GET    /api/email/logs                    - List email logs")
    print("  GET    /api/email/logs/{id}               - Get email details")
    print("  POST   /api/email/campaigns               - Create campaign")
    print("  GET    /api/email/campaigns               - List campaigns")
    print("  GET    /api/email/campaigns/{id}          - Campaign stats")
    print("  POST   /api/email/campaigns/{id}/send     - Send campaign")
    print("  POST   /api/email/contacts                - Add contact")
    print("  GET    /api/email/contacts                - List contacts")
    print("  GET    /api/email/track/open/{id}         - Open tracking pixel")
    print("  GET    /api/email/track/click/{id}        - Click tracking")
    print("  GET    /api/email/unsubscribe/{id}        - Unsubscribe page")
    print("  POST   /api/email/schedule-followups      - Schedule follow-ups")
    print("  GET    /api/email/stats                   - Email statistics")


if __name__ == "__main__":
    main()