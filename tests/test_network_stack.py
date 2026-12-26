"""NetworkStack: subnets, NAT, and the task security group."""

from aws_cdk.assertions import Match


def test_vpc_has_four_subnets_across_two_azs(network_template):
    network_template.resource_count_is("AWS::EC2::VPC", 1)
    network_template.resource_count_is("AWS::EC2::Subnet", 4)


def test_single_nat_gateway(network_template):
    network_template.resource_count_is("AWS::EC2::NatGateway", 1)


def test_task_security_group_allows_container_port_from_vpc(network_template):
    network_template.has_resource_properties(
        "AWS::EC2::SecurityGroup",
        Match.object_like(
            {
                "SecurityGroupIngress": [
                    Match.object_like({"FromPort": 8080, "ToPort": 8080, "IpProtocol": "tcp"})
                ]
            }
        ),
    )
