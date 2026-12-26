"""Scheduled scaling that coexists with the Express Mode managed policy.

Express Mode registers the Application Auto Scaling scalable target on
`ecs:service:DesiredCount` itself (the target's ARN is a GetAtt return value of
the service resource). Registering a second `AWS::ApplicationAutoScaling::ScalableTarget`
on the same resource ID would overwrite the managed target's bounds and, worse,
deregister it when the stack is deleted.

This stack therefore attaches scheduled
actions to the target Express Mode already owns, by calling
`application-autoscaling:PutScheduledAction` (and `DeleteScheduledAction` on
teardown) through an `AwsCustomResource`. The scheduled actions adjust the
target's MinCapacity/MaxCapacity window; the managed target-tracking policy
keeps optimizing task count within that window. The resource ID is built from
the real cluster and service names, never a hardcoded `default`.
"""

from aws_cdk import Stack
from aws_cdk import aws_ecs as ecs
from aws_cdk import aws_iam as iam
from aws_cdk import custom_resources as cr
from constructs import Construct

_SCALABLE_DIMENSION = "ecs:service:DesiredCount"
_SERVICE_NAMESPACE = "ecs"


class ScalingStack(Stack):
    """Morning scale-out and evening scale-in on the Express-managed scalable target."""

    def __init__(
        self,
        scope: Construct,
        construct_id: str,
        *,
        cluster_name: str,
        service_name: str,
        express_service: ecs.CfnExpressGatewayService,
        min_tasks: int,
        max_tasks: int,
        peak_min_tasks: int,
        scale_out_hour: int,
        scale_in_hour: int,
        **kwargs,
    ) -> None:
        super().__init__(scope, construct_id, **kwargs)

        # Built from the real cluster and service names.
        resource_id = f"service/{cluster_name}/{service_name}"

        scheduled_actions = [
            {
                "id": "MorningScaleOut",
                "name": f"{service_name}-morning-scale-out",
                # Raise the task floor before weekday peak hours (UTC).
                "schedule": f"cron(0 {scale_out_hour} ? * MON-FRI *)",
                "min_capacity": peak_min_tasks,
            },
            {
                "id": "EveningScaleIn",
                "name": f"{service_name}-evening-scale-in",
                # Lower the floor again off-peak.
                "schedule": f"cron(0 {scale_in_hour} ? * MON-FRI *)",
                "min_capacity": min_tasks,
            },
        ]

        # Least privilege: both actions support the ScalableTarget resource type
        # and the service-namespace/scalable-dimension condition keys, so scope
        # the grant to the one scalable target Express Mode registered for this
        # service, on the ECS DesiredCount dimension only.
        policy = cr.AwsCustomResourcePolicy.from_statements(
            [
                iam.PolicyStatement(
                    actions=[
                        "application-autoscaling:PutScheduledAction",
                        "application-autoscaling:DeleteScheduledAction",
                    ],
                    resources=[
                        express_service.attr_ecs_managed_resource_arns_auto_scaling_scalable_target
                    ],
                    conditions={
                        "StringEquals": {
                            "application-autoscaling:service-namespace": _SERVICE_NAMESPACE,
                            "application-autoscaling:scalable-dimension": _SCALABLE_DIMENSION,
                        }
                    },
                )
            ]
        )

        for action in scheduled_actions:
            common_params = {
                "ServiceNamespace": _SERVICE_NAMESPACE,
                "ScheduledActionName": action["name"],
                "ResourceId": resource_id,
                "ScalableDimension": _SCALABLE_DIMENSION,
            }
            custom_resource = cr.AwsCustomResource(
                self,
                action["id"],
                policy=policy,
                install_latest_aws_sdk=False,
                on_create=cr.AwsSdkCall(
                    service="application-auto-scaling",
                    action="PutScheduledAction",
                    parameters={
                        **common_params,
                        "Schedule": action["schedule"],
                        "ScalableTargetAction": {
                            # Keep the window inside (or equal to) the managed
                            # policy's bounds so both mechanisms stay consistent.
                            "MinCapacity": action["min_capacity"],
                            "MaxCapacity": max_tasks,
                        },
                    },
                    physical_resource_id=cr.PhysicalResourceId.of(action["name"]),
                ),
                on_update=cr.AwsSdkCall(
                    service="application-auto-scaling",
                    action="PutScheduledAction",
                    parameters={
                        **common_params,
                        "Schedule": action["schedule"],
                        "ScalableTargetAction": {
                            "MinCapacity": action["min_capacity"],
                            "MaxCapacity": max_tasks,
                        },
                    },
                    physical_resource_id=cr.PhysicalResourceId.of(action["name"]),
                ),
                on_delete=cr.AwsSdkCall(
                    service="application-auto-scaling",
                    action="DeleteScheduledAction",
                    parameters=common_params,
                ),
            )
            # The Express-managed scalable target must exist before
            # PutScheduledAction is called.
            custom_resource.node.add_dependency(express_service)
