"""ExpressServiceStack: the ExpressGatewayService resource and its inputs."""

from aws_cdk.assertions import Match


def test_express_gateway_service_synthesizes(service_template):
    service_template.resource_count_is("AWS::ECS::ExpressGatewayService", 1)
    service_template.has_resource_properties(
        "AWS::ECS::ExpressGatewayService",
        Match.object_like(
            {
                "ServiceName": "express-sample-service",
                "Cluster": Match.any_value(),
                "HealthCheckPath": "/ping",
                "NetworkConfiguration": Match.object_like(
                    {
                        "Subnets": Match.any_value(),
                        "SecurityGroups": Match.any_value(),
                    }
                ),
                "PrimaryContainer": Match.object_like({"ContainerPort": 8080}),
                "ScalingTarget": {
                    "AutoScalingMetric": "AVERAGE_CPU",
                    "AutoScalingTargetValue": 70,
                    "MinTaskCount": 2,
                    "MaxTaskCount": 10,
                },
            }
        ),
    )


def test_cluster_is_created_not_default(service_template):
    service_template.resource_count_is("AWS::ECS::Cluster", 1)
    service_template.has_resource_properties(
        "AWS::ECS::Cluster", {"ClusterName": "express-mode-cluster"}
    )


def test_no_alb_or_target_group_created_by_cdk(service_template):
    """Express Mode owns the ALB stack; the CDK code must not recreate it."""
    service_template.resource_count_is("AWS::ElasticLoadBalancingV2::LoadBalancer", 0)
    service_template.resource_count_is("AWS::ElasticLoadBalancingV2::TargetGroup", 0)
    service_template.resource_count_is("AWS::CertificateManager::Certificate", 0)


def test_roles_use_expected_managed_policies(service_template):
    service_template.has_resource_properties(
        "AWS::IAM::Role",
        Match.object_like(
            {
                "ManagedPolicyArns": [
                    Match.object_like(
                        {
                            "Fn::Join": Match.array_with(
                                [
                                    Match.array_with(
                                        [
                                            ":iam::aws:policy/service-role/AmazonECSInfrastructureRoleforExpressGatewayServices"
                                        ]
                                    )
                                ]
                            )
                        }
                    )
                ]
            }
        ),
    )
