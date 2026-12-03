"""Create demo accounts and realistic sample history for demonstrations.

Usage (backend must NOT be running, because embedded Qdrant allows one process):
    .venv/bin/python -m scripts.seed_demo            # seed if no demo users exist
    .venv/bin/python -m scripts.seed_demo --reset    # delete demo users and re-seed

All demo accounts use the password: demo1234

Doctor onboarding demo data (added idempotently, also to existing demo installs):
    doctor@aira.demo   - APPROVED credential application (fictional; not listed as 'verified' in the patient directory)
    dr.ravi@aira.demo  - fictional applicant with a PENDING application and two sample documents, for the admin review demo

Appointment demo data (added idempotently): doctor@aira.demo gets open consultation times for the next 7 days
(Monday to Saturday, 10:00-13:00 and 16:00-18:00 India time, 30 minutes each) unless future times already exist.
"""
import argparse
import random
from datetime import date, datetime, timedelta, timezone

from sqlalchemy import or_, select

from app.auth.security import hash_password
from app.database import SessionLocal, init_db
from app.models import (
    Allergy, ConsentRecord, Assessment, Consultation, DoctorApplication, MedicalCondition, MedicalReport, Medication, Message, Patient,
    Appointment, AppointmentSlot, Role, Specialty, Symptom, User,
)
from app.rag.retriever import remember_consultation, remember_report

PASSWORD = "demo1234"
DEMO_DOMAIN = "@aira.demo"
NOW = datetime.now(timezone.utc)


def ago(days: int, hours: int = 10) -> datetime:
    return (NOW - timedelta(days=days)).replace(hour=hours, minute=random.randint(0, 59))


def make_user(db, email, name, role, **patient_fields) -> User:
    u = User(email=email, password_hash=hash_password(PASSWORD), full_name=name, role=role, created_at=ago(120),
             email_verified_at=ago(120))  # trusted demo accounts: email treated as verified
    if role == Role.patient:
        u.patient = Patient(consent_data_processing=True, consent_updated_at=ago(120), created_at=ago(120), **patient_fields)
        u.patient.consents = [
            ConsentRecord(consent_type="data_processing", granted=True, recorded_via="registration", recorded_at=ago(120)),
            ConsentRecord(consent_type="share_with_doctors", granted=bool(patient_fields.get("consent_share_with_doctors")),
                          recorded_via="registration", recorded_at=ago(120)),
        ]
    db.add(u)
    db.flush()
    return u


def add_consultation(db, p: Patient, days_ago: int, title: str, complaint: str, summary: str, risk: str,
                     turns: list[tuple[str, str]], symptoms: list[dict], assessment: dict | None) -> Consultation:
    start = ago(days_ago)
    c = Consultation(patient_id=p.id, title=title, status="completed", presenting_complaint=complaint, summary=summary,
                     risk_level=risk, started_at=start, ended_at=start + timedelta(minutes=12))
    db.add(c)
    db.flush()
    t = start
    for user_text, aira_text in turns:
        t += timedelta(minutes=2)
        db.add(Message(consultation_id=c.id, patient_id=p.id, role="user", content=user_text, created_at=t))
        t += timedelta(seconds=40)
        db.add(Message(consultation_id=c.id, patient_id=p.id, role="assistant", content=aira_text, created_at=t,
                       meta={"reply": aira_text, "follow_up_questions": [], "risk_level": risk, "model": "demo-seed", "ai_available": True}))
    for s in symptoms:
        db.add(Symptom(consultation_id=c.id, patient_id=p.id, created_at=start, **s))
    if assessment:
        db.add(Assessment(consultation_id=c.id, patient_id=p.id, risk_level=risk, model_name="demo-seed", created_at=t,
                          red_flags=[], sources=[], **assessment))
    return c


def load_seed_sql(db) -> None:
    """Execute database/seed.sql (comment lines removed, statements split on ';')."""
    from pathlib import Path

    from sqlalchemy import text

    sql = (Path(__file__).resolve().parents[2] / "database" / "seed.sql").read_text()
    body = "\n".join(line for line in sql.splitlines() if not line.strip().startswith("--"))
    for statement in body.split(";"):
        if statement.strip():
            db.execute(text(statement))


DEMO_COUNCIL = "Demo Medical Council (fictional)"


def sample_pdf(lines: list[str]) -> bytes:
    """A small, valid one-page PDF showing `lines` (used for clearly-marked fictional sample documents)."""
    text = "BT /F1 16 Tf 60 760 Td 22 TL " + " ".join(f"({ln.replace('(', '[').replace(')', ']')}) '" for ln in lines) + " ET"
    objs = ["<</Type/Catalog/Pages 2 0 R>>", "<</Type/Pages/Kids[3 0 R]/Count 1>>",
            "<</Type/Page/Parent 2 0 R/MediaBox[0 0 612 792]/Resources<</Font<</F1 5 0 R>>>>/Contents 4 0 R>>",
            f"<</Length {len(text)}>>stream\n{text}\nendstream", "<</Type/Font/Subtype/Type1/BaseFont/Helvetica>>"]
    out, offsets = b"%PDF-1.4\n", []
    for i, o in enumerate(objs, 1):
        offsets.append(len(out))
        out += f"{i} 0 obj{o}endobj\n".encode()
    xref = len(out)
    out += f"xref\n0 {len(objs) + 1}\n0000000000 65535 f \n".encode() + b"".join(f"{o:010d} 00000 n \n".encode() for o in offsets)
    out += f"trailer<</Size {len(objs) + 1}/Root 1 0 R>>\nstartxref\n{xref}\n%%EOF\n".encode()
    return out


def ensure_demo_applications(db) -> None:
    """Credential applications for the demo doctors. Safe to run repeatedly."""
    from app.services.doctor_onboarding import IncomingDocument, _store_documents, add_event, document_dir

    admin = db.scalar(select(User).where(User.email == f"admin{DEMO_DOMAIN}"))
    gp = db.scalar(select(Specialty).where(Specialty.code == "general_medicine"))
    doctor = db.scalar(select(User).where(User.email == f"doctor{DEMO_DOMAIN}"))
    if doctor is not None and doctor.doctor_application is None:
        app = DoctorApplication(user=doctor, status="approved", phone="+91 90000 00001", registration_number="DEMO-0001",
                                medical_council=DEMO_COUNCIL, qualifications="MBBS, MD (General Medicine) [fictional]",
                                specialty_id=gp.id if gp else None, years_experience=12, city="Chennai", source="migration",
                                submitted_at=ago(120), decided_at=ago(119), decided_by_id=admin.id if admin else None)
        db.add(app)
        add_event(app, None, "approved", None, "approved", "Seeded demo account (fictional doctor), approved for demonstration.")
        app.events[-1].created_at = app.decided_at
        db.flush()
    if db.scalar(select(User).where(User.email == f"dr.ravi{DEMO_DOMAIN}")) is None:
        ravi = User(email=f"dr.ravi{DEMO_DOMAIN}", password_hash=hash_password(PASSWORD), full_name="Dr. Ravi Menon",
                    role=Role.doctor, created_at=ago(1), email_verified_at=ago(1))
        db.add(ravi)
        db.flush()
        app = DoctorApplication(user=ravi, status="pending", phone="+91 90000 00002", registration_number="DEMO-2048",
                                medical_council=DEMO_COUNCIL, qualifications="MBBS, DNB (Family Medicine) [fictional]",
                                specialty_id=gp.id if gp else None, years_experience=6, hospital="Demo Community Clinic",
                                city="Chennai", source="self_registration", submitted_at=ago(1))
        db.add(app)
        db.flush()
        stamp = ["SAMPLE DOCUMENT - FICTIONAL", "Not a real certificate. AIRA demonstration data only."]
        docs = [IncomingDocument("registration_certificate", "registration_certificate_sample.pdf",
                                 sample_pdf(["Demo Medical Council (fictional)", "Certificate of Registration",
                                             "Dr. Ravi Menon - Reg. No. DEMO-2048", "", *stamp])),
                IncomingDocument("degree_certificate", "degree_certificate_sample.pdf",
                                 sample_pdf(["Demo University (fictional)", "Bachelor of Medicine, Bachelor of Surgery",
                                             "Awarded to Ravi Menon", "", *stamp]))]
        written = []
        try:
            _store_documents(db, app, docs, written)
        except Exception:
            for p in written:
                p.unlink(missing_ok=True)
            raise
        add_event(app, ravi, "submitted", None, "pending", "2 document(s) uploaded at registration (fictional demo applicant)")
        app.events[-1].created_at = app.submitted_at
        for d in app.documents:
            d.uploaded_at = app.submitted_at
        print(f"Demo doctor applicant created (dr.ravi{DEMO_DOMAIN}); documents in {document_dir(app.id)}")
    db.commit()


IST = timezone(timedelta(hours=5, minutes=30))


def ensure_demo_availability(db) -> None:
    """Open appointment times for the approved demo doctor, so booking can be demonstrated. Safe to run repeatedly."""
    doctor = db.scalar(select(User).where(User.email == f"doctor{DEMO_DOMAIN}"))
    if doctor is None or not doctor.is_approved_doctor:
        return
    app = doctor.doctor_application
    if app.specialty_id is None:  # installs migrated from before 0006 may lack it; the booking filter needs a specialty
        app.specialty_id = db.scalar(select(Specialty.id).where(Specialty.code == "general_medicine"))
        db.commit()
    now = datetime.now(timezone.utc)
    if db.scalar(select(AppointmentSlot.id).where(AppointmentSlot.doctor_id == doctor.id, AppointmentSlot.starts_at > now).limit(1)):
        return
    today = datetime.now(IST).date()
    created = 0
    for d in range(1, 8):
        day = today + timedelta(days=d)
        if day.weekday() == 6:  # no Sunday clinic
            continue
        for start_h, end_h in ((10, 13), (16, 18)):
            t = datetime(day.year, day.month, day.day, start_h, tzinfo=IST)
            while t.hour < end_h:
                db.add(AppointmentSlot(doctor_id=doctor.id, starts_at=t.astimezone(timezone.utc),
                                       ends_at=(t + timedelta(minutes=30)).astimezone(timezone.utc), status="open"))
                t += timedelta(minutes=30)
                created += 1
    db.commit()
    print(f"Demo appointment times added for doctor{DEMO_DOMAIN}: {created} slots over the next 7 days")


def seed(reset: bool = False) -> None:
    init_db()
    db = SessionLocal()
    try:
        existing = db.scalars(select(User).where(User.email.like(f"%{DEMO_DOMAIN}"))).all()
        if existing and not reset:
            load_seed_sql(db)  # idempotent: adds the demo doctor directory to installs created before it existed
            db.commit()
            ensure_demo_applications(db)  # idempotent: doctor onboarding demo data
            ensure_demo_availability(db)  # idempotent: open appointment times for the demo doctor
            print(f"Demo data already present ({len(existing)} users). Use --reset to recreate.")
            return
        import shutil

        from app.services.doctor_onboarding import document_dir

        demo_ids = [u.id for u in existing]
        demo_patients = [u.patient.id for u in existing if u.patient]
        # appointments and slots are removed explicitly: SQLite does not apply ON DELETE CASCADE here
        for a in db.scalars(select(Appointment).where(or_(Appointment.doctor_id.in_(demo_ids), Appointment.patient_id.in_(demo_patients)))).all():
            db.delete(a)
        for sl in db.scalars(select(AppointmentSlot).where(AppointmentSlot.doctor_id.in_(demo_ids))).all():
            db.delete(sl)
        db.flush()
        for u in existing:
            if u.doctor_application is not None:  # remove the private files of deleted demo applications
                shutil.rmtree(document_dir(u.doctor_application.id), ignore_errors=True)
            db.delete(u)
        db.flush()
        random.seed(7)

        make_user(db, f"admin{DEMO_DOMAIN}", "AIRA Administrator", Role.admin)
        make_user(db, f"doctor{DEMO_DOMAIN}", "Dr. Meera Iyer", Role.doctor)

        # --- Priya: returning patient with asthma history ---
        priya = make_user(db, f"priya{DEMO_DOMAIN}", "Priya Sharma", Role.patient, date_of_birth=date(1996, 4, 12), gender="female",
                          phone="+91 98765 43210", blood_group="B+", height_cm=162, weight_kg=58, preferred_language="en",
                          smoking_status="never", alcohol_use="occasional", emergency_contact_name="Rohan Sharma",
                          emergency_contact_phone="+91 98765 00000", consent_share_with_doctors=True).patient
        db.add_all([
            MedicalCondition(patient_id=priya.id, name="Asthma", status="chronic", onset_date=date(2008, 1, 1), notes="Mild persistent, triggered by dust and colds"),
            MedicalCondition(patient_id=priya.id, name="Allergic rhinitis", status="active", onset_date=date(2015, 1, 1)),
            Allergy(patient_id=priya.id, substance="Penicillin", reaction="Skin rash / hives", severity="moderate"),
            Medication(patient_id=priya.id, name="Salbutamol inhaler", dosage="100 mcg", frequency="2 puffs as needed", start_date=date(2008, 1, 1)),
            Medication(patient_id=priya.id, name="Budesonide inhaler", dosage="200 mcg", frequency="twice daily", start_date=date(2021, 6, 1)),
            Medication(patient_id=priya.id, name="Cetirizine", dosage="10 mg", frequency="once daily in allergy season", active=False),
        ])
        c1 = add_consultation(
            db, priya, 62, "Seasonal allergy flare", "Sneezing and itchy eyes every morning",
            "Patient with known allergic rhinitis and asthma reported 1 week of sneezing, runny nose and itchy eyes without fever or breathlessness; advised antihistamine, trigger avoidance and asthma monitoring.",
            "low",
            [("I've been sneezing a lot and my eyes are itchy every morning for about a week.",
              "That sounds uncomfortable. Given your history of allergic rhinitis, this could be a seasonal allergy flare. Are you having any wheezing or needing your reliever inhaler more than usual?"),
             ("No wheezing, just sneezing and a runny nose. No fever.",
              "Thanks. Without fever or breathing symptoms, this is most consistent with an allergy flare. A non-drowsy antihistamine and avoiding dust or pollen may help. Keep using your preventer inhaler and see a doctor if you start wheezing or needing your reliever more often.")],
            [{"name": "sneezing", "duration": "1 week", "severity": "mild"}, {"name": "itchy eyes", "duration": "1 week", "severity": "mild"},
             {"name": "runny nose", "duration": "1 week", "severity": "mild"}],
            {"possible_conditions": [{"name": "Allergic rhinitis flare", "likelihood": "high", "rationale": "Known allergic rhinitis, seasonal pattern, no fever"},
                                     {"name": "Common cold", "likelihood": "low", "rationale": "No fever or sore throat"}],
             "reasoning": "Symptoms match previous allergic rhinitis episodes; absence of fever and breathing symptoms makes infection or asthma flare less likely.",
             "recommendations": ["Consider a non-drowsy antihistamine (ask a pharmacist)", "Continue preventer inhaler as prescribed"],
             "self_care": ["Reduce dust exposure", "Rinse eyes with clean water"], "when_to_seek_care": ["Wheezing or breathlessness", "Using reliever inhaler more than 3 times a week"],
             "confidence": 0.8},
        )
        c2 = add_consultation(
            db, priya, 21, "Fever with body ache", "Fever and body aches since yesterday",
            "Patient reported 2 days of fever up to 38.6°C with body aches and mild sore throat, no breathlessness or rash; likely viral illness. Advised rest, fluids, paracetamol and review if fever persisted beyond 3 days.",
            "moderate",
            [("I've had a fever and body aches since yesterday.",
              "I'm sorry you're unwell. How high has your temperature been, and do you have a cough, sore throat, rash or any breathing difficulty? Given your asthma, please tell me if you're wheezing."),
             ("Around 38.6. Mild sore throat. No rash, breathing is fine.",
              "Thank you. This could be a viral infection such as flu. Rest, drink plenty of fluids and use paracetamol if needed (avoid ibuprofen if it has worsened your asthma before). If the fever lasts more than 3 days, or you notice bleeding, a rash or breathing problems, see a doctor.")],
            [{"name": "fever", "duration": "2 days", "severity": "38.6°C"}, {"name": "body ache", "duration": "2 days", "severity": "moderate"},
             {"name": "sore throat", "duration": "1 day", "severity": "mild"}],
            {"possible_conditions": [{"name": "Viral infection (e.g. influenza)", "likelihood": "moderate", "rationale": "Acute fever, myalgia, sore throat"},
                                     {"name": "Dengue fever", "likelihood": "low", "rationale": "Endemic area; no rash or warning signs"}],
             "reasoning": "Short febrile illness with myalgia is typical of a viral infection. Asthma increases risk of complications, so monitoring is advised.",
             "recommendations": ["See a doctor if fever lasts more than 3 days", "Monitor asthma symptoms closely"],
             "self_care": ["Rest", "Fluids", "Paracetamol as per label"], "when_to_seek_care": ["Breathlessness or wheeze", "Bleeding gums, rash or persistent vomiting"],
             "confidence": 0.6},
        )
        c2.doctor_note = "Reviewed. Agree with viral illness; advised CBC if fever persists to rule out dengue. — Dr. Meera Iyer"
        c2.reviewed_at = ago(20)
        report = MedicalReport(
            patient_id=priya.id, title="Complete blood count", report_type="lab", report_date=(NOW - timedelta(days=19)).date(),
            original_filename="cbc_report.txt", stored_filename="demo_cbc.txt", content_type="text/plain", size_bytes=0,
            extracted_text=("Complete Blood Count — Priya Sharma\nHaemoglobin: 12.8 g/dL (12-15)\nWBC: 5.1 x10^9/L (4-11)\n"
                            "Platelets: 210 x10^9/L (150-400)\nNS1 antigen (dengue): Negative\nImpression: Within normal limits."),
        )
        db.add(report)

        # --- Arjun: brand-new patient, no history ---
        make_user(db, f"arjun{DEMO_DOMAIN}", "Arjun Mehta", Role.patient, date_of_birth=date(1991, 9, 3), gender="male", preferred_language="en")

        # --- Additional patients for doctor view & analytics ---
        rahul = make_user(db, f"rahul{DEMO_DOMAIN}", "Rahul Verma", Role.patient, date_of_birth=date(1968, 2, 20), gender="male",
                          smoking_status="former", consent_share_with_doctors=True).patient
        db.add_all([MedicalCondition(patient_id=rahul.id, name="Hypertension", status="chronic"),
                    MedicalCondition(patient_id=rahul.id, name="Type 2 diabetes", status="chronic"),
                    Medication(patient_id=rahul.id, name="Metformin", dosage="500 mg", frequency="twice daily"),
                    Medication(patient_id=rahul.id, name="Amlodipine", dosage="5 mg", frequency="once daily")])
        ananya = make_user(db, f"ananya{DEMO_DOMAIN}", "Ananya Rao", Role.patient, date_of_birth=date(2001, 11, 5), gender="female",
                           consent_share_with_doctors=True).patient
        samples = [
            (rahul, 27, "Headache and dizziness", "Morning headaches with dizziness", "low", [("headache", "3 days"), ("dizziness", "2 days")]),
            (rahul, 9, "Chest tightness on exertion", "Chest tightness when climbing stairs", "high", [("chest tightness", "1 week"), ("shortness of breath", "1 week")]),
            (ananya, 25, "Sore throat", "Sore throat and mild fever", "low", [("sore throat", "2 days"), ("fever", "1 day")]),
            (ananya, 14, "Stomach upset", "Diarrhoea and cramps after eating out", "moderate", [("diarrhoea", "2 days"), ("abdominal pain", "2 days")]),
            (ananya, 4, "Cough and cold", "Runny nose and cough", "low", [("cough", "4 days"), ("runny nose", "4 days")]),
            (priya, 6, "Headache", "Tension-type headache after long work hours", "low", [("headache", "1 day")]),
        ]
        extra = []
        for p, d, title, complaint, risk, syms in samples:
            extra.append(add_consultation(
                db, p, d, title, complaint, f"Patient reported {complaint.lower()}; assessed as {risk} risk with self-care advice.", risk,
                [(complaint + ".", "Thank you for sharing. I've noted your symptoms and provided general guidance.")],
                [{"name": n, "duration": dur} for n, dur in syms],
                {"possible_conditions": [], "reasoning": "Demo record.", "recommendations": [], "self_care": [], "when_to_seek_care": []},
            ))
        db.commit()

        # Demo doctor directory (fictional, labelled 'demo') from database/seed.sql — single source of demo directory data
        load_seed_sql(db)
        ensure_demo_applications(db)
        ensure_demo_availability(db)
        for u in db.scalars(select(User).where(User.email.like(f"%{DEMO_DOMAIN}"))).all():
            if u.patient:
                u.patient.city = "Chennai"
        db.commit()

        # write the demo report file into local storage
        from pathlib import Path

        from app.config import get_settings
        folder = Path(get_settings().upload_dir) / f"patient_{priya.id}"
        folder.mkdir(parents=True, exist_ok=True)
        (folder / "demo_cbc.txt").write_text(report.extracted_text)
        report.size_bytes = len(report.extracted_text)
        db.commit()

        # semantic patient memory (needs the Ollama embedding model)
        try:
            for c in [c1, c2, *extra]:
                remember_consultation(c.patient_id, c.id, c.started_at.date().isoformat(), c.summary, c.risk_level)
            remember_report(priya.id, report.id, report.title, report.report_date.isoformat(), report.extracted_text)
        except Exception as e:  # pragma: no cover
            print(f"(Semantic memory indexing skipped: {e})")
        print("Demo data created. Accounts (password demo1234): priya@, arjun@, rahul@, ananya@, doctor@, dr.ravi@ (pending applicant), admin@aira.demo")
    finally:
        db.close()
        from app.rag.store import get_store

        get_store().client.close()


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--reset", action="store_true")
    seed(ap.parse_args().reset)
