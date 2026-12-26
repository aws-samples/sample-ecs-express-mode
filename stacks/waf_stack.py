"""AWS WAF WebACL associated with the Express Mode managed ALB.

Express Mode owns the ALB; this stack attaches a REGIONAL WebACL with three
AWS Managed Rule groups to it using the ALB ARN attribute the service exposes.
"""

from aws_cdk import Stack
from aws_cdk import aws_ecs as ecs
from aws_cdk import aws_wafv2 as wafv2
from constructs import Construct


def _managed_rule(name: str, priority: int) -> wafv2.CfnWebACL.RuleProperty:
    """Build an AWS Managed Rules rule statement in count-nothing/block-default mode."""
    return wafv2.CfnWebACL.RuleProperty(
        name=name,
        priority=priority,
        override_action=wafv2.CfnWebACL.OverrideActionProperty(none={}),
        statement=wafv2.CfnWebACL.StatementProperty(
            managed_rule_group_statement=wafv2.CfnWebACL.ManagedRuleGroupStatementProperty(
                vendor_name="AWS",
                name=name,
            )
        ),
        visibility_config=wafv2.CfnWebACL.VisibilityConfigProperty(
            cloud_watch_metrics_enabled=True,
            metric_name=name,
            sampled_requests_enabled=True,
        ),
    )


class WafStack(Stack):
    """REGIONAL WebACL (Common, SQLi, KnownBadInputs) attached to the managed ALB."""

    def __init__(
        self,
        scope: Construct,
        construct_id: str,
        *,
        alb_arn: str,
        express_service: ecs.CfnExpressGatewayService,
        **kwargs,
    ) -> None:
        super().__init__(scope, construct_id, **kwargs)

        self.web_acl = wafv2.CfnWebACL(
            self,
            "WebAcl",
            scope="REGIONAL",
            default_action=wafv2.CfnWebACL.DefaultActionProperty(allow={}),
            visibility_config=wafv2.CfnWebACL.VisibilityConfigProperty(
                cloud_watch_metrics_enabled=True,
                metric_name="ExpressModeWebAcl",
                sampled_requests_enabled=True,
            ),
            rules=[
                _managed_rule("AWSManagedRulesCommonRuleSet", 0),
                _managed_rule("AWSManagedRulesSQLiRuleSet", 1),
                _managed_rule("AWSManagedRulesKnownBadInputsRuleSet", 2),
            ],
        )

        association = wafv2.CfnWebACLAssociation(
            self,
            "WebAclAssociation",
            resource_arn=alb_arn,
            web_acl_arn=self.web_acl.attr_arn,
        )
        # The ALB must exist before the association is attempted. The ARN is a
        # cross-stack GetAtt on the service, but make the ordering explicit.
        association.node.add_dependency(express_service)
