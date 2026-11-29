-- Migration 0002: conversation continuity: consultations.reopened_at
-- GENERATED from backend/migrations/versions/0002_conversation_continuity.py (Alembic offline mode). Do not edit by hand.
-- Previous version: 0001

BEGIN;


ALTER TABLE consultations ADD COLUMN reopened_at TIMESTAMP WITH TIME ZONE;

UPDATE alembic_version SET version_num='0002' WHERE alembic_version.version_num = '0001';

COMMIT;
