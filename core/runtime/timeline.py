"""RuntimeContext — 构建流程运行时状态追踪。

提供 Timeline 可观测性，为 Retry/Resume/Debug 铺路。
"""
import time
from dataclasses import dataclass, field
from typing import Optional

from core.types.enums import BuildFailureType


@dataclass
class TimelineEvent:
    stage: str
    status: str
    duration: float = 0.0
    detail: str = ""
    timestamp: float = field(default_factory=time.time)


class RuntimeContext:
    """构建流程的一次性运行时上下文。

    追踪每个阶段的耗时和结果，以及遇到的失败类型。
    不负责决策——只负责记录。决策由 Recovery 层做。
    """

    def __init__(self):
        self.timeline: list[TimelineEvent] = []
        self.failure_type: Optional[BuildFailureType] = None
        self.recovery_actions: list[str] = []
        self._stage_start: dict[str, float] = {}

    def start_stage(self, stage: str):
        self._stage_start[stage] = time.time()
        self.timeline.append(TimelineEvent(stage=stage, status="started"))

    def end_stage(self, stage: str, status: str, detail: str = ""):
        start = self._stage_start.pop(stage, time.time())
        self.timeline.append(TimelineEvent(
            stage=stage,
            status=status,
            duration=round(time.time() - start, 2),
            detail=detail,
        ))

    def record_failure(self, failure_type: BuildFailureType, detail: str = ""):
        self.failure_type = failure_type
        last = self.timeline[-1] if self.timeline else None
        if last and last.status == "started":
            self.end_stage(last.stage, failure_type.value.code, detail)

    def add_recovery_action(self, action: str):
        self.recovery_actions.append(action)

    def has_recovery(self) -> bool:
        return len(self.recovery_actions) > 0

    def summary(self) -> str:
        """生成可读的 Timeline 摘要，用于调试输出。"""
        lines = ["Timeline:"]
        for ev in self.timeline:
            lines.append(f"  [{ev.status:20s}] {ev.stage:18s} {ev.duration:.1f}s  {ev.detail}")
        if self.failure_type:
            lines.append(f"  failure: {self.failure_type.value.code}")
            lines.append(f"  fatal: {self.failure_type.is_fatal}")
        if self.recovery_actions:
            lines.append(f"  recovery: {', '.join(self.recovery_actions)}")
        return "\n".join(lines)
