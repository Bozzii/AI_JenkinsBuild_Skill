"""平台无关的枚举类型"""
from dataclasses import dataclass
from enum import Enum


class Platform(Enum):
    ANDROID = "android"
    IOS = "ios"
    WINDOWS = "windows"
    HARMONY = "harmony"
    MINIGAME = "minigame"
    COCOS3XAPP = "cocos3xapp"


class BuildStatus(Enum):
    PENDING = "pending"
    BUILDING = "building"
    SUCCESS = "SUCCESS"
    FAILED = "FAILURE"
    ABORTED = "ABORTED"
    ERROR = "ERROR"


class InstallStatus(Enum):
    SKIPPED = "skipped"
    SUCCESS = "success"
    FAILED = "failed"


class NotificationEvent(Enum):
    BUILD_SUCCESS = "build_success"
    BUILD_FAILED = "build_failed"
    RC_RELEASE = "rc_release"


class StageFailurePolicy(Enum):
    """Stage 调度策略。已下沉到 FailureMeta，Stage 自身不再声明。"""
    STOP_PIPELINE = "stop"
    CONTINUE_PIPELINE = "continue"
    ALWAYS_RUN = "always_run"


class StageExecutionPolicy(Enum):
    """Stage 调度策略别名——语义与 StageFailurePolicy 相同，新代码使用此名。"""
    STOP_PIPELINE = "stop"
    CONTINUE_PIPELINE = "continue"
    ALWAYS_RUN = "always_run"


class FailureSeverity(Enum):
    INFO = "info"
    WARNING = "warning"
    ERROR = "error"
    CRITICAL = "critical"


class RuntimeState(Enum):
    HEALTHY = "healthy"
    DEGRADED = "degraded"
    FAILED = "failed"


class BuildResult(Enum):
    SUCCESS = "SUCCESS"
    FAILURE = "FAILURE"
    ABORTED = "ABORTED"
    UNSTABLE = "UNSTABLE"
    NOT_BUILT = "NOT_BUILT"
    UNKNOWN = "UNKNOWN"


class InstallResult(Enum):
    SUCCESS = "success"
    FAILED = "failed"
    SKIPPED = "skipped"
    DEVICE_OFFLINE = "device_offline"
    PACKAGE_CONFLICT = "package_conflict"


@dataclass(frozen=True)
class FailureMeta:
    """BuildFailureType 的 payload。包含该失败类型的完整 Runtime 语义。"""
    code: str
    severity: FailureSeverity
    execution_policy: StageExecutionPolicy
    retryable: bool


class BuildFailureType(Enum):
    """构建流程失败类型。每个成员携带 FailureMeta payload。
    execution_policy 已下沉至此——Pipeline 从 failure.value 获取调度策略。
    """
    NETWORK_TIMEOUT = FailureMeta(
        "network_timeout", FailureSeverity.ERROR,
        StageExecutionPolicy.CONTINUE_PIPELINE, True)
    CHANGELOG_EMPTY = FailureMeta(
        "changelog_empty", FailureSeverity.INFO,
        StageExecutionPolicy.CONTINUE_PIPELINE, True)
    ARTIFACT_NOT_FOUND = FailureMeta(
        "artifact_not_found", FailureSeverity.CRITICAL,
        StageExecutionPolicy.STOP_PIPELINE, False)
    BUILD_ABORTED = FailureMeta(
        "build_aborted", FailureSeverity.CRITICAL,
        StageExecutionPolicy.STOP_PIPELINE, False)
    TRIGGER_FAILED = FailureMeta(
        "trigger_failed", FailureSeverity.CRITICAL,
        StageExecutionPolicy.STOP_PIPELINE, False)
    INSTALL_FAILED = FailureMeta(
        "install_failed", FailureSeverity.WARNING,
        StageExecutionPolicy.CONTINUE_PIPELINE, False)
    NOTIFY_FAILED = FailureMeta(
        "notify_failed", FailureSeverity.WARNING,
        StageExecutionPolicy.CONTINUE_PIPELINE, False)
    DOWNLOAD_FAILED = FailureMeta(
        "download_failed", FailureSeverity.ERROR,
        StageExecutionPolicy.CONTINUE_PIPELINE, True)
    JOB_INFO_UNAVAILABLE = FailureMeta(
        "job_info_unavailable", FailureSeverity.WARNING,
        StageExecutionPolicy.CONTINUE_PIPELINE, False)
    UNKNOWN = FailureMeta(
        "unknown", FailureSeverity.ERROR,
        StageExecutionPolicy.CONTINUE_PIPELINE, False)

    # 向后兼容：保留 is_fatal 属性，通过 severity 推导
    @property
    def is_fatal(self):
        return self.value.severity == FailureSeverity.CRITICAL
