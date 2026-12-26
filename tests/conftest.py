"""Shared fixtures: build the full app once, expose per-stack templates."""

import json
from pathlib import Path

import aws_cdk as cdk
import pytest
from aws_cdk.assertions import Template

import app as cdk_app

_CONTEXT = json.loads((Path(__file__).parent.parent / "cdk.json").read_text())["context"]


@pytest.fixture(scope="session")
def synthesized_app() -> cdk.cx_api.CloudAssembly:
    """Synthesize the real app wiring with the real cdk.json context."""
    app = cdk.App(context=_CONTEXT)
    cdk_app.build(app)
    return app.synth()


def _template(assembly: cdk.cx_api.CloudAssembly, stack_name: str) -> Template:
    return Template.from_json(assembly.get_stack_by_name(stack_name).template)


@pytest.fixture(scope="session")
def network_template(synthesized_app) -> Template:
    return _template(synthesized_app, "ExpressModeNetworkStack")


@pytest.fixture(scope="session")
def service_template(synthesized_app) -> Template:
    return _template(synthesized_app, "ExpressModeServiceStack")


@pytest.fixture(scope="session")
def waf_template(synthesized_app) -> Template:
    return _template(synthesized_app, "ExpressModeWafStack")


@pytest.fixture(scope="session")
def scaling_template(synthesized_app) -> Template:
    return _template(synthesized_app, "ExpressModeScalingStack")


@pytest.fixture(scope="session")
def observability_template(synthesized_app) -> Template:
    return _template(synthesized_app, "ExpressModeObservabilityStack")
