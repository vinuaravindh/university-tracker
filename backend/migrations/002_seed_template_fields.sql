-- Seed the shared undergraduate base template (user_id null = global).
-- Mirrors backend/app/seed.py (which seeds automatically for SQLite dev).

insert into template_fields (user_id, key, label, category, content_type, data_type, description, is_base, sort_order) values
(null, 'official_name', 'Official name', 'Overview', 'field', 'text', 'The university''s full official name.', true, 0),
(null, 'institution_type', 'Institution type', 'Overview', 'field', 'text', 'Public or private; research university, liberal arts college, etc.', true, 1),
(null, 'campus_life', 'Campus life', 'Overview', 'brief', 'long_text', 'Summary of student life: clubs, sports, traditions, campus atmosphere.', true, 2),
(null, 'country', 'Country', 'Location & Travel', 'field', 'text', 'Country where the main campus is located.', true, 3),
(null, 'city', 'City', 'Location & Travel', 'field', 'text', 'City/town of the main campus.', true, 4),
(null, 'nearest_airport', 'Nearest airport', 'Location & Travel', 'field', 'text', 'Closest major airport and rough distance/transit options to campus.', true, 5),
(null, 'programs_offered', 'Programs / majors offered', 'Academics', 'brief', 'long_text', 'Overview of undergraduate programs and majors offered.', true, 6),
(null, 'academic_calendar', 'Academic calendar', 'Academics', 'field', 'text', 'Semester, trimester, or quarter system; term start months.', true, 7),
(null, 'tuition_domestic', 'Tuition (domestic)', 'Costs', 'field', 'currency', 'Annual undergraduate tuition for domestic students, with currency.', true, 8),
(null, 'tuition_international', 'Tuition (international)', 'Costs', 'field', 'currency', 'Annual undergraduate tuition for international students, with currency.', true, 9),
(null, 'cost_of_living', 'Estimated cost of living', 'Costs', 'field', 'currency', 'Estimated annual living costs (housing, food, books) per the university.', true, 10),
(null, 'scholarships', 'Scholarships & financial aid', 'Costs', 'brief', 'long_text', 'Undergraduate scholarships and financial aid, incl. availability for international students.', true, 11),
(null, 'application_system', 'Application system', 'Admissions', 'field', 'text', 'How to apply: Common App, UCAS, Coalition, or direct application.', true, 12),
(null, 'application_deadlines', 'Application deadlines', 'Admissions', 'field', 'date', 'Key undergraduate application deadlines (early action/decision, regular).', true, 13),
(null, 'application_fee', 'Application fee', 'Admissions', 'field', 'currency', 'Undergraduate application fee, with currency; note any waivers.', true, 14),
(null, 'gpa_requirements', 'Grades / GPA requirements', 'Admissions', 'field', 'text', 'Minimum or typical grades/GPA for undergraduate admission.', true, 15),
(null, 'standardized_tests', 'Standardized tests (SAT/ACT)', 'Admissions', 'field', 'text', 'SAT/ACT policy: required, optional, or blind; typical score ranges.', true, 16),
(null, 'english_tests', 'English tests (IELTS/TOEFL)', 'Admissions', 'field', 'text', 'English proficiency requirements for international applicants (IELTS/TOEFL/Duolingo minimums).', true, 17),
(null, 'acceptance_rate', 'Acceptance rate', 'Admissions', 'field', 'number', 'Most recent undergraduate acceptance rate.', true, 18),
(null, 'housing', 'Housing / dorms', 'Housing & Dining', 'field', 'text', 'On-campus housing availability for undergraduates, guarantee for first-years, typical cost.', true, 19),
(null, 'meal_plans', 'Meal plans', 'Housing & Dining', 'field', 'text', 'Dining/meal plan options and typical cost.', true, 20),
(null, 'visa_basics', 'Visa basics', 'Visa & International', 'brief', 'long_text', 'Student visa process for international admits: visa type, I-20/CAS equivalent, timeline, work rules.', true, 21),
(null, 'international_support', 'International student support', 'Visa & International', 'field', 'text', 'Office/services supporting international students (orientation, advising).', true, 22)
on conflict (user_id, key) do nothing;
