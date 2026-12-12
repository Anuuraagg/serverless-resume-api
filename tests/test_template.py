"""Structural and security validation tests for template.yaml."""

from __future__ import annotations

import importlib
from pathlib import Path
from typing import Any

import yaml

TEMPLATE_PATH = Path(__file__).resolve().parent.parent / "template.yaml"


class _CloudFormationLoader(yaml.SafeLoader):
    """YAML loader that preserves CloudFormation intrinsic tags (!Ref, !Sub, etc.)."""


def _cfn_tag_constructor(loader: yaml.Loader, tag_suffix: str, node: yaml.Node) -> Any:
    if isinstance(node, yaml.ScalarNode):
        return {f"Fn::{tag_suffix}": loader.construct_scalar(node)}
    if isinstance(node, yaml.SequenceNode):
        return {f"Fn::{tag_suffix}": loader.construct_sequence(node)}
    if isinstance(node, yaml.MappingNode):
        return {f"Fn::{tag_suffix}": loader.construct_mapping(node)}
    return None


_CloudFormationLoader.add_multi_constructor("!", _cfn_tag_constructor)


def _load_template() -> dict[str, Any]:
    with TEMPLATE_PATH.open("r", encoding="utf-8") as handle:
        return yaml.load(handle, Loader=_CloudFormationLoader)


def test_template_core_sections_and_dynamodb_keys() -> None:
    template = _load_template()
    assert template["AWSTemplateFormatVersion"] == "2010-09-09"
    assert template["Transform"] == "AWS::Serverless-2016-10-31"

    resources = template["Resources"]
    ddb_props = resources["ResumeDynamoDBTable"]["Properties"]
    assert ddb_props["KeySchema"] == [
        {"AttributeName": "pk", "KeyType": "HASH"},
        {"AttributeName": "sk", "KeyType": "RANGE"},
    ]
    assert ddb_props["BillingMode"] == "PAY_PER_REQUEST"
    assert ddb_props["SSESpecification"]["SSEEnabled"] is True


def test_template_lambda_handlers_exist_and_are_callable() -> None:
    template = _load_template()
    resources = template["Resources"]

    lambda_resources = [
        res for res in resources.values() if res.get("Type") == "AWS::Serverless::Function"
    ]
    assert len(lambda_resources) == 5

    for fn in lambda_resources:
        handler_path = fn["Properties"]["Handler"]
        module_name, attr_name = handler_path.rsplit(".", 1)
        module = importlib.import_module(module_name)
        assert callable(getattr(module, attr_name))


def test_template_api_gateway_requires_api_key_and_usage_plan() -> None:
    template = _load_template()
    resources = template["Resources"]

    assert resources["ResumeRestApi"]["Properties"]["ApiKeySourceType"] == "HEADER"

    method_names = [
        name for name, res in resources.items() if res.get("Type") == "AWS::ApiGateway::Method"
    ]
    assert len(method_names) == 9
    for method_name in method_names:
        props = resources[method_name]["Properties"]
        assert props["ApiKeyRequired"] is True, f"{method_name} must require an API key"
        assert props["Integration"]["Type"] == "AWS_PROXY"

    deployment_deps = set(resources["ResumeApiDeployment"]["DependsOn"])
    assert set(method_names).issubset(deployment_deps)

    usage_plan = resources["ResumeUsagePlan"]["Properties"]
    assert "RateLimit" in usage_plan["Throttle"]
    assert "BurstLimit" in usage_plan["Throttle"]
    assert usage_plan["Quota"]["Period"] == "DAY"

    plan_key = resources["ResumeUsagePlanKey"]["Properties"]
    assert plan_key["KeyType"] == "API_KEY"
