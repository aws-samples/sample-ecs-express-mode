"""WafStack: WebACL rules and the ALB association."""

from aws_cdk.assertions import Match


def test_web_acl_regional_with_three_managed_rule_groups(waf_template):
    waf_template.resource_count_is("AWS::WAFv2::WebACL", 1)
    waf_template.has_resource_properties(
        "AWS::WAFv2::WebACL",
        Match.object_like(
            {
                "Scope": "REGIONAL",
                "DefaultAction": {"Allow": {}},
                "Rules": Match.array_with(
                    [
                        Match.object_like({"Name": "AWSManagedRulesCommonRuleSet"}),
                        Match.object_like({"Name": "AWSManagedRulesSQLiRuleSet"}),
                        Match.object_like({"Name": "AWSManagedRulesKnownBadInputsRuleSet"}),
                    ]
                ),
            }
        ),
    )


def test_association_targets_imported_alb_arn(waf_template):
    waf_template.resource_count_is("AWS::WAFv2::WebACLAssociation", 1)
    waf_template.has_resource_properties(
        "AWS::WAFv2::WebACLAssociation",
        Match.object_like({"ResourceArn": Match.object_like({"Fn::ImportValue": Match.any_value()})}),
    )
