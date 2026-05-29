"""BuildPipeline —— Stage 调度引擎。"""
from core.types.enums import (
    RuntimeState, FailureSeverity, StageExecutionPolicy, BuildFailureType,
)
from core.pipeline.stages.base import FailureDecision
from core.pipeline.guard import WriteGuardProxy


class BuildPipeline:
    """按序执行 Stage 列表。

    调度逻辑：
    - should_run: 只依赖 preconditions (Data Dependency)，不依赖 RuntimeState
    - handle_failure: Failure Enrichment + Runtime Transition → 返回 FailureDecision
    - Pipeline 只消费 FailureDecision
    """

    def __init__(self, stages):
        self.stages = stages

    def run(self, ctx):
        for stage in self.stages:
            if not self._should_run(stage, ctx):
                ctx.add_timeline(stage.name, "skipped")
                continue

            ctx.add_timeline(stage.name, "started")
            try:
                proxy = WriteGuardProxy(ctx, stage.writes)
                result = stage.run(proxy)
                if result is not None and result is not proxy:
                    ctx = result
                ctx.add_timeline(stage.name, "ok")
            except Exception as e:
                decision = self._handle_failure(stage, ctx, e)
                ctx.runtime.state = decision.state
                ctx.add_timeline(
                    stage.name, "failed",
                    detail=ctx.failure.type.value.code if ctx.failure.type else str(e),
                )
                if not decision.should_continue:
                    break
        return ctx

    def _should_run(self, stage, ctx) -> bool:
        return stage.check_preconditions(ctx)

    def _handle_failure(self, stage, ctx, error) -> FailureDecision:
        failure = self._classify(error)
        ctx.failure.type = failure

        meta = failure.value
        return FailureDecision(
            state=(
                RuntimeState.FAILED if meta.severity == FailureSeverity.CRITICAL
                else RuntimeState.DEGRADED if meta.severity == FailureSeverity.ERROR
                else RuntimeState.HEALTHY
            ),
            should_continue=(
                meta.execution_policy != StageExecutionPolicy.STOP_PIPELINE
            ),
            should_retry=meta.retryable,
            should_notify=True,
        )

    def _classify(self, error) -> BuildFailureType:
        msg = str(error).lower()
        if "timeout" in msg or "timed out" in msg:
            return BuildFailureType.NETWORK_TIMEOUT
        if "trigger" in msg:
            return BuildFailureType.TRIGGER_FAILED
        if "download" in msg:
            return BuildFailureType.DOWNLOAD_FAILED
        if "install" in msg:
            return BuildFailureType.INSTALL_FAILED
        if "changelog" in msg:
            return BuildFailureType.CHANGELOG_EMPTY
        if "not found" in msg or "missing" in msg:
            return BuildFailureType.ARTIFACT_NOT_FOUND
        return BuildFailureType.UNKNOWN
