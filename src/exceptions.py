from __future__ import annotations

from typing import Any


class MicroFlowError(Exception):
    code: str = "microflow_error"
    http_status: int = 500

    def __init__(self, message: str, details: dict[str, Any] | None = None) -> None:
        super().__init__(message)
        self.message = message
        self.details = details or {}

# 404  
class EntityNotFoundError(MicroFlowError):
    code = "entity_not_found"
    http_status = 404


class UserNotFoundError(EntityNotFoundError):
    code = "user_not_found"


class ProjectNotFoundError(EntityNotFoundError):
    code = "project_not_found"


class ExperimentNotFoundError(EntityNotFoundError):
    code = "experiment_not_found"


class RunNotFoundError(EntityNotFoundError):
    code = "run_not_found"


class RegisteredModelNotFoundError(EntityNotFoundError):
    code = "registered_model_not_found"


class ModelVersionNotFoundError(EntityNotFoundError):
    code = "model_version_not_found"

# 422
class DomainValidationError(MicroFlowError):
    code = "validation_error"
    http_status = 422


class InactiveEntityError(DomainValidationError):
    code = "inactive_entity"


class InvalidMetricValueError(DomainValidationError):
    code = "invalid_metric_value"


class InvalidParamError(DomainValidationError):
    code = "invalid_param"


class InvalidTimestampError(DomainValidationError):
    code = "invalid_timestamp"

# 409
class ConflictError(MicroFlowError):
    code = "conflict"
    http_status = 409


class DuplicateEntityError(ConflictError):
    code = "duplicate_entity"


class InvalidStageTransitionError(ConflictError):
    code = "invalid_stage_transition"


class RunNotEligibleForPromotionError(ConflictError):
    code = "run_not_eligible"


class RunLinkedToModelError(ConflictError):
    code = "run_linked_to_model"


class ConcurrentModificationError(ConflictError):
    code = "concurrent_modification"
