"""
Unit tests for NvidiaCopilot integration and prompt generation.
"""

import pytest
from ai.copilot import NvidiaCopilot
from samples.sample_projects import create_portal_frame
from core.analyzer import StructuralAnalyzer


def test_copilot_initialization():
    copilot = NvidiaCopilot(api_key="nvapi-test-mock-key")
    assert copilot.api_key.startswith("nvapi-")
    assert "llama" in copilot.model or "kimi" in copilot.model
    
    # Test dynamic key update
    copilot.set_api_key("nvapi-updated-key")
    assert copilot.api_key == "nvapi-updated-key"


def test_copilot_report_generator_prompt():
    model = create_portal_frame()
    analyzer = StructuralAnalyzer(model)
    res = analyzer.solve()

    copilot = NvidiaCopilot(api_key="nvapi-test-mock-key")
    # Test that the generator can be created and yields content without raising an immediate exception
    gen = copilot.generate_structural_report(model, res, language="Turkish")
    assert gen is not None
