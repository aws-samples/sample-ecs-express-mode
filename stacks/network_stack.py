"""Custom multi-AZ network foundation for the Express Mode service.

Express Mode manages the ALB, its security groups, the ACM certificate, and the
target group. This stack owns only what Express Mode does not: the VPC, the
subnets, and the security group attached to the tasks.
"""

from aws_cdk import Stack
from aws_cdk import aws_ec2 as ec2
from constructs import Construct


class NetworkStack(Stack):
    """VPC with 2 public + 2 private subnets across 2 AZs and a task security group."""

    def __init__(
        self,
        scope: Construct,
        construct_id: str,
        *,
        container_port: int,
        enable_flow_logs: bool = False,
        **kwargs,
    ) -> None:
        super().__init__(scope, construct_id, **kwargs)

        # Single NAT gateway keeps the sample cheap; use one per AZ in
        # production for availability (documented in the README).
        self.vpc = ec2.Vpc(
            self,
            "Vpc",
            max_azs=2,
            nat_gateways=1,
            subnet_configuration=[
                ec2.SubnetConfiguration(
                    name="public",
                    subnet_type=ec2.SubnetType.PUBLIC,
                    cidr_mask=24,
                ),
                ec2.SubnetConfiguration(
                    name="private",
                    subnet_type=ec2.SubnetType.PRIVATE_WITH_EGRESS,
                    cidr_mask=24,
                ),
            ],
        )

        if enable_flow_logs:
            self.vpc.add_flow_log("FlowLog")  # defaults to CloudWatch Logs

        # Security group for the Express Mode tasks. The managed ALB lives in
        # this VPC, so scoping ingress to the VPC CIDR on the container port
        # admits ALB health checks and traffic without opening the port wider.
        self.task_security_group = ec2.SecurityGroup(
            self,
            "TaskSecurityGroup",
            vpc=self.vpc,
            description="Express Mode task security group",
            allow_all_outbound=True,
        )
        self.task_security_group.add_ingress_rule(
            ec2.Peer.ipv4(self.vpc.vpc_cidr_block),
            ec2.Port.tcp(container_port),
            "Container port from within the VPC (managed ALB)",
        )

        self.private_subnets = self.vpc.private_subnets
        self.public_subnets = self.vpc.public_subnets
