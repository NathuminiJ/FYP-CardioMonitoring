from __future__ import annotations

from backend.database.models.patient import PatientProfile
from backend.database.models.user import User
from backend.errors import APIError
from backend.extensions import db


def can_access_patient(user: User, patient_id: str) -> bool:
    if user.role == "admin":
        return True
    if user.role == "clinician":
        # Assigned as primary clinician; future assignment-table checks can extend this gate.
        patient = db.session.get(PatientProfile, patient_id)
        return patient is not None and (patient.primary_clinician_id == user.id or patient.primary_clinician_id is None)
    if user.role == "patient":
        patient = db.session.get(PatientProfile, patient_id)
        return patient is not None and patient.user_id == user.id
    return False


def require_patient_access(user: User, patient_id: str) -> PatientProfile:
    patient = db.session.get(PatientProfile, patient_id)
    if patient is None:
        raise APIError("RESOURCE_NOT_FOUND", "Patient not found.", 404)
    if not can_access_patient(user, patient_id):
        raise APIError("FORBIDDEN", "You do not have access to this patient.", 403)
    return patient


def authorized_patient_ids_query(user: User):
    q = db.select(PatientProfile.id)
    if user.role == "admin":
        return q
    if user.role == "clinician":
        return q.where(
            (PatientProfile.primary_clinician_id == user.id) | (PatientProfile.primary_clinician_id.is_(None))
        )
    if user.role == "patient":
        return q.where(PatientProfile.user_id == user.id)
    return q.where(False)
