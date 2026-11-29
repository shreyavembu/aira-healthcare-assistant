"""Medical history CRUD (conditions, allergies, medications) for the logged-in patient."""
from fastapi import APIRouter, Depends, HTTPException, Request
from sqlalchemy.orm import Session

from app.auth.deps import get_current_patient
from app.database import get_db
from app.models import Allergy, MedicalCondition, Medication, Patient
from app.schemas import (
    AllergyIn, AllergyOut, ConditionIn, ConditionOut, HistoryOut, MedicationIn, MedicationOut,
)
from app.services.audit import audit
from app.services.history_extraction import allergy_key, condition_key, drug_key

router = APIRouter(prefix="/history", tags=["medical history"])

KINDS = {
    "conditions": (MedicalCondition, ConditionIn, ConditionOut),
    "allergies": (Allergy, AllergyIn, AllergyOut),
    "medications": (Medication, MedicationIn, MedicationOut),
}


def _mark_duplicates(items, out_cls, key):
    """Records that repeat an earlier one (same key) get duplicate_of = the id of the record they repeat.
    Records the patient or a doctor entered are treated as the primary ones; nothing is removed."""
    primary: dict[str, int] = {}
    for x in sorted(items, key=lambda x: (x.source == "conversation", x.id)):
        k = key(x)
        if k and k not in primary:
            primary[k] = x.id
    out = []
    for x in sorted(items, key=lambda x: x.id, reverse=True):
        o = out_cls.model_validate(x)
        k = key(x)
        o.duplicate_of = primary.get(k) if k and primary.get(k) != x.id else None
        out.append(o)
    return out


def build_history(patient: Patient) -> HistoryOut:
    return HistoryOut(
        conditions=_mark_duplicates(patient.conditions, ConditionOut, lambda c: condition_key(c.name)),
        allergies=_mark_duplicates(patient.allergies, AllergyOut, lambda a: allergy_key(a.substance)),
        medications=_mark_duplicates(patient.medications, MedicationOut, lambda m: f"{drug_key(m.name).split(' ')[0]}:{m.active}"),
    )


@router.get("", response_model=HistoryOut)
def get_history(patient: Patient = Depends(get_current_patient)):
    return build_history(patient)


def _get_owned(db: Session, model, item_id: int, patient: Patient):
    item = db.get(model, item_id)
    if not item or item.patient_id != patient.id:
        raise HTTPException(404, "Item not found")
    return item


def _register(kind: str):
    model, schema_in, schema_out = KINDS[kind]

    @router.post(f"/{kind}", response_model=schema_out, status_code=201, name=f"add_{kind}")
    def create(data: schema_in, request: Request, patient: Patient = Depends(get_current_patient), db: Session = Depends(get_db)):  # type: ignore[valid-type]
        item = model(patient_id=patient.id, source="patient", **data.model_dump())
        db.add(item)
        db.commit()
        audit(db, f"history.add_{kind}", patient.user, kind, item.id, request)
        return item

    @router.put(f"/{kind}/{{item_id}}", response_model=schema_out, name=f"update_{kind}")
    def update(item_id: int, data: schema_in, request: Request, patient: Patient = Depends(get_current_patient), db: Session = Depends(get_db)):  # type: ignore[valid-type]
        item = _get_owned(db, model, item_id, patient)
        for k, v in data.model_dump().items():
            setattr(item, k, v)
        db.commit()
        audit(db, f"history.update_{kind}", patient.user, kind, item.id, request)
        return item

    @router.delete(f"/{kind}/{{item_id}}", status_code=204, name=f"delete_{kind}")
    def remove(item_id: int, request: Request, patient: Patient = Depends(get_current_patient), db: Session = Depends(get_db)):
        item = _get_owned(db, model, item_id, patient)
        db.delete(item)
        db.commit()
        audit(db, f"history.delete_{kind}", patient.user, kind, item_id, request)


for _kind in KINDS:
    _register(_kind)
