# ECS Express Mode CDK reference implementation

A deployable AWS CDK (Python) reference implementation that accompanies the blog post
"Deploy ECS Express Mode services with complementary resources using AWS CDK". It
deploys an
[Amazon ECS Express Mode](https://docs.aws.amazon.com/AmazonECS/latest/developerguide/express-service-overview.html)
service into a VPC that you define in code, using the native Express Mode network
configuration to place tasks across two Availability Zones. The CDK app defines three
complementary resources alongside the service:

- AWS WAF web ACL (three AWS Managed Rule groups) associated with the managed Application Load Balancer
- Scheduled scaling attached to the Application Auto Scaling target that Express Mode registers
- A CloudWatch dashboard and alarms for the ALB and the service

Express Mode owns the ALB, ACM certificate, target group, listener, service security
groups, log group, and the baseline target-tracking scaling policy. The CDK code in this
repository owns only the network foundation and the complementary resources. No CDK code recreates
anything Express Mode manages.

> **Reference implementation disclaimer:** this code is for learning and prototyping.
> Review and adapt the security, scaling, and networking configuration to your own
> requirements before using it in production.

## Architecture

The following diagram shows the architecture this reference implementation deploys. With the default `public_endpoint` value of `true`, the service runs in public subnets, so Express Mode creates an internet-facing ALB and assigns public IP addresses to the tasks.

![Architecture diagram](docs/architecture.jpg)

*Figure 1: An ECS Express Mode service in a CDK-defined VPC, with AWS WAF, scheduled scaling, and a CloudWatch dashboard defined alongside it*

The architecture includes these components:

1. The CDK app defines a VPC with public and private subnets in two Availability Zones and one NAT gateway. The `public_endpoint` context value chooses which subnets the service uses.
2. The `CfnExpressGatewayService` construct creates the Express Mode service in those subnets with a container image from Amazon ECR and a scaling configuration.
3. Express Mode provisions the ALB, ACM certificate, target group, security groups, scalable target, target tracking policy, and CloudWatch log group. It spreads tasks across both Availability Zones.
4. An AWS WAF web ACL attaches to the managed ALB using the ALB ARN that the construct exposes.
5. Scheduled actions on the Express Mode scalable target raise capacity before peak hours and reduce it during off-peak.
6. A CloudWatch dashboard displays ALB request count, target response time, HTTP 5xx count, and ECS CPU and memory utilization.

## Prerequisites

- An AWS account with permissions to create the resources above, bootstrapped for the
  CDK (`cdk bootstrap`)
- Python 3.12 or later. The virtual environment below must be created with a 3.12+
  interpreter, because `cdk.json` runs the app as `.venv/bin/python app.py`. If your
  default `python3` is older, create the environment with an explicit interpreter, for
  example `python3.12 -m venv .venv`.
- Node.js 20 or 22 and the AWS CDK CLI (verified with CLI `2.1132.0`). Newer Node
  releases print an end-of-life warning from the CDK CLI but still work.
- A running container builder: Docker, or [Finch](https://github.com/runfinch/finch).
  With Finch, start the VM once before you build: `finch vm init && finch vm start`
  (if `finch vm init` reports a disk already exists but `finch vm status` is
  `Nonexistent`, the previous VM was removed without its disk; delete the orphaned
  disk and re-run `finch vm init`).
- AWS CLI v2 with credentials configured

The construct library is pinned to `aws-cdk-lib==2.270.0` because the
`CfnExpressGatewayService` property and attribute names were verified against that exact
version (see [docs/verification.md](docs/verification.md)). Re-run `cdk synth` before floating it.

## Deploy

```bash
# Use a 3.12+ interpreter for the venv (see Prerequisites)
python3.12 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt

# 1. Network and ECR repository first
cdk deploy ExpressModeNetworkStack ExpressModeRepositoryStack --require-approval never

# 2. Build and push the sample image (must exist before the service deploys;
#    Express Mode resolves the tag to a digest at deployment time)
export AWS_ACCOUNT_ID=$(aws sts get-caller-identity --query Account --output text)
export AWS_REGION=$(aws configure get region)
REPO_URI="${AWS_ACCOUNT_ID}.dkr.ecr.${AWS_REGION}.amazonaws.com/express-sample-service"

aws ecr get-login-password --region "${AWS_REGION}" \
  | docker login --username AWS --password-stdin "${AWS_ACCOUNT_ID}.dkr.ecr.${AWS_REGION}.amazonaws.com"
docker build --platform linux/amd64 -t "${REPO_URI}:latest" sample_app/
docker push "${REPO_URI}:latest"
# Using Finch instead of Docker: replace `docker` with `finch` in the three commands above.
# The base image comes from the Amazon ECR Public Gallery
# (public.ecr.aws/docker/library/python), which allows unauthenticated pulls. If the
# build reports an expired token for public.ecr.aws, run `docker logout public.ecr.aws`.

# 3. Everything else
cdk deploy --all --require-approval never
```

The `ExpressModeServiceStack` prints an `Endpoint` output with the service hostname.
Capture it and verify the service:

```bash
ENDPOINT=$(aws cloudformation describe-stacks \
  --stack-name ExpressModeServiceStack \
  --query "Stacks[0].Outputs[?OutputKey=='Endpoint'].OutputValue" --output text)

curl "https://${ENDPOINT}/ping"              # {"status":"healthy"}
curl "https://${ENDPOINT}/"                   # service metadata
curl "https://${ENDPOINT}/load?seconds=30"    # burn CPU to exercise scaling
```

Allow a few minutes after the first deployment for DNS propagation of the endpoint.

## Configuration

All tunables are context variables in `cdk.json`; override any of them with
`cdk deploy -c key=value`.

| Context variable | Default | Purpose |
|---|---|---|
| `service_name` | `express-sample-service` | Express service and ECR repository name |
| `cluster_name` | `express-mode-cluster` | ECS cluster the service runs in (never the implicit `default`) |
| `container_port` | `8080` | Port the container listens on |
| `cpu` / `memory` | `512` / `1024` | Task sizing |
| `image_tag` | `latest` | Image tag the service deploys |
| `health_check_path` | `/ping` | ALB health check path |
| `public_endpoint` | `true` | `true`: public subnets, internet-facing ALB. `false`: private subnets, internal ALB |
| `min_tasks` / `max_tasks` | `2` / `10` | Bounds for the managed scaling target |
| `cpu_target_utilization` | `70` | Target value for the managed AVERAGE_CPU policy |
| `scale_out_hour` / `scale_in_hour` | `8` / `22` | Weekday scheduled actions (UTC) |
| `peak_min_tasks` | `5` | Task floor during peak hours |
| `enable_vpc_flow_logs` | `false` | VPC flow logs to CloudWatch |
| `alarm_5xx_threshold` | `10` | 5xx count alarm threshold (5-minute period) |
| `alarm_response_time_seconds` | `2` | Target response time alarm threshold |

Cost note: the sample uses a single NAT gateway to keep costs down; use one per AZ in
production for availability. Running the full sample incurs charges for the NAT gateway,
ALB, Fargate tasks, and WAF while deployed.

## Testing

```bash
pip install -r requirements-dev.txt
pytest
```

The tests synthesize the full app and assert the key resources per stack, including that
no second Application Auto Scaling scalable target is registered, that the scheduled-action
IAM policy is scoped to the Express-managed scalable target, and that no CDK code
creates the resources Express Mode manages.

## How scheduled scaling coexists with the managed policy

Express Mode registers the `ecs:service:DesiredCount` scalable target itself and owns it.
This repository does not register a second scalable target; instead it attaches scheduled
actions to the existing target by calling `application-autoscaling:PutScheduledAction`
through a CDK custom resource. The scheduled actions move the target's
MinCapacity/MaxCapacity window; the managed target-tracking policy keeps optimizing task
count inside that window. The custom resource's IAM policy allows only
`PutScheduledAction` and `DeleteScheduledAction` on the scalable target ARN that Express
Mode returns (`ECSManagedResourceArns.AutoScaling.ScalableTarget`), with conditions that
limit the calls to the `ecs` namespace and the `ecs:service:DesiredCount` dimension. See [docs/verification.md](docs/verification.md) for the verification
details.

## Cleaning up

```bash
cdk destroy --all
```

This removes every stack, including the ECR repository and its images. If you changed
the WAF or scaling stacks manually, delete those changes first so CloudFormation can
delete cleanly.

## Security

See [CONTRIBUTING.md](CONTRIBUTING.md#security-issue-notifications) for how to report
security issues.

## License

This library is licensed under the MIT-0 License. See the [LICENSE](LICENSE) file.
