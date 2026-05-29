"""BuildContext — Pipeline 运行时数据容器。

一级 Runtime Domain 隔离：request / runtime / build / artifact / install / failure / notify。
Stage 只能写 writes 声明的属性。
"""
import time
from dataclasses import dataclass, field
from typing import Any, Optional

from core.types.enums import (
    RuntimeState, BuildResult, InstallResult, BuildFailureType,
)


@dataclass
class RequestData:
    project: str
    display: str
    branch: str
    job: str
    params: dict = field(default_factory=dict)
    auto_yes: bool = False


@dataclass
class RuntimeData:
    state: RuntimeState = RuntimeState.HEALTHY
    started_at: float = field(default_factory=time.time)
    timeline: list = field(default_factory=list)       # list[TimelineEvent]
    metadata: dict[str, Any] = field(default_factory=dict)


@dataclass
class BuildData:
    build_num: Optional[int] = None
    build_url: Optional[str] = None
    is_multibranch: bool = True
    result: Optional[BuildResult] = None
    duration: str = ""
    changelog: list[str] = field(default_factory=list)
    info: dict = field(default_factory=dict)


@dataclass
class ArtifactData:
    url: Optional[str] = None
    local_path: Optional[str] = None
    filename: Optional[str] = None


@dataclass
class InstallData:
    driver: str = "none"
    result: Optional[InstallResult] = None


@dataclass
class FailureData:
    type: Optional[BuildFailureType] = None
    reason: Optional[str] = None
    suggestion: Optional[str] = None


@dataclass
class NotifyData:
    title: str = ""
    text: str = ""
    sent: bool = False


@dataclass
class TimelineEvent:
    stage: str
    status: str
    timestamp: float = field(default_factory=time.time)
    detail: str = ""
    duration: float = 0.0


class BuildContext:
    """Pipeline 运行时上下文。

    7 个 Runtime Domain 子对象：
    - request:  用户输入（project, branch, params）
    - runtime:  系统状态（state, timeline, metadata）
    - build:    Jenkins 构建（build_num, result, changelog）
    - artifact: 产物（url, local_path）
    - install:  安装（driver, result）
    - failure:  错误（type, reason, suggestion）
    - notify:   通知（title, text, sent）
    """

    def __init__(self, request: RequestData):
        self.request = request
        self.runtime = RuntimeData()
        self.build = BuildData()
        self.artifact = ArtifactData()
        self.install = InstallData()
        self.failure = FailureData()
        self.notify = NotifyData()

    def add_timeline(self, stage: str, status: str, detail: str = "", duration: float = 0.0):
        self.runtime.timeline.append(TimelineEvent(
            stage=stage,
            status=status,
            detail=detail,
            duration=duration,
        ))
