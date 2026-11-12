from enum import Enum


class MemoryCategory(str, Enum):
    PREFERENCE = "preference"
    PROFILE = "profile"
    PROJECT = "project"
    GOAL = "goal"
    ROUTINE = "routine"
    KNOWLEDGE = "knowledge"
    RELATIONSHIP = "relationship"
    FINANCIAL = "financial"
    TASK_CONTEXT = "task_context"


class InformationNature(str, Enum):
    EXPLICIT = "explicit"
    INFERRED = "inferred"
    RECURRING = "recurring"


class SensitivityLevel(str, Enum):
    COMMON = "common"
    PERSONAL = "personal"
    SENSITIVE = "sensitive"
    CREDENTIALS = "credentials"


class MemoryStatus(str, Enum):
    PENDING = "pending"
    ACTIVE = "active"
    SUPERSEDED = "superseded"
    ARCHIVED = "archived"
    EXPIRED = "expired"
    DELETED = "deleted"


class MemoryRelationType(str, Enum):
    SUPPORTS = "supports"
    COMPLEMENTS = "complements"
    CONTRADICTS = "contradicts"
    RELATED_TO = "related_to"
    DERIVED_FROM = "derived_from"


class SourceType(str, Enum):
    CONVERSATION = "conversation"
    USER_INSTRUCTION = "user_instruction"
    EXTERNAL_CONTENT = "external_content"
    SYSTEM_EVENT = "system_event"


class PromotionDecision(str, Enum):
    AUTOMATIC_APPROVED = "automatic_approved"
    CONFIRMATION_REQUIRED = "confirmation_required"
    TEMPORARY_ONLY = "temporary_only"
    REJECTED = "rejected"


class AuthorizationOperation(str, Enum):
    SAVE = "save"
    DELETE = "delete"
    SHARE = "share"


class AuthorizationStatus(str, Enum):
    PENDING = "pending"
    GRANTED = "granted"
    DENIED = "denied"
    REVOKED = "revoked"
    EXPIRED = "expired"


class CandidateDisposition(str, Enum):
    CANDIDATE = "candidate"
    TEMPORARY_CONTEXT = "temporary_context"
    DISCARDED = "discarded"
