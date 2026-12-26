"""ECR repository for the sample image.

Kept in its own stack so the image can be built and pushed before the Express
Mode service (which references the image) is deployed.
"""

from aws_cdk import CfnOutput, RemovalPolicy, Stack
from aws_cdk import aws_ecr as ecr
from constructs import Construct


class RepositoryStack(Stack):
    """ECR repository with a deterministic name for copy-pasteable push commands."""

    def __init__(
        self,
        scope: Construct,
        construct_id: str,
        *,
        repository_name: str,
        **kwargs,
    ) -> None:
        super().__init__(scope, construct_id, **kwargs)

        self.repository = ecr.Repository(
            self,
            "Repository",
            repository_name=repository_name,
            removal_policy=RemovalPolicy.DESTROY,
            empty_on_delete=True,
        )

        CfnOutput(self, "RepositoryUri", value=self.repository.repository_uri)
