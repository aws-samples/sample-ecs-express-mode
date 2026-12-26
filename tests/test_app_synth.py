"""Full-app synth smoke test."""


def test_full_app_synthesizes_all_stacks(synthesized_app):
    stack_names = {stack.stack_name for stack in synthesized_app.stacks}
    assert stack_names == {
        "ExpressModeNetworkStack",
        "ExpressModeRepositoryStack",
        "ExpressModeServiceStack",
        "ExpressModeWafStack",
        "ExpressModeScalingStack",
        "ExpressModeObservabilityStack",
    }
