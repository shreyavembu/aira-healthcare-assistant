"""doctor applications: credential review, documents and verification history

Revision ID: 0006
Revises: 0005
Create Date: 2026-11-23

Existing doctor accounts are NOT approved in bulk:
  - doctor@aira.demo (the trusted seeded demo doctor, listed explicitly) gets an APPROVED application.
  - every other existing doctor account gets a PENDING application (pre-filled from its linked directory
    entry where one exists) and must be reviewed by an admin before clinical features work again.
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = '0006'
down_revision: Union[str, Sequence[str], None] = '0005'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

TRUSTED_DEMO_DOCTORS = ("doctor@aira.demo",)


def upgrade() -> None:
    op.create_table('doctor_applications',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('user_id', sa.Integer(), nullable=False),
        sa.Column('status', sa.String(length=20), nullable=False),
        sa.Column('phone', sa.String(length=30), nullable=True),
        sa.Column('registration_number', sa.String(length=50), nullable=True),
        sa.Column('medical_council', sa.String(length=150), nullable=True),
        sa.Column('qualifications', sa.String(length=300), nullable=True),
        sa.Column('specialty_id', sa.Integer(), nullable=True),
        sa.Column('years_experience', sa.Integer(), nullable=True),
        sa.Column('hospital', sa.String(length=300), nullable=True),
        sa.Column('city', sa.String(length=100), nullable=True),
        sa.Column('source', sa.String(length=30), nullable=False),
        sa.Column('status_reason', sa.Text(), nullable=True),
        sa.Column('submitted_at', sa.DateTime(timezone=True), nullable=False),
        sa.Column('updated_at', sa.DateTime(timezone=True), nullable=False),
        sa.Column('decided_at', sa.DateTime(timezone=True), nullable=True),
        sa.Column('decided_by_id', sa.Integer(), nullable=True),
        sa.ForeignKeyConstraint(['decided_by_id'], ['users.id'], ondelete='SET NULL'),
        sa.ForeignKeyConstraint(['specialty_id'], ['specialties.id'], ondelete='SET NULL'),
        sa.ForeignKeyConstraint(['user_id'], ['users.id'], ondelete='CASCADE'),
        sa.PrimaryKeyConstraint('id'),
        sa.UniqueConstraint('medical_council', 'registration_number', name='uq_doctor_app_council_regno'),
        sa.UniqueConstraint('user_id'),
    )
    op.create_index(op.f('ix_doctor_applications_status'), 'doctor_applications', ['status'], unique=False)
    op.create_table('doctor_documents',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('application_id', sa.Integer(), nullable=False),
        sa.Column('doc_type', sa.String(length=40), nullable=False),
        sa.Column('original_filename', sa.String(length=255), nullable=False),
        sa.Column('stored_filename', sa.String(length=100), nullable=False),
        sa.Column('content_type', sa.String(length=100), nullable=False),
        sa.Column('size_bytes', sa.Integer(), nullable=False),
        sa.Column('sha256', sa.String(length=64), nullable=False),
        sa.Column('uploaded_at', sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(['application_id'], ['doctor_applications.id'], ondelete='CASCADE'),
        sa.PrimaryKeyConstraint('id'),
    )
    op.create_index(op.f('ix_doctor_documents_application_id'), 'doctor_documents', ['application_id'], unique=False)
    op.create_table('doctor_application_events',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('application_id', sa.Integer(), nullable=False),
        sa.Column('actor_id', sa.Integer(), nullable=True),
        sa.Column('action', sa.String(length=40), nullable=False),
        sa.Column('from_status', sa.String(length=20), nullable=True),
        sa.Column('to_status', sa.String(length=20), nullable=True),
        sa.Column('note', sa.Text(), nullable=True),
        sa.Column('created_at', sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(['actor_id'], ['users.id'], ondelete='SET NULL'),
        sa.ForeignKeyConstraint(['application_id'], ['doctor_applications.id'], ondelete='CASCADE'),
        sa.PrimaryKeyConstraint('id'),
    )
    op.create_index(op.f('ix_doctor_application_events_application_id'), 'doctor_application_events', ['application_id'], unique=False)

    # ---- one application per existing doctor account ----
    approved_note = "Trusted seeded demo account, approved by migration 0006 (not a real clinician)."
    pending_note = "Existing doctor account from before credential review was introduced (migration 0006); awaiting admin review."
    demo = "(" + ", ".join(f"'{e}'" for e in TRUSTED_DEMO_DOCTORS) + ")"  # fixed constants above, not user input
    # Pre-fill from the linked directory entry where one exists (registration numbers stay as entered).
    op.execute(sa.text(f"""
        INSERT INTO doctor_applications (user_id, status, phone, registration_number, qualifications, specialty_id,
                                         hospital, city, source, status_reason, submitted_at, updated_at, decided_at)
        SELECT u.id,
               CASE WHEN lower(u.email) IN {demo} THEN 'approved' ELSE 'pending' END,
               d.phone, d.registration_number, d.qualifications, d.specialty_id, d.hospital, d.city,
               'migration', NULL, u.created_at, u.created_at,
               CASE WHEN lower(u.email) IN {demo} THEN u.created_at ELSE NULL END
        FROM users u LEFT JOIN doctors d ON d.user_id = u.id
        WHERE u.role = 'doctor'
    """))
    approved_note, pending_note = approved_note.replace("'", "''"), pending_note.replace("'", "''")
    op.execute(sa.text(f"""
        INSERT INTO doctor_application_events (application_id, actor_id, action, from_status, to_status, note, created_at)
        SELECT a.id, NULL, CASE WHEN a.status = 'approved' THEN 'approved' ELSE 'submitted' END, NULL, a.status,
               CASE WHEN a.status = 'approved' THEN '{approved_note}' ELSE '{pending_note}' END, a.submitted_at
        FROM doctor_applications a
    """))


def downgrade() -> None:
    op.drop_index(op.f('ix_doctor_application_events_application_id'), table_name='doctor_application_events')
    op.drop_table('doctor_application_events')
    op.drop_index(op.f('ix_doctor_documents_application_id'), table_name='doctor_documents')
    op.drop_table('doctor_documents')
    op.drop_index(op.f('ix_doctor_applications_status'), table_name='doctor_applications')
    op.drop_table('doctor_applications')
