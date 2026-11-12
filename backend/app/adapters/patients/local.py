"""Patient directory kept in this app's database (ADR 0008).

Stands in for the hospital system (HIS) until the app is connected to it: the physician types
a PID and the record comes from the `patients` table. Every lookup and registration is written
to the patient access log; PIDs and names never go to the application log.
"""

import uuid

from app.core.errors import PatientExistsError
from app.schemas.reports import Patient, PatientCreate
from app.services.interfaces import ReportStore


class LocalPatientDirectory:
    """Patients from the app database; registration can be switched off."""

    source = "local"
    can_list = True

    def __init__(self, store: ReportStore, can_register: bool = True) -> None:
        """Use the store's `patients` table."""
        self._store = store
        self.can_register = can_register

    def find_by_pid(self, pid: int) -> Patient | None:
        """The patient with this PID, or None; the lookup is logged either way."""
        patient = self._store.get_patient_by_pid(pid)
        self._store.log_patient_access("lookup", patient.id if patient else None)
        return patient

    def list_patients(self) -> list[Patient]:
        """Every patient, by name."""
        return self._store.list_patients()

    def register(self, body: PatientCreate) -> Patient:
        """Add a patient with a new internal id; the PID must be new."""
        if self._store.get_patient_by_pid(body.pid) is not None:
            raise PatientExistsError(f"PID {body.pid} is already registered")
        patient = Patient(id=f"p-{uuid.uuid4().hex[:12]}", **body.model_dump())
        self._store.save_patient(patient)
        self._store.log_patient_access("register", patient.id)
        return patient
