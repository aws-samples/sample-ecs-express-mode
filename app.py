#!/usr/bin/env python3
"""CDK app entry point for the ECS Express Mode reference implementation.

Stack graph: network -> express service -> {waf, scaling, observability}.
All tunables come from cdk.json context (override with `cdk -c key=value`).
"""

import aws_cdk as cdk

from stacks.express_service_stack import ExpressServiceStack
from stacks.network_stack import NetworkStack
from stacks.repository_stack import RepositoryStack
from stacks.observability_stack import ObservabilityStack
from stacks.scaling_stack import ScalingStack
from stacks.waf_stack import WafStack


def build(app: cdk.App) -> None:
    """Instantiate every stack with cross-stack references wired in order."""

    def ctx(key: str):
        value = app.node.try_get_context(key)
        if value is None:
            raise ValueError(f"Missing required context value: {key}")
        return value

    container_port = int(ctx("container_port"))
    service_name = ctx("service_name")
    cluster_name = ctx("cluster_name")
    min_tasks = int(ctx("min_tasks"))
    max_tasks = int(ctx("max_tasks"))

    network = NetworkStack(
        app,
        "ExpressModeNetworkStack",
        container_port=container_port,
        enable_flow_logs=str(ctx("enable_vpc_flow_logs")).lower() == "true",
    )

    repository = RepositoryStack(
        app,
        "ExpressModeRepositoryStack",
        repository_name=service_name,
    )

    # Subnet choice sets the managed ALB scheme: public subnets give an
    # internet-facing endpoint, private subnets give an internal-only ALB.
    public_endpoint = str(ctx("public_endpoint")).lower() == "true"

    express = ExpressServiceStack(
        app,
        "ExpressModeServiceStack",
        service_name=service_name,
        cluster_name=cluster_name,
        repository=repository.repository,
        service_subnets=network.public_subnets if public_endpoint else network.private_subnets,
        task_security_group=network.task_security_group,
        container_port=container_port,
        cpu=str(ctx("cpu")),
        memory=str(ctx("memory")),
        image_tag=ctx("image_tag"),
        health_check_path=ctx("health_check_path"),
        min_tasks=min_tasks,
        max_tasks=max_tasks,
        cpu_target_utilization=int(ctx("cpu_target_utilization")),
    )
    express.add_stack_dependency(network)
    express.add_stack_dependency(repository)

    waf = WafStack(
        app,
        "ExpressModeWafStack",
        alb_arn=express.alb_arn,
        express_service=express.service,
    )
    waf.add_stack_dependency(express)

    scaling = ScalingStack(
        app,
        "ExpressModeScalingStack",
        cluster_name=cluster_name,
        service_name=service_name,
        express_service=express.service,
        min_tasks=min_tasks,
        max_tasks=max_tasks,
        peak_min_tasks=int(ctx("peak_min_tasks")),
        scale_out_hour=int(ctx("scale_out_hour")),
        scale_in_hour=int(ctx("scale_in_hour")),
    )
    scaling.add_stack_dependency(express)

    observability = ObservabilityStack(
        app,
        "ExpressModeObservabilityStack",
        alb_arn=express.alb_arn,
        cluster_name=cluster_name,
        service_name=service_name,
        alarm_5xx_threshold=int(ctx("alarm_5xx_threshold")),
        alarm_response_time_seconds=float(ctx("alarm_response_time_seconds")),
    )
    observability.add_stack_dependency(express)


if __name__ == "__main__":
    app = cdk.App()
    build(app)
    app.synth()
