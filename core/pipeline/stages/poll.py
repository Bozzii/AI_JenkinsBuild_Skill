"""PollStage —— 轮询等待 Jenkins 构建完成。包装 common.poll_build()。"""
from core.pipeline.stages.base import Stage
from core.types.enums import BuildResult


RESULT_MAP = {
    "SUCCESS": BuildResult.SUCCESS,
    "FAILURE": BuildResult.FAILURE,
    "ABORTED": BuildResult.ABORTED,
    "UNSTABLE": BuildResult.UNSTABLE,
    "NOT_BUILT": BuildResult.NOT_BUILT,
}


class PollStage(Stage):
    name = "poll"
    preconditions = ["build.build_num"]
    writes = ["build"]

    def __init__(self, interval: int = 10, max_attempts: int = 180):
        self.interval = interval
        self.max_attempts = max_attempts

    def run(self, ctx):
        from common import poll_build, format_duration

        result_str, info = poll_build(
            ctx.build.info.get("_job") or ctx.request.job,
            ctx.request.branch,
            ctx.build.build_num,
            is_multibranch=ctx.build.is_multibranch,
            interval=self.interval,
            max_attempts=self.max_attempts,
        )

        ctx.build.result = RESULT_MAP.get(result_str, BuildResult.UNKNOWN)
        ctx.build.duration = format_duration(info)
        ctx.build.info = info or {}
        return ctx
