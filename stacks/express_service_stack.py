"""Express Mode service deployed declaratively with the L1 construct.

Express Mode provisions and owns the ALB, ACM certificate, target group,
listener, service security groups, log group, and the baseline target-tracking
scaling policy. This stack creates only what Express Mode requires as input:
the IAM roles, an ECS cluster (so the service does not land in the implicit
`default` cluster), and the `AWS::ECS::ExpressGatewayService` resource itself.

The subnets passed in `network_configuration` determine the managed ALB's
scheme: public subnets produce an internet-facing ALB (and tasks get public
IPs), private subnets produce an internal ALB reachable only inside the VPC.

Every property and attribute name below was verified against the pinned
aws-cdk-lib version by a passing `cdk synth` (see docs/verification.md).
"""

from typing import Sequence

from aws_cdk import CfnOutput, Stack
from aws_cdk import aws_ec2 as ec2
from aws_cdk import aws_ecr as ecr
from aws_cdk import aws_ecs as ecs
from aws_cdk import aws_iam as iam
from constructs import Construct


class ExpressServiceStack(Stack):
    """ECS Express Mode service in a custom VPC, plus its IAM roles."""

    def __init__(
        self,
        scope: Construct,
        construct_id: str,
        *,
        service_name: str,
        cluster_name: str,
        repository: ecr.IRepository,
        service_subnets: Sequence[ec2.ISubnet],
        task_security_group: ec2.ISecurityGroup,
        container_port: int,
        cpu: str,
        memory: str,
        image_tag: str,
        health_check_path: str,
        min_tasks: int,
        max_tasks: int,
        cpu_target_utilization: int,
        **kwargs,
    ) -> None:
        super().__init__(scope, construct_id, **kwargs)

        self.service_name = service_name
        self.cluster_name = cluster_name

        # Dedicated cluster. Without the `cluster` property Express Mode uses
        # the cluster named `default`; creating one keeps the Application Auto
        # Scaling resource ID (`service/{cluster}/{service}`) explicit.
        cluster = ecs.CfnCluster(self, "Cluster", cluster_name=cluster_name)

        # Infrastructure role: lets ECS provision the ALB, certificate, target
        # group, security groups, log group, and scaling policy for the service.
        infrastructure_role = iam.Role(
            self,
            "InfrastructureRole",
            assumed_by=iam.ServicePrincipal("ecs.amazonaws.com"),
            managed_policies=[
                iam.ManagedPolicy.from_aws_managed_policy_name(
                    "service-role/AmazonECSInfrastructureRoleforExpressGatewayServices"
                )
            ],
            description="Express Mode infrastructure role",
        )

        execution_role = iam.Role(
            self,
            "ExecutionRole",
            assumed_by=iam.ServicePrincipal("ecs-tasks.amazonaws.com"),
            managed_policies=[
                iam.ManagedPolicy.from_aws_managed_policy_name(
                    "service-role/AmazonECSTaskExecutionRolePolicy"
                )
            ],
            description="Express Mode task execution role",
        )

        # Task role: only what the sample needs (ECS Exec). Scope tighter, or
        # remove entirely, if your application does not call AWS APIs.
        task_role = iam.Role(
            self,
            "TaskRole",
            assumed_by=iam.ServicePrincipal("ecs-tasks.amazonaws.com"),
            description="Express Mode task role (ECS Exec only)",
        )
        task_role.add_to_policy(
            iam.PolicyStatement(
                actions=[
                    "ssmmessages:CreateControlChannel",
                    "ssmmessages:CreateDataChannel",
                    "ssmmessages:OpenControlChannel",
                    "ssmmessages:OpenDataChannel",
                ],
                resources=["*"],
            )
        )

        self.service = ecs.CfnExpressGatewayService(
            self,
            "ExpressService",
            infrastructure_role_arn=infrastructure_role.role_arn,
            cluster=cluster.ref,
            service_name=service_name,
            cpu=cpu,
            memory=memory,
            execution_role_arn=execution_role.role_arn,
            task_role_arn=task_role.role_arn,
            health_check_path=health_check_path,
            # The subnets drive both task placement and the managed ALB's
            # scheme: public subnets -> internet-facing ALB (tasks get public
            # IPs), private subnets -> internal ALB. See docs/verification.md.
            network_configuration=ecs.CfnExpressGatewayService.ExpressGatewayServiceNetworkConfigurationProperty(
                subnets=[subnet.subnet_id for subnet in service_subnets],
                security_groups=[task_security_group.security_group_id],
            ),
            primary_container=ecs.CfnExpressGatewayService.ExpressGatewayContainerProperty(
                image=f"{repository.repository_uri}:{image_tag}",
                container_port=container_port,
            ),
            scaling_target=ecs.CfnExpressGatewayService.ExpressGatewayScalingTargetProperty(
                auto_scaling_metric="AVERAGE_CPU",
                auto_scaling_target_value=cpu_target_utilization,
                min_task_count=min_tasks,
                max_task_count=max_tasks,
            ),
        )
        self.service.add_resource_dependency(cluster)

        # Attribute verified in docs/verification.md: the managed ALB ARN.
        self.alb_arn = (
            self.service.attr_ecs_managed_resource_arns_ingress_path_load_balancer_arn
        )
        self.endpoint = self.service.attr_endpoint
        self.service_arn = self.service.attr_service_arn

        CfnOutput(self, "ServiceArn", value=self.service_arn)
        CfnOutput(self, "ClusterName", value=cluster.ref)
        CfnOutput(self, "ServiceName", value=service_name)
        CfnOutput(self, "AlbArn", value=self.alb_arn)
        CfnOutput(self, "Endpoint", value=self.endpoint)
