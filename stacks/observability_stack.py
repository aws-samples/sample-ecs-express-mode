"""CloudWatch dashboard and alarms for the Express Mode service.

The ALB metrics need the `LoadBalancer` dimension in its short form
(`app/<name>/<id>`), which is derived from the ALB ARN attribute the Express
Mode service exposes. The ECS metrics use the cluster and service names.

The request-count widget is deliberately minimal so it can be reproduced
inline in the companion blog post.
"""

from aws_cdk import Duration, Fn, Stack
from aws_cdk import aws_cloudwatch as cw
from constructs import Construct


class ObservabilityStack(Stack):
    """Dashboard (5 widgets) plus 5xx and response-time alarms."""

    def __init__(
        self,
        scope: Construct,
        construct_id: str,
        *,
        alb_arn: str,
        cluster_name: str,
        service_name: str,
        alarm_5xx_threshold: int,
        alarm_response_time_seconds: float,
        **kwargs,
    ) -> None:
        super().__init__(scope, construct_id, **kwargs)

        # arn:aws:elasticloadbalancing:region:account:loadbalancer/app/<name>/<id>
        # -> dimension value "app/<name>/<id>"
        alb_dimension = Fn.select(1, Fn.split(":loadbalancer/", alb_arn))

        def alb_metric(name: str, statistic: str) -> cw.Metric:
            return cw.Metric(
                namespace="AWS/ApplicationELB",
                metric_name=name,
                dimensions_map={"LoadBalancer": alb_dimension},
                statistic=statistic,
                period=Duration.minutes(1),
            )

        def ecs_metric(name: str) -> cw.Metric:
            return cw.Metric(
                namespace="AWS/ECS",
                metric_name=name,
                dimensions_map={
                    "ClusterName": cluster_name,
                    "ServiceName": service_name,
                },
                statistic="Average",
                period=Duration.minutes(1),
            )

        request_count = alb_metric("RequestCount", "Sum")
        response_time = alb_metric("TargetResponseTime", "Average")
        http_5xx = alb_metric("HTTPCode_Target_5XX_Count", "Sum")
        cpu = ecs_metric("CPUUtilization")
        memory = ecs_metric("MemoryUtilization")

        # Minimal, self-contained widget, also shown in the companion blog post.
        request_count_widget = cw.GraphWidget(
            title="ALB request count",
            left=[request_count],
            width=12,
        )

        self.dashboard = cw.Dashboard(
            self,
            "Dashboard",
            dashboard_name=f"{service_name}-observability",
        )
        self.dashboard.add_widgets(
            request_count_widget,
            cw.GraphWidget(title="ALB target response time", left=[response_time], width=12),
        )
        self.dashboard.add_widgets(
            cw.GraphWidget(title="ALB HTTP 5xx count", left=[http_5xx], width=8),
            cw.GraphWidget(title="ECS CPU utilization (%)", left=[cpu], width=8),
            cw.GraphWidget(title="ECS memory utilization (%)", left=[memory], width=8),
        )

        self.http_5xx_alarm = cw.Alarm(
            self,
            "Http5xxAlarm",
            metric=http_5xx.with_(period=Duration.minutes(5)),
            threshold=alarm_5xx_threshold,
            evaluation_periods=1,
            comparison_operator=cw.ComparisonOperator.GREATER_THAN_THRESHOLD,
            treat_missing_data=cw.TreatMissingData.NOT_BREACHING,
            alarm_description="High rate of HTTP 5xx responses from targets",
        )

        self.response_time_alarm = cw.Alarm(
            self,
            "ResponseTimeAlarm",
            metric=response_time.with_(period=Duration.minutes(5)),
            threshold=alarm_response_time_seconds,
            evaluation_periods=3,
            comparison_operator=cw.ComparisonOperator.GREATER_THAN_THRESHOLD,
            treat_missing_data=cw.TreatMissingData.NOT_BREACHING,
            alarm_description="Sustained high target response time",
        )
