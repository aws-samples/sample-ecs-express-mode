"""ScalingStack: scheduled actions via PutScheduledAction, no second scalable target."""
import json

from aws_cdk.assertions import Match

_SCHEDULED_ACTIONS = [
    "application-autoscaling:PutScheduledAction",
    "application-autoscaling:DeleteScheduledAction",
]


def test_no_scalable_target_registered(scaling_template):
    """Express Mode owns the scalable target; the stack must not register one."""
    scaling_template.resource_count_is("AWS::ApplicationAutoScaling::ScalableTarget", 0)


def test_two_scheduled_action_custom_resources(scaling_template):
    resources = scaling_template.find_resources("Custom::AWS")
    assert len(resources) == 2
    payload = json.dumps(list(resources.values()))
    assert "PutScheduledAction" in payload
    assert "service/express-mode-cluster/express-sample-service" in payload
    assert "ecs:service:DesiredCount" in payload


def test_delete_removes_scheduled_actions(scaling_template):
    resources = scaling_template.find_resources("Custom::AWS")
    payload = json.dumps(list(resources.values()))
    assert "DeleteScheduledAction" in payload


def _scheduled_action_statements(scaling_template) -> list[dict]:
    statements = []
    for policy in scaling_template.find_resources("AWS::IAM::Policy").values():
        for statement in policy["Properties"]["PolicyDocument"]["Statement"]:
            actions = statement["Action"]
            actions = actions if isinstance(actions, list) else [actions]
            if set(actions) & set(_SCHEDULED_ACTIONS):
                statements.append(statement)
    return statements


def test_scheduled_action_policy_is_scoped_to_express_scalable_target(scaling_template):
    """Least privilege: no wildcard resource, only the Express-managed scalable target."""
    statements = _scheduled_action_statements(scaling_template)
    assert statements, "expected a policy statement for the scheduled-action calls"
    for statement in statements:
        assert sorted(statement["Action"]) == sorted(_SCHEDULED_ACTIONS)
        resources = statement["Resource"]
        resources = resources if isinstance(resources, list) else [resources]
        assert "*" not in resources
        # The ARN is the Express service's ScalableTarget return value, imported
        # from ExpressModeServiceStack.
        assert len(resources) == 1
        assert "Fn::ImportValue" in resources[0]
        assert "ECSManagedResourceArnsAutoScalingScalableTarget" in json.dumps(resources[0])


def test_scheduled_action_policy_restricts_namespace_and_dimension(scaling_template):
    for statement in _scheduled_action_statements(scaling_template):
        assert statement["Condition"] == {
            "StringEquals": {
                "application-autoscaling:service-namespace": "ecs",
                "application-autoscaling:scalable-dimension": "ecs:service:DesiredCount",
            }
        }


def test_no_wildcard_resource_in_scaling_stack_policies(scaling_template):
    scaling_template.has_resource_properties(
        "AWS::IAM::Policy",
        {"PolicyDocument": {"Statement": Match.array_with([Match.object_like({"Effect": "Allow"})])}},
    )
    for policy in scaling_template.find_resources("AWS::IAM::Policy").values():
        for statement in policy["Properties"]["PolicyDocument"]["Statement"]:
            assert statement.get("Resource") != "*"
