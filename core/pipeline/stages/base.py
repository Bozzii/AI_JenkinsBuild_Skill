"""Stage 基类——所有 Pipeline Stage 的抽象接口。"""
from dataclasses import dataclass
from typing import Callable

from core.types.enums import RuntimeState, BuildFailureType, FailureSeverity


class Stage:
    """Pipeline 中的一个可执行步骤。

    子类必须覆盖：
    - name: str
    - writes: list[str]  (可写的 ctx 一级属性名)
    - run(ctx) -> BuildContext
    """
    name: str = ""
    preconditions: list = []   # list[str | Callable], 如 ["artifact.url", lambda ctx: ...]
    writes: list[str] = []

    def run(self, ctx):
        raise NotImplementedError(f"{self.name}.run() 未实现")

    def check_preconditions(self, ctx) -> bool:
        """检查 preconditions。支持 str（field existence）和 callable。"""
        for p in self.preconditions:
            if callable(p):
                if not p(ctx):
                    return False
            else:
                parts = p.split(".")
                obj = ctx
                for part in parts:
                    obj = getattr(obj, part, None)
                    if obj is None:
                        return False
        return True


@dataclass
class FailureDecision:
    """Pipeline 只消费此对象——不直接操作 RuntimeState。"""
    state: RuntimeState
    should_continue: bool
    should_retry: bool
    should_notify: bool
