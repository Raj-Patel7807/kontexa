"""Unit tests for versioned prompt templates, registry, and variable validation."""

import pytest

from kontexa.ai.exceptions import PromptTemplateError
from kontexa.ai.templates import (
    PromptTemplate,
    PromptTemplateRegistry,
    default_registry,
)


def test_prompt_template_successful_render() -> None:
    """Template renders properly when all required and optional variables are supplied."""
    template = PromptTemplate(
        name="test_prompt",
        version="v1",
        description="Test template",
        required_variables={"component", "action"},
        optional_variables={"target"},
        template="Action: {action} on {component}. Target: {target}",
    )

    result = template.render(component="Database", action="Optimize", target="PostgreSQL")
    assert result == "Action: Optimize on Database. Target: PostgreSQL"


def test_prompt_template_optional_variable_omitted() -> None:
    """Optional variables default to empty string when not provided."""
    template = PromptTemplate(
        name="test_prompt",
        version="v1",
        description="Test template",
        required_variables={"component"},
        optional_variables={"note"},
        template="Component: {component}. Note: '{note}'",
    )

    result = template.render(component="Redis")
    assert result == "Component: Redis. Note: ''"


def test_prompt_template_missing_required_variable_raises_error() -> None:
    """Missing required variables raise PromptTemplateError detailing missing keys."""
    template = PromptTemplate(
        name="test_prompt",
        version="v1",
        description="Test template",
        required_variables={"author", "ticket_id"},
        template="Ticket {ticket_id} by {author}",
    )

    with pytest.raises(PromptTemplateError) as exc_info:
        template.render(author="Alice")

    assert "ticket_id" in str(exc_info.value)
    assert "Missing required template variables" in str(exc_info.value)


def test_prompt_template_registry_versioning() -> None:
    """Registry supports registering multiple versions and retrieves the latest by default."""
    registry = PromptTemplateRegistry()

    v1 = PromptTemplate(
        name="review_code",
        version="v1",
        description="V1 code review",
        required_variables={"code"},
        template="Review v1: {code}",
    )
    v2 = PromptTemplate(
        name="review_code",
        version="v2",
        description="V2 code review",
        required_variables={"code"},
        template="Review v2: {code}",
    )

    registry.register(v1)
    registry.register(v2)

    # Specific version retrieval
    t_v1 = registry.get("review_code", "v1")
    assert t_v1.version == "v1"
    assert t_v1.render(code="print(1)") == "Review v1: print(1)"

    t_v2 = registry.get("review_code", "v2")
    assert t_v2.version == "v2"
    assert t_v2.render(code="print(2)") == "Review v2: print(2)"

    # Latest version retrieval when version is None
    latest = registry.get("review_code")
    assert latest.version == "v2"


def test_prompt_template_registry_unknown_template_raises_error() -> None:
    """Requesting an unregistered template name or version raises PromptTemplateError."""
    registry = PromptTemplateRegistry()

    with pytest.raises(PromptTemplateError) as exc_info:
        registry.get("non_existent_prompt")
    assert "No prompt template registered" in str(exc_info.value)

    t = PromptTemplate(
        name="sample",
        version="v1",
        description="Sample",
        required_variables=set(),
        template="Static prompt",
    )
    registry.register(t)

    with pytest.raises(PromptTemplateError) as exc_info:
        registry.get("sample", "v99")
    assert "does not have version 'v99'" in str(exc_info.value)


def test_default_built_in_templates_registered() -> None:
    """Verify built-in prompt templates are registered with correct defaults."""
    templates = default_registry.list_templates()
    template_names = {t.name for t in templates}

    assert "system_chat" in template_names
    assert "code_explanation" in template_names
    assert "bug_investigation" in template_names
    assert "test_generation" in template_names

    # Test rendering system_chat
    system_chat = default_registry.get("system_chat", "v1")
    rendered = system_chat.render(workspace_name="Acme Corp", project_name="Kontexa Engine")
    assert "Acme Corp" in rendered
    assert "Kontexa Engine" in rendered
    assert "Security & Safety" in rendered
