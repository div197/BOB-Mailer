"""Immutable, deterministic Template Artifact v1 contracts.

The authoring plane may eventually be React/Emailcn-compatible, but the
delivery core must receive a small, validated artifact rather than execute
authoring code during a send.  This module defines that boundary without
adding a runtime dependency.
"""

from __future__ import annotations

import hashlib
import json
import re
from datetime import UTC, datetime
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from .sanitize import sanitize_html, sanitize_subject
from .time_utils import utc_now

ARTIFACT_SCHEMA_VERSION = "template-artifact.v1"
SHA256_PATTERN = r"^[0-9a-f]{64}$"
_ARTIFACT_ID_PATTERN = r"^[a-z0-9][a-z0-9._-]{0,63}$"
_TOKEN_PATTERN = r"^[a-z][a-z0-9._-]{0,63}$"
_VARIABLE_PATTERN = r"^[A-Za-z_][A-Za-z0-9_]{0,63}$"

_EXPRESSION_VARIABLE = re.compile(r"{{-?\s*([A-Za-z_][A-Za-z0-9_]*)")
_CONDITIONAL_VARIABLE = re.compile(
    r"{%-?\s*(?:if|elif)\s+([A-Za-z_][A-Za-z0-9_]*)"
)
_ITERABLE_VARIABLE = re.compile(
    r"{%-?\s*for\s+[A-Za-z_][A-Za-z0-9_]*\s+in\s+([A-Za-z_][A-Za-z0-9_]*)"
)


class TemplateArtifactError(ValueError):
    """Raised when a template artifact or reference violates its contract."""


def _contains_forbidden_control(value: str) -> bool:
    """Return whether a value contains a non-email-safe control character."""

    return any(
        ord(character) < 32 and character not in "\n\r\t"
        for character in value
    )


class TemplateVariable(BaseModel):
    """A declared personalization input for an artifact."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    name: str = Field(min_length=1, max_length=64, pattern=_VARIABLE_PATTERN)
    type: str = Field(default="string", min_length=1, max_length=32, pattern=_TOKEN_PATTERN)
    required: bool = True
    default: Any = None

    @field_validator("name", "type")
    @classmethod
    def reject_control_characters(cls, value: str) -> str:
        if _contains_forbidden_control(value):
            raise ValueError("variable identifiers cannot contain control characters")
        return value

    @field_validator("default")
    @classmethod
    def require_json_serializable_default(cls, value: Any) -> Any:
        try:
            json.dumps(value, ensure_ascii=False)
        except (TypeError, ValueError) as exc:
            raise ValueError("variable defaults must be JSON serializable") from exc
        return value


class TemplateArtifactReference(BaseModel):
    """The immutable identity recorded on a queued email job."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    artifact_id: str = Field(min_length=1, max_length=64, pattern=_ARTIFACT_ID_PATTERN)
    revision: int = Field(ge=1)
    content_sha256: str = Field(pattern=SHA256_PATTERN)


class TemplateArtifact(BaseModel):
    """A compiled, send-safe Template Artifact v1."""

    model_config = ConfigDict(
        extra="forbid",
        frozen=True,
        validate_default=True,
    )

    schema_version: Literal[ARTIFACT_SCHEMA_VERSION] = ARTIFACT_SCHEMA_VERSION
    artifact_id: str = Field(min_length=1, max_length=64, pattern=_ARTIFACT_ID_PATTERN)
    revision: int = Field(ge=1)
    source_format: str = Field(min_length=1, max_length=64, pattern=_TOKEN_PATTERN)
    renderer: str = Field(min_length=1, max_length=64, pattern=_TOKEN_PATTERN)
    source_revision: str | None = Field(default=None, max_length=128)
    subject_template: str = Field(min_length=1, max_length=998)
    preview_text_template: str = Field(default="", max_length=998)
    html: str = Field(min_length=1)
    text: str = Field(min_length=1)
    variables: tuple[TemplateVariable, ...] = Field(default_factory=tuple)
    legal_footer_required: bool = False
    unsubscribe_required: bool = False
    metadata: dict[str, str] = Field(default_factory=dict)
    created_at: datetime = Field(default_factory=utc_now)
    content_sha256: str = Field(pattern=SHA256_PATTERN)

    @field_validator("source_revision")
    @classmethod
    def validate_source_revision(cls, value: str | None) -> str | None:
        if value is not None and _contains_forbidden_control(value):
            raise ValueError("source_revision contains a control character")
        return value

    @field_validator("variables", mode="before")
    @classmethod
    def normalize_variables(
        cls,
        value: Any,
    ) -> tuple[TemplateVariable, ...]:
        if value is None:
            return ()
        if not isinstance(value, (list, tuple)):
            raise ValueError("variables must be an array")
        normalized = tuple(
            variable
            if isinstance(variable, TemplateVariable)
            else TemplateVariable.model_validate(variable)
            for variable in value
        )
        _validate_unique_variables(normalized)
        return tuple(sorted(normalized, key=lambda item: item.name))

    @field_validator("metadata", mode="before")
    @classmethod
    def validate_metadata(cls, value: Any) -> dict[str, str]:
        if value is None:
            return {}
        if not isinstance(value, dict):
            raise ValueError("metadata must be an object of string values")
        normalized: dict[str, str] = {}
        for key, item in value.items():
            if not isinstance(key, str) or not re.fullmatch(_TOKEN_PATTERN, key):
                raise ValueError("metadata keys must be machine-safe identifiers")
            if not isinstance(item, str):
                raise ValueError("metadata values must be strings")
            if _contains_forbidden_control(item):
                raise ValueError("metadata values cannot contain control characters")
            normalized[key] = item
        return normalized

    @field_validator("created_at")
    @classmethod
    def require_aware_timestamp(cls, value: datetime) -> datetime:
        if value.tzinfo is None or value.utcoffset() is None:
            raise ValueError("created_at must be timezone-aware")
        return value.astimezone(UTC)

    @model_validator(mode="after")
    def validate_contract(self) -> TemplateArtifact:
        names = [variable.name for variable in self.variables]
        if len(names) != len(set(names)):
            raise ValueError("variables must have unique names")

        declared = set(names)
        referenced = _referenced_variables(
            f"{self.subject_template}\n{self.preview_text_template}"
        )
        undeclared = sorted(referenced - declared)
        if undeclared:
            raise ValueError(f"undeclared template variables: {', '.join(undeclared)}")

        subject_result = sanitize_subject(self.subject_template)
        if not subject_result.valid or subject_result.value != self.subject_template:
            raise ValueError("subject_template must already be sanitized")

        html_result = sanitize_html(self.html)
        if not html_result.valid or html_result.value != self.html:
            raise ValueError("html must already be sanitized and compiled")

        if _contains_forbidden_control(self.text):
            raise ValueError("text contains a forbidden control character")
        if any(marker in self.html or marker in self.text for marker in ("{{", "{%")):
            raise ValueError("compiled content contains an unrendered template marker")

        if self.calculate_content_sha256() != self.content_sha256:
            raise ValueError("content_sha256 does not match the artifact content")
        return self

    @classmethod
    def build(
        cls,
        *,
        artifact_id: str,
        revision: int,
        source_format: str,
        renderer: str,
        subject_template: str,
        html: str,
        text: str,
        preview_text_template: str = "",
        variables: tuple[TemplateVariable, ...] | list[TemplateVariable | dict[str, Any]] = (),
        legal_footer_required: bool = False,
        unsubscribe_required: bool = False,
        metadata: dict[str, str] | None = None,
        source_revision: str | None = None,
        created_at: datetime | None = None,
    ) -> TemplateArtifact:
        """Build an artifact and calculate its content hash canonically."""

        normalized_variables = tuple(
            variable
            if isinstance(variable, TemplateVariable)
            else TemplateVariable.model_validate(variable)
            for variable in variables
        )
        _validate_unique_variables(normalized_variables)
        metadata = dict(metadata or {})
        digest = _content_sha256(
            schema_version=ARTIFACT_SCHEMA_VERSION,
            source_format=source_format,
            renderer=renderer,
            source_revision=source_revision,
            subject_template=subject_template,
            preview_text_template=preview_text_template,
            html=html,
            text=text,
            variables=normalized_variables,
            legal_footer_required=legal_footer_required,
            unsubscribe_required=unsubscribe_required,
            metadata=metadata,
        )
        return cls(
            artifact_id=artifact_id,
            revision=revision,
            source_format=source_format,
            renderer=renderer,
            source_revision=source_revision,
            subject_template=subject_template,
            preview_text_template=preview_text_template,
            html=html,
            text=text,
            variables=normalized_variables,
            legal_footer_required=legal_footer_required,
            unsubscribe_required=unsubscribe_required,
            metadata=metadata,
            created_at=created_at or utc_now(),
            content_sha256=digest,
        )

    def canonical_content(self) -> dict[str, Any]:
        """Return the content-bearing fields used by the hash."""

        return _canonical_content(
            schema_version=self.schema_version,
            source_format=self.source_format,
            renderer=self.renderer,
            source_revision=self.source_revision,
            subject_template=self.subject_template,
            preview_text_template=self.preview_text_template,
            html=self.html,
            text=self.text,
            variables=self.variables,
            legal_footer_required=self.legal_footer_required,
            unsubscribe_required=self.unsubscribe_required,
            metadata=self.metadata,
        )

    def calculate_content_sha256(self) -> str:
        """Calculate the hash without trusting the stored hash field."""

        return _sha256_json(self.canonical_content())

    def reference(self) -> TemplateArtifactReference:
        """Return the immutable identity safe to attach to an email job."""

        return TemplateArtifactReference(
            artifact_id=self.artifact_id,
            revision=self.revision,
            content_sha256=self.content_sha256,
        )

    def to_dict(self) -> dict[str, Any]:
        """Serialize to JSON-compatible data."""

        return self.model_dump(mode="json", exclude_none=False)

    def to_json(self) -> str:
        """Serialize deterministically for manifests and artifact storage."""

        return json.dumps(
            self.to_dict(),
            ensure_ascii=False,
            sort_keys=True,
            separators=(",", ":"),
        )

    @classmethod
    def from_json(cls, payload: str) -> TemplateArtifact:
        """Load and revalidate a serialized artifact."""

        return cls.model_validate_json(payload)


def validate_template_artifact_reference(
    artifact_id: str | None,
    revision: int | None,
    content_sha256: str | None,
) -> TemplateArtifactReference | None:
    """Validate the all-or-none job provenance tuple."""

    values = (artifact_id, revision, content_sha256)
    if all(value is None for value in values):
        return None
    if any(value is None for value in values):
        raise TemplateArtifactError(
            "template artifact id, revision, and content_sha256 must be supplied together"
        )
    try:
        return TemplateArtifactReference(
            artifact_id=artifact_id,
            revision=revision,
            content_sha256=content_sha256,
        )
    except ValueError as exc:
        raise TemplateArtifactError(str(exc)) from exc


def _referenced_variables(template: str) -> set[str]:
    """Extract the supported Jinja variable forms from subject/preview text."""

    referenced: set[str] = set()
    for pattern in (_EXPRESSION_VARIABLE, _CONDITIONAL_VARIABLE, _ITERABLE_VARIABLE):
        referenced.update(pattern.findall(template))
    return referenced


def _validate_unique_variables(variables: tuple[TemplateVariable, ...]) -> None:
    names = [variable.name for variable in variables]
    if len(names) != len(set(names)):
        raise TemplateArtifactError("variables must have unique names")


def _canonical_content(
    *,
    schema_version: str,
    source_format: str,
    renderer: str,
    source_revision: str | None,
    subject_template: str,
    preview_text_template: str,
    html: str,
    text: str,
    variables: tuple[TemplateVariable, ...],
    legal_footer_required: bool,
    unsubscribe_required: bool,
    metadata: dict[str, str],
) -> dict[str, Any]:
    """Create a canonical content object independent of identity/timestamps."""

    return {
        "schema_version": schema_version,
        "source_format": source_format,
        "renderer": renderer,
        "source_revision": source_revision,
        "subject_template": subject_template,
        "preview_text_template": preview_text_template,
        "html": html,
        "text": text,
        "variables": [
            variable.model_dump(mode="json", exclude_none=False)
            for variable in sorted(variables, key=lambda item: item.name)
        ],
        "legal_footer_required": legal_footer_required,
        "unsubscribe_required": unsubscribe_required,
        "metadata": dict(sorted(metadata.items())),
    }


def _content_sha256(**kwargs: Any) -> str:
    return _sha256_json(_canonical_content(**kwargs))


def _sha256_json(value: dict[str, Any]) -> str:
    serialized = json.dumps(
        value,
        ensure_ascii=False,
        sort_keys=True,
        separators=(",", ":"),
    ).encode("utf-8")
    return hashlib.sha256(serialized).hexdigest()


__all__ = [
    "ARTIFACT_SCHEMA_VERSION",
    "TemplateArtifact",
    "TemplateArtifactError",
    "TemplateArtifactReference",
    "TemplateVariable",
    "validate_template_artifact_reference",
]
