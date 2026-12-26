# Verification notes

These notes record the versions, API names, and deployment behavior that this
reference implementation was verified against. Everything below was checked
against the installed construct library and the AWS documentation, and
confirmed by `cdk synth` and a full `cdk deploy --all`.

## Verified versions

| Component | Version |
|---|---|
| `aws-cdk-lib` (Python) | 2.270.0 (pinned in `requirements.txt`) |
| AWS CDK CLI | 2.1132.0 |
| Python | 3.12 |

## `CfnExpressGatewayService` API names (aws-cdk-lib 2.270.0)

The construct is `aws_cdk.aws_ecs.CfnExpressGatewayService` (CloudFormation type
`AWS::ECS::ExpressGatewayService`).

Constructor properties (verified by inspection of the installed package and a passing synth):

- `infrastructure_role_arn` (str, required)
- `cluster` (str, optional; short name or full ARN; defaults to `default`; update requires replacement)
- `cpu` (str, default "256"), `memory` (str, default "512")
- `execution_role_arn`, `task_role_arn`, `task_definition_arn` (str)
- `health_check_path` (str, default "/")
- `network_configuration`: `ExpressGatewayServiceNetworkConfigurationProperty(subnets=[...], security_groups=[...])` - exactly two fields, both lists of IDs
- `primary_container`: `ExpressGatewayContainerProperty(image=..., aws_logs_configuration=..., command=..., container_port=..., environment=..., repository_credentials=..., secrets=...)`
- `scaling_target`: `ExpressGatewayScalingTargetProperty(auto_scaling_metric=..., auto_scaling_target_value=..., max_task_count=..., min_task_count=...)`
  - `auto_scaling_metric` allowed values: `AVERAGE_CPU | AVERAGE_MEMORY | REQUEST_COUNT_PER_TARGET` (service default is CPU at target value 60)
- `service_name` (str, optional; update requires replacement)
- `tags`

Attributes (Fn::GetAtt) used by this repository and related to it:

- `attr_ecs_managed_resource_arns_ingress_path_load_balancer_arn` - the managed ALB ARN (the WAF association and the dashboard consume it)
- `attr_ecs_managed_resource_arns_auto_scaling_scalable_target` - ARN of the Application Auto Scaling scalable target that Express Mode registers (the scheduled-scaling IAM policy is scoped to it)
- `attr_ecs_managed_resource_arns_auto_scaling_application_auto_scaling_policies` - managed scaling policy ARNs
- `attr_ecs_managed_resource_arns_ingress_path_certificate_arn`, `..._listener_arn`, `..._listener_rule_arn`, `..._target_group_arns`, `..._load_balancer_security_groups`
- `attr_ecs_managed_resource_arns_log_groups`, `attr_ecs_managed_resource_arns_service_security_groups`, `attr_ecs_managed_resource_arns_metric_alarms`
- `attr_endpoint` - the HTTPS endpoint URL of the service
- `attr_service_arn`, `attr_status`, `attr_created_at`, `attr_updated_at`

## Cluster reference for the Application Auto Scaling resource ID

- If no `cluster` property is passed, Express Mode places the service in the
  cluster named `default`. A hardcoded `service/default/{service}` resource ID
  is therefore only accidentally correct.
- This repository creates a dedicated `AWS::ECS::Cluster` and passes its name
  through the `cluster` property, then builds the scaling resource ID as
  `service/{cluster_name}/{service_name}` from the same values. The resource ID
  stays in step with the cluster the service runs in.

## Managed scaling and scheduled scaling on one scalable target

- Express Mode registers the scalable target on `ecs:service:DesiredCount`
  and owns it. The construct exposes
  `attr_ecs_managed_resource_arns_auto_scaling_scalable_target`: the scalable
  target ARN is a GetAtt return value of the service resource, so the target
  exists as soon as the service reaches CREATE_COMPLETE.
- This repository doesn't register a second
  `AWS::ApplicationAutoScaling::ScalableTarget`. RegisterScalableTarget on the
  same resource ID would overwrite the managed target's bounds, and deleting a
  CDK-owned target on stack teardown would deregister the target Express Mode
  created. Instead, the scaling stack attaches scheduled actions to the
  existing target by calling `application-autoscaling:PutScheduledAction`
  (and `DeleteScheduledAction` on teardown) through a CDK `AwsCustomResource`.
- Scheduled actions adjust `MinCapacity`/`MaxCapacity` on the existing target,
  which is the documented pattern for combining scheduled scaling with target
  tracking: target tracking keeps optimizing within the window the schedule
  sets. Keep the scheduled bounds inside the service's `scaling_target`
  min/max unless you intend to widen them.
- Schedules use UTC. `PutScheduledAction` also accepts an optional `Timezone`
  parameter if you want local-time schedules.
- A later update to the service's `scaling_target` causes Express Mode to
  re-apply its bounds to the scalable target; re-running the scaling stack (or
  waiting for the next scheduled action) restores the schedule's floor.

## Dashboard request-count widget

`stacks/observability_stack.py` keeps the ALB request-count `GraphWidget`
self-contained (single metric, one dimension parsed from the ALB ARN) so it's
easy to copy into your own dashboards.

## Deployment validation (us-east-1)

- [x] All six stacks deployed successfully (`cdk deploy`, CDK CLI 2.1132.0)
- [x] `curl https://<endpoint>/ping` returned `{"status":"healthy"}`; `/` and `/load` also verified
- [x] PutScheduledAction against the Express-managed scalable target succeeded with no
      duplicate-registration or conflicting-policy error on `ecs:service:DesiredCount`.
      Post-deploy state (verified with `describe-scalable-targets` / `describe-scheduled-actions` /
      `describe-scaling-policies`): exactly one scalable target (min 2 / max 10, registered by
      Express Mode), both scheduled actions attached to it, and the managed
      `TargetTrackingScaling` policy intact alongside them.
- [x] WAF web ACL associated with the Express-managed ALB (confirmed with `list-resources-for-web-acl`)
- [x] Dashboard `<service>-observability` created with all five widgets
- [x] `cdk destroy --all` cleaned up

### Behavior observed during deployment

1. **The `network_configuration` subnets determine the managed ALB's scheme.**
   Private subnets produce an internal ALB (the endpoint isn't reachable from
   the internet); public subnets produce an internet-facing ALB and Express
   Mode turns on `assignPublicIp` for the tasks. Confirmed by deploying both
   ways and checking `describe-load-balancers` (`Scheme: internal` compared to
   `internet-facing`). See "Network configuration defaults" in the Express Mode
   developer guide. The first Express Mode service in a VPC sets the load
   balancer subnets for that VPC, so changing the scheme means recreating the
   service.
2. **AwsCustomResource SDK service name.** The Lambda function behind
   `AwsCustomResource` uses AWS SDK for JavaScript v3 package names: the
   correct `service` value is `application-auto-scaling`
   (`@aws-sdk/client-application-auto-scaling`), not
   `application-autoscaling`. The IAM action prefix remains
   `application-autoscaling:`.
3. **Deploy order matters for the image.** The ECR repository lives in its own
   stack so the image can be pushed before the service stack deploys; Express
   Mode resolves the tag to a digest at deployment (versionConsistency), so
   the tag must exist when the service is created.
