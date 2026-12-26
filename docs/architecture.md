# Architecture notes

## Stack graph

```
NetworkStack ─────────────┐
RepositoryStack ──────────┤
                          ▼
                ExpressServiceStack
                          │
        ┌─────────────────┼──────────────────┐
        ▼                 ▼                  ▼
    WafStack        ScalingStack    ObservabilityStack
```

- `NetworkStack` exports the VPC, subnets, and task security group.
- `RepositoryStack` is separate so the container image can be pushed before the
  service stack deploys (Express Mode resolves the tag to a digest at deployment).
- `ExpressServiceStack` exports the service ARN, cluster name, service name, ALB
  ARN, and endpoint for the WAF, scaling, and observability stacks.

## Ownership boundaries

| Owned by Express Mode | Owned by this CDK app |
|---|---|
| ALB, HTTPS listener, listener rules | VPC, subnets, NAT gateway |
| ACM certificate | Task security group |
| Target group | ECS cluster (so the service is not in `default`) |
| Service + LB security groups (when not provided) | IAM roles (infrastructure, execution, task) |
| Log group | ECR repository |
| Scalable target + target-tracking policy | Scheduled actions on the managed target |
| Deployment canary alarm | WAF WebACL + association |
| | Dashboard + alarms |

## Endpoint scheme

The subnets passed in the service's `network_configuration` decide the managed
ALB's scheme:

- Public subnets: internet-facing ALB; tasks get public IPs (`assignPublicIp`).
- Private subnets: internal ALB; endpoint reachable only inside the VPC.

The first Express Mode service in a VPC pins the load balancer subnets for that
VPC. To switch the scheme, recreate the service.
