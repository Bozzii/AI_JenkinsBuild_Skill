"""平台无关的枚举类型"""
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
    STOP_PIPELINE = "stop"
    CONTINUE_PIPELINE = "continue"
    ALWAYS_RUN = "always_run"
