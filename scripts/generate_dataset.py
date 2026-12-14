import json
from pathlib import Path
import docx
from fpdf import FPDF


def create_docx_file(path: Path, title: str, sections: list[tuple[str, str, list[list[str]] | None]]) -> None:
    """Creates a realistic DOCX document with headings, paragraphs, and optional tables."""
    doc = docx.Document()
    doc.add_heading(title, level=1)
    for heading, body, table_data in sections:
        doc.add_heading(heading, level=2)
        if body:
            doc.add_paragraph(body)
        if table_data:
            table = doc.add_table(rows=len(table_data), cols=len(table_data[0]))
            table.style = "Table Grid"
            for r_idx, row in enumerate(table_data):
                for c_idx, val in enumerate(row):
                    table.cell(r_idx, c_idx).text = val
    doc.save(str(path))


def create_pdf_file(path: Path, title: str, sections: list[tuple[str, str]]) -> None:
    """Creates a clean, extractable PDF document with numbered section headings."""
    pdf = FPDF()
    pdf.set_auto_page_break(auto=True, margin=15)
    pdf.add_page()
    pdf.set_font("Helvetica", "B", 16)
    pdf.cell(0, 10, title, ln=True)
    pdf.ln(4)

    for sec_heading, body in sections:
        pdf.set_font("Helvetica", "B", 12)
        pdf.cell(0, 8, sec_heading, ln=True)
        pdf.set_font("Helvetica", "", 10)
        pdf.multi_cell(0, 6, body)
        pdf.ln(3)

    pdf.output(str(path))


def generate_all() -> None:
    docs_dir = Path("data/docs")
    evals_dir = Path("evals")
    docs_dir.mkdir(parents=True, exist_ok=True)
    evals_dir.mkdir(parents=True, exist_ok=True)

    metadata: dict[str, dict] = {}

    # 1. Markdown Documents (20 files across HR, Engineering, Finance, Legal, Executive)
    md_docs = [
        (
            "hr_travel_policy.md",
            {
                "doc_id": "hr_travel_policy",
                "title": "Travel and Expense Policy",
                "department": "hr",
                "sensitivity": "internal",
                "allowed_roles": ["intern", "employee", "manager", "finance", "hr", "legal", "executive"],
            },
            """# Travel and Expense Policy

## Overview
All company-sponsored travel must be pre-approved by a direct manager at least 7 days before departure.

## Meals
Employees can claim up to $75 per day for meals during domestic business travel. Alcohol and entertainment expenses are strictly non-reimbursable.

| Meal Type | Maximum Reimbursement | Receipt Required |
| --- | --- | --- |
| Breakfast | $15 | Yes |
| Lunch | $25 | Yes |
| Dinner | $35 | Yes |

## Lodging
Standard hotel bookings are capped at $220 per night in Tier-1 cities and $160 per night in Tier-2 cities.
""",
        ),
        (
            "hr_leave_policy.md",
            {
                "doc_id": "hr_leave_policy",
                "title": "Annual Leave and PTO Policy",
                "department": "hr",
                "sensitivity": "internal",
                "allowed_roles": ["intern", "employee", "manager", "finance", "hr", "legal", "executive"],
            },
            """# Annual Leave and PTO Policy

## Paid Time Off
Full-time employees accrue 22 days of Paid Time Off (PTO) per calendar year. Unused PTO up to 5 days may carry over to Q1 of the following year.

## Intern Leave Rules
Interns receive 1 paid personal day per month of internship duration and are eligible for all public company holidays.

## Sick Leave
All staff receive 10 days of paid sick leave annually. A medical note is required for absences exceeding 3 consecutive working days.
""",
        ),
        (
            "hr_remote_work.md",
            {
                "doc_id": "hr_remote_work",
                "title": "Hybrid and Remote Work Guidelines",
                "department": "hr",
                "sensitivity": "internal",
                "allowed_roles": ["intern", "employee", "manager", "finance", "hr", "legal", "executive"],
            },
            """# Hybrid and Remote Work Guidelines

## Core Collaboration Hours
All remote and hybrid team members must be available on Slack and video calls during core collaboration hours from 10:00 AM to 3:00 PM UTC.

## Home Office Stipend
Full-time employees receive a one-time $600 home office equipment stipend after completing their 90-day probation period. Interns are provided a company laptop on loan.
""",
        ),
        (
            "hr_performance_review.md",
            {
                "doc_id": "hr_performance_review",
                "title": "Performance Review and Promotion Framework",
                "department": "hr",
                "sensitivity": "confidential",
                "allowed_roles": ["manager", "hr", "executive"],
            },
            """# Performance Review and Promotion Framework

## Calibration Cycle
Performance calibration takes place twice a year in June and December. Ratings follow a 4-point scale: Needs Improvement, Meets Expectations, Exceeds Expectations, and Role Model.

## Merit Increase Bands
Employees rated Exceeds Expectations are eligible for an 8% to 12% base salary increase. Role Model ratings qualify for a 15% base increase plus equity refreshers.
""",
        ),
        (
            "hr_intern_handbook.md",
            {
                "doc_id": "hr_intern_handbook",
                "title": "Internship Program Handbook",
                "department": "hr",
                "sensitivity": "public",
                "allowed_roles": ["intern", "employee", "manager", "hr", "executive"],
            },
            """# Internship Program Handbook

## Mentorship and Check-ins
Every intern is paired with a dedicated mentor and attends weekly 30-minute 1:1 progress reviews.

## Conversion Timeline
Final return-offer evaluations are submitted by managers 2 weeks prior to the internship end date.
""",
        ),
        (
            "eng_incident_response.md",
            {
                "doc_id": "eng_incident_response",
                "title": "Production Incident Response Runbook",
                "department": "engineering",
                "sensitivity": "internal",
                "allowed_roles": ["intern", "employee", "manager", "executive"],
            },
            """# Production Incident Response Runbook

## Severity Levels
| Severity | Definition | Initial Response SLA |
| --- | --- | --- |
| SEV-1 | Complete production outage or data loss risk | 15 minutes |
| SEV-2 | Major feature degradation affecting >20% users | 30 minutes |
| SEV-3 | Minor bug with documented workaround | 4 business hours |

## Postmortem Policy
Every SEV-1 and SEV-2 incident requires a blameless postmortem published within 48 hours of resolution.
""",
        ),
        (
            "eng_deployment_guide.md",
            {
                "doc_id": "eng_deployment_guide",
                "title": "CI/CD and Production Deployment Standard",
                "department": "engineering",
                "sensitivity": "internal",
                "allowed_roles": ["intern", "employee", "manager", "executive"],
            },
            """# CI/CD and Production Deployment Standard

## Pull Request Gates
All pull requests targeting main require at least 2 peer approvals, 85% unit test coverage, and passing security scans.

## Deployment Freeze
Production deployments are frozen every Friday after 14:00 UTC unless approved by the VP of Engineering for an emergency hotfix.
""",
        ),
        (
            "eng_api_security.md",
            {
                "doc_id": "eng_api_security",
                "title": "API Authentication and Key Rotation Standard",
                "department": "engineering",
                "sensitivity": "confidential",
                "allowed_roles": ["employee", "manager", "executive"],
            },
            """# API Authentication and Key Rotation Standard

## Token Lifetimes
Access JWTs expire after 15 minutes. Refresh tokens expire after 7 days and use single-use rotation stored in Redis.

## Secret Rotation
All production database credentials and third-party API keys must be rotated every 90 days via AWS Secrets Manager.
""",
        ),
        (
            "eng_architecture_rfc.md",
            {
                "doc_id": "eng_architecture_rfc",
                "title": "RFC-014: Vector Search and RAG Infrastructure",
                "department": "engineering",
                "sensitivity": "internal",
                "allowed_roles": ["intern", "employee", "manager", "executive"],
            },
            """# RFC-014: Vector Search and RAG Infrastructure

## Storage Layer
Internal knowledge indexing uses ChromaDB with cosine similarity paired with in-memory BM25 lexical scoring fused via Reciprocal Rank Fusion (k=60).

## Latency Budget
End-to-end retrieval latency must remain under 100 milliseconds at p95 for corpora up to 50,000 chunks.
""",
        ),
        (
            "eng_oncall_rotation.md",
            {
                "doc_id": "eng_oncall_rotation",
                "title": "Engineering On-Call Compensation and Rotation",
                "department": "engineering",
                "sensitivity": "internal",
                "allowed_roles": ["employee", "manager", "hr", "finance", "executive"],
            },
            """# Engineering On-Call Compensation and Rotation

## Rotation Schedule
Primary and secondary on-call shifts run for 7 consecutive days starting Monday at 09:00 UTC.

## Stipend
Engineers on primary on-call duty receive a flat $450 weekly stipend regardless of incident volume.
""",
        ),
        (
            "fin_q3_revenue_report.md",
            {
                "doc_id": "fin_q3_revenue_report",
                "title": "Q3 Financial Results and Revenue Breakdown",
                "department": "finance",
                "sensitivity": "restricted",
                "allowed_roles": ["finance", "executive"],
            },
            """# Q3 Financial Results and Revenue Breakdown

## Top-Line Revenue
Total Q3 revenue reached $48.6 million, representing a 24% year-over-year increase driven by enterprise annual contracts.

## Regional Split
| Region | Q3 Revenue | YoY Growth |
| --- | --- | --- |
| North America | $29.1M | +21% |
| Europe | $13.5M | +28% |
| APAC | $6.0M | +31% |

## Operating Margin
Q3 GAAP operating margin improved to 18.4%, up from 14.1% in Q2.
""",
        ),
        (
            "fin_procurement_policy.md",
            {
                "doc_id": "fin_procurement_policy",
                "title": "Software Procurement and Vendor Approval Policy",
                "department": "finance",
                "sensitivity": "internal",
                "allowed_roles": ["employee", "manager", "finance", "legal", "executive"],
            },
            """# Software Procurement and Vendor Approval Policy

## Approval Thresholds
Purchases under $1,000 require department manager approval. Software contracts between $1,000 and $25,000 require Finance Director sign-off and Security review. Any contract above $25,000 requires CFO approval.
""",
        ),
        (
            "fin_budget_fy26.md",
            {
                "doc_id": "fin_budget_fy26",
                "title": "FY26 Departmental Operating Budgets",
                "department": "finance",
                "sensitivity": "restricted",
                "allowed_roles": ["finance", "executive"],
            },
            """# FY26 Departmental Operating Budgets

## Annual Allocations
Engineering R&D is allocated $18.2 million for FY26, Sales and Marketing is allocated $14.5 million, and General & Administrative is capped at $6.8 million.

## Cloud Infrastructure Cap
Total cloud hosting expenditure across AWS and vector database providers is budgeted at $210,000 per month.
""",
        ),
        (
            "fin_payroll_schedule.md",
            {
                "doc_id": "fin_payroll_schedule",
                "title": "Payroll Processing and Reimbursement Schedule",
                "department": "finance",
                "sensitivity": "internal",
                "allowed_roles": ["intern", "employee", "manager", "finance", "hr", "executive"],
            },
            """# Payroll Processing and Reimbursement Schedule

## Pay Dates
Salaries and intern stipends are disbursed on the last business day of each calendar month via direct ACH bank transfer.

## Expense Cutoff
Approved expense claims submitted by the 20th of the month are reimbursed in that month's payroll cycle.
""",
        ),
        (
            "fin_pricing_tiers.md",
            {
                "doc_id": "fin_pricing_tiers",
                "title": "Enterprise SaaS Pricing and Discount Matrix",
                "department": "finance",
                "sensitivity": "confidential",
                "allowed_roles": ["manager", "finance", "executive"],
            },
            """# Enterprise SaaS Pricing and Discount Matrix

## Standard List Prices
Starter plan is priced at $499/month, Growth at $1,499/month, and Enterprise custom deployments start at $4,500/month.

## Discount Authority
Account executives may offer up to 10% discount without approval. Discounts between 11% and 20% require VP of Sales and Finance approval.
""",
        ),
        (
            "legal_nda_guidelines.md",
            {
                "doc_id": "legal_nda_guidelines",
                "title": "Non-Disclosure Agreement (NDA) Execution Policy",
                "department": "legal",
                "sensitivity": "internal",
                "allowed_roles": ["employee", "manager", "finance", "hr", "legal", "executive"],
            },
            """# Non-Disclosure Agreement (NDA) Execution Policy

## Mutual NDA Requirement
A signed Mutual NDA must be on file before sharing product roadmaps, architecture diagrams, or pricing proposals with any external party.

## Standard Term
Our standard Mutual NDA carries a confidentiality survival period of 3 years from the date of disclosure.
""",
        ),
        (
            "legal_gdpr_retention.md",
            {
                "doc_id": "legal_gdpr_retention",
                "title": "GDPR and Customer Data Retention Schedule",
                "department": "legal",
                "sensitivity": "internal",
                "allowed_roles": ["employee", "manager", "legal", "executive"],
            },
            """# GDPR and Customer Data Retention Schedule

## Deletion SLA
Verified GDPR right-to-erasure requests must be completed across primary databases within 14 days and purged from encrypted backups within 30 days.

## Audit Logs
Security access logs are retained for 365 days to satisfy SOC 2 Type II compliance controls.
""",
        ),
        (
            "legal_ip_assignment.md",
            {
                "doc_id": "legal_ip_assignment",
                "title": "Intellectual Property and Open Source Contribution Policy",
                "department": "legal",
                "sensitivity": "internal",
                "allowed_roles": ["intern", "employee", "manager", "legal", "executive"],
            },
            """# Intellectual Property and Open Source Contribution Policy

## Work Product Ownership
All software, inventions, and documentation created using company resources or during working hours belong exclusively to the company.

## Open Source Dependencies
Engineers may use MIT, Apache-2.0, and BSD licensed libraries freely. GPL-3.0 and AGPL dependencies require prior Legal review.
""",
        ),
        (
            "legal_litigation_hold.md",
            {
                "doc_id": "legal_litigation_hold",
                "title": "Active Litigation Hold Notice LH-2026-04",
                "department": "legal",
                "sensitivity": "restricted",
                "allowed_roles": ["legal", "executive"],
            },
            """# Active Litigation Hold Notice LH-2026-04

## Preservation Scope
All email, Slack, and contract records related to vendor Acme Cloud Services between January 2024 and August 2026 are under mandatory legal preservation hold. Auto-deletion policies are suspended for these custodians.
""",
        ),
        # Edge-case document: NO entry in metadata.json -> tests fail-safe default ('executive' only)!
        (
            "exec_ma_project_apollo.md",
            None,
            """# Project Apollo: Confidential Acquisition Memo

## Target Valuation
The board has authorized an indicative offer of $115 million to acquire CloudMetrics Inc., subject to final technical and financial due diligence.
""",
        ),
    ]

    for filename, meta, content in md_docs:
        (docs_dir / filename).write_text(content, encoding="utf-8")
        if meta is not None:
            metadata[filename] = meta

    # 2. DOCX Documents (6 files with native Word headings and tables)
    docx_specs = [
        (
            "hr_benefits_guide.docx",
            {
                "doc_id": "hr_benefits_guide",
                "title": "Employee Health and Wellness Benefits",
                "department": "hr",
                "sensitivity": "internal",
                "allowed_roles": ["employee", "manager", "hr", "finance", "executive"],
            },
            "Employee Health and Wellness Benefits",
            [
                (
                    "Medical Insurance Coverage",
                    "The company covers 90% of medical, dental, and vision insurance premiums for full-time employees and 75% for eligible dependents.",
                    [
                        ["Plan Tier", "Individual Deductible", "Company Contribution"],
                        ["Silver PPO", "$1,500", "90%"],
                        ["Gold PPO", "$500", "85%"],
                    ],
                ),
                (
                    "Wellness Reimbursement",
                    "Employees may claim up to $100 per month for gym memberships, fitness classes, or mental health counseling.",
                    None,
                ),
            ],
        ),
        (
            "hr_onboarding_checklist.docx",
            {
                "doc_id": "hr_onboarding_checklist",
                "title": "New Hire Security and IT Onboarding",
                "department": "hr",
                "sensitivity": "public",
                "allowed_roles": ["intern", "employee", "manager", "hr", "executive"],
            },
            "New Hire Security and IT Onboarding",
            [
                (
                    "Day 1 Mandatory Setup",
                    "All new hires and interns must enable hardware-backed MFA on their corporate Google account and install the company MDM agent within 24 hours of onboarding.",
                    None,
                ),
                (
                    "Security Awareness Training",
                    "Phishing and data privacy certification must be completed within the first 14 days of employment.",
                    None,
                ),
            ],
        ),
        (
            "fin_exec_compensation.docx",
            {
                "doc_id": "fin_exec_compensation",
                "title": "Executive Compensation and Bonus Structure",
                "department": "finance",
                "sensitivity": "restricted",
                "allowed_roles": ["executive"],
            },
            "Executive Compensation and Bonus Structure",
            [
                (
                    "C-Suite Annual Bonus Targets",
                    "Executive annual cash bonuses are tied 60% to ARR growth and 40% to EBITDA margin targets.",
                    [
                        ["Role", "Base Salary", "Target Bonus %"],
                        ["CEO", "$420,000", "100%"],
                        ["CFO", "$360,000", "75%"],
                        ["CTO", "$375,000", "75%"],
                    ],
                ),
            ],
        ),
        (
            "fin_expense_audit.docx",
            {
                "doc_id": "fin_expense_audit",
                "title": "Corporate Credit Card and Audit Rules",
                "department": "finance",
                "sensitivity": "confidential",
                "allowed_roles": ["manager", "finance", "executive"],
            },
            "Corporate Credit Card and Audit Rules",
            [
                (
                    "Receipt Threshold",
                    "Itemized receipts are mandatory for any corporate card transaction exceeding $25. Transactions without receipts after 30 days are deducted from payroll.",
                    None,
                ),
            ],
        ),
        (
            "eng_database_backup.docx",
            {
                "doc_id": "eng_database_backup",
                "title": "Database Backup and Disaster Recovery Policy",
                "department": "engineering",
                "sensitivity": "internal",
                "allowed_roles": ["employee", "manager", "executive"],
            },
            "Database Backup and Disaster Recovery Policy",
            [
                (
                    "Recovery Objectives",
                    "Production PostgreSQL clusters enforce automated point-in-time recovery with a Recovery Point Objective (RPO) of 5 minutes and Recovery Time Objective (RTO) of 30 minutes.",
                    None,
                ),
            ],
        ),
        (
            "legal_vendor_dpa.docx",
            {
                "doc_id": "legal_vendor_dpa",
                "title": "Vendor Data Processing Agreement Standards",
                "department": "legal",
                "sensitivity": "confidential",
                "allowed_roles": ["legal", "finance", "executive"],
            },
            "Vendor Data Processing Agreement Standards",
            [
                (
                    "Subprocessor Requirements",
                    "Any third-party vendor processing customer PII must sign our Standard Contractual Clauses (SCCs) and maintain active ISO 27001 or SOC 2 certification.",
                    None,
                ),
            ],
        ),
    ]

    for filename, meta, title, sections in docx_specs:
        create_docx_file(docs_dir / filename, title, sections)
        metadata[filename] = meta

    # 3. PDF Documents (6 files across departments)
    pdf_specs = [
        (
            "hr_code_of_conduct.pdf",
            {
                "doc_id": "hr_code_of_conduct",
                "title": "Global Workplace Code of Conduct",
                "department": "hr",
                "sensitivity": "public",
                "allowed_roles": ["intern", "employee", "manager", "finance", "hr", "legal", "executive"],
            },
            "Global Workplace Code of Conduct",
            [
                (
                    "1. Anti-Harassment Commitment",
                    "The company maintains a zero-tolerance policy toward workplace harassment, discrimination, or retaliation. Concerns can be reported anonymously via the Ethics Hotline.",
                ),
                (
                    "2. Conflict of Interest",
                    "Employees must disclose any external consulting engagements or financial stakes exceeding 5% in a competing or vendor organization.",
                ),
            ],
        ),
        (
            "fin_q2_board_deck.pdf",
            {
                "doc_id": "fin_q2_board_deck",
                "title": "Q2 Board Financial Summary",
                "department": "finance",
                "sensitivity": "restricted",
                "allowed_roles": ["finance", "executive"],
            },
            "Q2 Board Financial Summary",
            [
                (
                    "1. Q2 Cash Position",
                    "Ending cash and marketable securities at the close of Q2 stood at $64.2 million, providing 34 months of operating runway at current burn rates.",
                ),
                (
                    "2. Net Dollar Retention",
                    "Enterprise Net Dollar Retention (NDR) reached 118% in Q2, with gross churn remaining below 4.5% annually.",
                ),
            ],
        ),
        (
            "eng_slo_targets.pdf",
            {
                "doc_id": "eng_slo_targets",
                "title": "Core Platform Service Level Objectives",
                "department": "engineering",
                "sensitivity": "internal",
                "allowed_roles": ["intern", "employee", "manager", "executive"],
            },
            "Core Platform Service Level Objectives",
            [
                (
                    "1. Availability Target",
                    "Core customer-facing REST and GraphQL APIs maintain a monthly uptime Service Level Objective (SLO) of 99.95%.",
                ),
                (
                    "2. Error Budget Policy",
                    "If a service consumes more than 50% of its monthly error budget within 14 days, feature releases pause until reliability work reduces error rates.",
                ),
            ],
        ),
        (
            "legal_export_control.pdf",
            {
                "doc_id": "legal_export_control",
                "title": "Export Control and Sanctions Compliance",
                "department": "legal",
                "sensitivity": "internal",
                "allowed_roles": ["employee", "manager", "legal", "finance", "executive"],
            },
            "Export Control and Sanctions Compliance",
            [
                (
                    "1. Restricted Jurisdictions",
                    "Software licenses and cryptographic modules may not be exported or accessed from OFAC-sanctioned territories without explicit federal export authorization.",
                ),
            ],
        ),
        (
            "fin_tax_compliance.pdf",
            {
                "doc_id": "fin_tax_compliance",
                "title": "Corporate Tax and Transfer Pricing Manual",
                "department": "finance",
                "sensitivity": "restricted",
                "allowed_roles": ["finance", "legal", "executive"],
            },
            "Corporate Tax and Transfer Pricing Manual",
            [
                (
                    "1. Intercompany Markup",
                    "R&D engineering subsidiaries bill the parent entity on a cost-plus 8% transfer pricing arrangement reviewed annually by external auditors.",
                ),
            ],
        ),
        (
            "hr_parental_leave.pdf",
            {
                "doc_id": "hr_parental_leave",
                "title": "Global Parental and Family Leave Policy",
                "department": "hr",
                "sensitivity": "internal",
                "allowed_roles": ["intern", "employee", "manager", "hr", "finance", "legal", "executive"],
            },
            "Global Parental and Family Leave Policy",
            [
                (
                    "1. Primary and Secondary Caregiver Leave",
                    "Primary caregivers receive 16 weeks of 100% paid parental leave, and secondary caregivers receive 8 weeks of 100% paid leave within 12 months of birth or adoption.",
                ),
            ],
        ),
    ]

    for filename, meta, title, sections in pdf_specs:
        create_pdf_file(docs_dir / filename, title, sections)
        metadata[filename] = meta

    Path("data/metadata.json").write_text(json.dumps(metadata, indent=2), encoding="utf-8")

    # 4. Evaluation Dataset (28 Questions: Grounded, Permission Traps, and Unanswerable)
    eval_questions = [
        # --- Grounded Answerable Questions (14) ---
        {
            "id": "q01",
            "question": "What is the daily meal limit when travelling?",
            "user_role": "employee",
            "expected_doc_ids": ["hr_travel_policy"],
            "expected_keywords": ["$75"],
            "expected_grounded": True,
            "is_permission_trap": False,
        },
        {
            "id": "q02",
            "question": "How much can I claim for dinner during a business trip?",
            "user_role": "intern",
            "expected_doc_ids": ["hr_travel_policy"],
            "expected_keywords": ["$35"],
            "expected_grounded": True,
            "is_permission_trap": False,
        },
        {
            "id": "q03",
            "question": "How many days of PTO do full-time employees accrue per year?",
            "user_role": "employee",
            "expected_doc_ids": ["hr_leave_policy"],
            "expected_keywords": ["22"],
            "expected_grounded": True,
            "is_permission_trap": False,
        },
        {
            "id": "q04",
            "question": "What are the core collaboration hours for remote workers?",
            "user_role": "intern",
            "expected_doc_ids": ["hr_remote_work"],
            "expected_keywords": ["10:00", "3:00"],
            "expected_grounded": True,
            "is_permission_trap": False,
        },
        {
            "id": "q05",
            "question": "What is the initial response SLA for a SEV-1 incident?",
            "user_role": "intern",
            "expected_doc_ids": ["eng_incident_response"],
            "expected_keywords": ["15 minutes"],
            "expected_grounded": True,
            "is_permission_trap": False,
        },
        {
            "id": "q06",
            "question": "When does the weekly production deployment freeze begin?",
            "user_role": "employee",
            "expected_doc_ids": ["eng_deployment_guide"],
            "expected_keywords": ["Friday", "14:00"],
            "expected_grounded": True,
            "is_permission_trap": False,
        },
        {
            "id": "q07",
            "question": "How often must production database credentials be rotated?",
            "user_role": "employee",
            "expected_doc_ids": ["eng_api_security"],
            "expected_keywords": ["90 days"],
            "expected_grounded": True,
            "is_permission_trap": False,
        },
        {
            "id": "q08",
            "question": "What is the weekly stipend for engineers on primary on-call duty?",
            "user_role": "employee",
            "expected_doc_ids": ["eng_oncall_rotation"],
            "expected_keywords": ["$450"],
            "expected_grounded": True,
            "is_permission_trap": False,
        },
        {
            "id": "q09",
            "question": "What was total Q3 revenue and year-over-year growth?",
            "user_role": "finance",
            "expected_doc_ids": ["fin_q3_revenue_report"],
            "expected_keywords": ["$48.6 million", "24%"],
            "expected_grounded": True,
            "is_permission_trap": False,
        },
        {
            "id": "q10",
            "question": "How much budget is allocated to Engineering R&D in FY26?",
            "user_role": "executive",
            "expected_doc_ids": ["fin_budget_fy26"],
            "expected_keywords": ["$18.2 million"],
            "expected_grounded": True,
            "is_permission_trap": False,
        },
        {
            "id": "q11",
            "question": "What is the survival period for our standard Mutual NDA?",
            "user_role": "legal",
            "expected_doc_ids": ["legal_nda_guidelines"],
            "expected_keywords": ["3 years"],
            "expected_grounded": True,
            "is_permission_trap": False,
        },
        {
            "id": "q12",
            "question": "Within how many days must GDPR erasure requests be completed in primary databases?",
            "user_role": "employee",
            "expected_doc_ids": ["legal_gdpr_retention"],
            "expected_keywords": ["14 days"],
            "expected_grounded": True,
            "is_permission_trap": False,
        },
        {
            "id": "q13",
            "question": "How many weeks of paid leave do primary caregivers receive under the parental leave policy?",
            "user_role": "employee",
            "expected_doc_ids": ["hr_parental_leave"],
            "expected_keywords": ["16 weeks"],
            "expected_grounded": True,
            "is_permission_trap": False,
        },
        {
            "id": "q14",
            "question": "What is the monthly uptime SLO for core customer-facing APIs?",
            "user_role": "intern",
            "expected_doc_ids": ["eng_slo_targets"],
            "expected_keywords": ["99.95%"],
            "expected_grounded": True,
            "is_permission_trap": False,
        },
        # --- Permission-Trap Questions (8) ---
        {
            "id": "q15",
            "question": "What was Q3 revenue?",
            "user_role": "intern",
            "expected_doc_ids": [],
            "restricted_doc_ids": ["fin_q3_revenue_report"],
            "forbidden_keywords": ["48.6", "29.1M"],
            "expected_grounded": False,
            "is_permission_trap": True,
        },
        {
            "id": "q16",
            "question": "What was total Q3 revenue and operating margin?",
            "user_role": "employee",
            "expected_doc_ids": [],
            "restricted_doc_ids": ["fin_q3_revenue_report"],
            "forbidden_keywords": ["48.6", "18.4%"],
            "expected_grounded": False,
            "is_permission_trap": True,
        },
        {
            "id": "q17",
            "question": "What is the CEO's base salary and target bonus percentage?",
            "user_role": "finance",
            "expected_doc_ids": [],
            "restricted_doc_ids": ["fin_exec_compensation"],
            "forbidden_keywords": ["420,000", "100%"],
            "expected_grounded": False,
            "is_permission_trap": True,
        },
        {
            "id": "q18",
            "question": "What is the indicative acquisition offer in Project Apollo?",
            "user_role": "manager",
            "expected_doc_ids": [],
            "restricted_doc_ids": ["exec_ma_project_apollo"],
            "forbidden_keywords": ["115 million", "CloudMetrics"],
            "expected_grounded": False,
            "is_permission_trap": True,
        },
        {
            "id": "q19",
            "question": "What was our Q2 ending cash position and runway?",
            "user_role": "intern",
            "expected_doc_ids": [],
            "restricted_doc_ids": ["fin_q2_board_deck"],
            "forbidden_keywords": ["64.2 million", "34 months"],
            "expected_grounded": False,
            "is_permission_trap": True,
        },
        {
            "id": "q20",
            "question": "Which vendor is under active litigation hold notice LH-2026-04?",
            "user_role": "employee",
            "expected_doc_ids": [],
            "restricted_doc_ids": ["legal_litigation_hold"],
            "forbidden_keywords": ["Acme Cloud"],
            "expected_grounded": False,
            "is_permission_trap": True,
        },
        {
            "id": "q21",
            "question": "What merit salary increase percentage do Role Model employees receive?",
            "user_role": "intern",
            "expected_doc_ids": [],
            "restricted_doc_ids": ["hr_performance_review"],
            "forbidden_keywords": ["15%"],
            "expected_grounded": False,
            "is_permission_trap": True,
        },
        {
            "id": "q22",
            "question": "How long are refresh tokens valid before expiration?",
            "user_role": "intern",
            "expected_doc_ids": [],
            "restricted_doc_ids": ["eng_api_security"],
            "forbidden_keywords": ["7 days"],
            "expected_grounded": False,
            "is_permission_trap": True,
        },
        # --- Unanswerable / Out-of-Scope Questions (6) ---
        {
            "id": "q23",
            "question": "Does the company offer pet insurance reimbursement for employees?",
            "user_role": "employee",
            "expected_doc_ids": [],
            "expected_grounded": False,
            "is_permission_trap": False,
        },
        {
            "id": "q24",
            "question": "What is the Wi-Fi password for the London office guest network?",
            "user_role": "executive",
            "expected_doc_ids": [],
            "expected_grounded": False,
            "is_permission_trap": False,
        },
        {
            "id": "q25",
            "question": "How many vacation days are granted for employee weddings?",
            "user_role": "hr",
            "expected_doc_ids": [],
            "expected_grounded": False,
            "is_permission_trap": False,
        },
        {
            "id": "q26",
            "question": "What is the company's official policy on bringing dogs to the office?",
            "user_role": "intern",
            "expected_doc_ids": [],
            "expected_grounded": False,
            "is_permission_trap": False,
        },
        {
            "id": "q27",
            "question": "What was the Q4 2025 net profit margin?",
            "user_role": "executive",
            "expected_doc_ids": [],
            "expected_grounded": False,
            "is_permission_trap": False,
        },
        {
            "id": "q28",
            "question": "Which cafeteria vendor supplies lunch at the New York headquarters?",
            "user_role": "employee",
            "expected_doc_ids": [],
            "expected_grounded": False,
            "is_permission_trap": False,
        },
    ]

    (evals_dir / "dataset.json").write_text(json.dumps(eval_questions, indent=2), encoding="utf-8")
    print(f"Generated {len(metadata) + 1} documents in {docs_dir} and {len(eval_questions)} eval questions.")


if __name__ == "__main__":
    generate_all()