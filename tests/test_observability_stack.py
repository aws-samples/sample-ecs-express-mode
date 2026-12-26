"""ObservabilityStack: dashboard widgets and alarms."""

import json

from aws_cdk.assertions import Match


def test_dashboard_has_five_widgets(observability_template):
    observability_template.resource_count_is("AWS::CloudWatch::Dashboard", 1)
    dashboards = observability_template.find_resources("AWS::CloudWatch::Dashboard")
    body = json.dumps(list(dashboards.values()))
    for title in [
        "ALB request count",
        "ALB target response time",
        "ALB HTTP 5xx count",
        "ECS CPU utilization",
        "ECS memory utilization",
    ]:
        assert title in body, f"missing widget: {title}"


def test_alarms(observability_template):
    observability_template.resource_count_is("AWS::CloudWatch::Alarm", 2)
    observability_template.has_resource_properties(
        "AWS::CloudWatch::Alarm",
        Match.object_like({"MetricName": "HTTPCode_Target_5XX_Count", "Threshold": 10}),
    )
    observability_template.has_resource_properties(
        "AWS::CloudWatch::Alarm",
        Match.object_like({"MetricName": "TargetResponseTime", "Threshold": 2}),
    )
