"""Seed the shared undergraduate base template (template_fields, user_id=null).

The `description` on each field is fed to the extraction prompt as a hint.
"""
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.orm import ContentType, DataType, TemplateField

# (key, label, category, content_type, data_type, description)
BASE_TEMPLATE: list[tuple[str, str, str, ContentType, DataType, str]] = [
    # Overview
    ("official_name", "Official name", "Overview", ContentType.field, DataType.text,
     "The university's full official name."),
    ("institution_type", "Institution type", "Overview", ContentType.field, DataType.text,
     "Public or private; research university, liberal arts college, etc."),
    ("campus_life", "Campus life", "Overview", ContentType.brief, DataType.long_text,
     "Summary of student life: clubs, sports, traditions, campus atmosphere."),
    # Location & Travel
    ("country", "Country", "Location & Travel", ContentType.field, DataType.text,
     "Country where the main campus is located."),
    ("city", "City", "Location & Travel", ContentType.field, DataType.text,
     "City/town of the main campus."),
    ("nearest_airport", "Nearest airport", "Location & Travel", ContentType.field, DataType.text,
     "Closest major airport and rough distance/transit options to campus."),
    # Academics
    ("programs_offered", "Programs / majors offered", "Academics", ContentType.brief, DataType.long_text,
     "Overview of undergraduate programs and majors offered."),
    ("academic_calendar", "Academic calendar", "Academics", ContentType.field, DataType.text,
     "Semester, trimester, or quarter system; term start months."),
    # Costs
    ("tuition_domestic", "Tuition (domestic)", "Costs", ContentType.field, DataType.currency,
     "Annual undergraduate tuition for domestic students, with currency."),
    ("tuition_international", "Tuition (international)", "Costs", ContentType.field, DataType.currency,
     "Annual undergraduate tuition for international students, with currency."),
    ("cost_of_living", "Estimated cost of living", "Costs", ContentType.field, DataType.currency,
     "Estimated annual living costs (housing, food, books) per the university."),
    ("scholarships", "Scholarships & financial aid", "Costs", ContentType.brief, DataType.long_text,
     "Undergraduate scholarships and financial aid, incl. availability for international students."),
    # Admissions
    ("application_system", "Application system", "Admissions", ContentType.field, DataType.text,
     "How to apply: Common App, UCAS, Coalition, or direct application."),
    ("application_deadlines", "Application deadlines", "Admissions", ContentType.field, DataType.date,
     "Key undergraduate application deadlines (early action/decision, regular)."),
    ("application_fee", "Application fee", "Admissions", ContentType.field, DataType.currency,
     "Undergraduate application fee, with currency; note any waivers."),
    ("gpa_requirements", "Grades / GPA requirements", "Admissions", ContentType.field, DataType.text,
     "Minimum or typical grades/GPA for undergraduate admission."),
    ("standardized_tests", "Standardized tests (SAT/ACT)", "Admissions", ContentType.field, DataType.text,
     "SAT/ACT policy: required, optional, or blind; typical score ranges."),
    ("english_tests", "English tests (IELTS/TOEFL)", "Admissions", ContentType.field, DataType.text,
     "English proficiency requirements for international applicants (IELTS/TOEFL/Duolingo minimums)."),
    ("acceptance_rate", "Acceptance rate", "Admissions", ContentType.field, DataType.number,
     "Most recent undergraduate acceptance rate."),
    # Housing & Dining
    ("housing", "Housing / dorms", "Housing & Dining", ContentType.field, DataType.text,
     "On-campus housing availability for undergraduates, guarantee for first-years, typical cost."),
    ("meal_plans", "Meal plans", "Housing & Dining", ContentType.field, DataType.text,
     "Dining/meal plan options and typical cost."),
    # Visa & International
    ("visa_basics", "Visa basics", "Visa & International", ContentType.brief, DataType.long_text,
     "Student visa process for international admits: visa type, I-20/CAS equivalent, timeline, work rules."),
    ("international_support", "International student support", "Visa & International", ContentType.field, DataType.text,
     "Office/services supporting international students (orientation, advising)."),
]

CATEGORY_ORDER = [
    "Overview",
    "Academics",
    "Costs",
    "Admissions",
    "Housing & Dining",
    "Location & Travel",
    "Visa & International",
    "Q&A",
    "Custom",
]

# Fields whose values age quickly; used by the staleness check.
TIME_SENSITIVE_KEYS = {
    "tuition_domestic",
    "tuition_international",
    "cost_of_living",
    "application_deadlines",
    "application_fee",
    "acceptance_rate",
}


def seed_template_fields(db: Session) -> None:
    existing = set(
        db.execute(select(TemplateField.key).where(TemplateField.user_id.is_(None))).scalars()
    )
    for order, (key, label, category, ctype, dtype, description) in enumerate(BASE_TEMPLATE):
        if key in existing:
            continue
        db.add(
            TemplateField(
                user_id=None,
                key=key,
                label=label,
                category=category,
                content_type=ctype,
                data_type=dtype,
                description=description,
                is_base=True,
                sort_order=order,
            )
        )
