"""WriteGuardProxy —— 强制 Stage 只能写 writes 声明的属性。"""


class WriteGuardProxy:
    """包装 BuildContext，拦截越界 setattr。

    Pipeline 在调用 stage.run() 前包装 ctx：
        proxy = WriteGuardProxy(ctx, stage.writes)
        stage.run(proxy)

    如果 Stage 写入不在 writes 中的属性，立即抛出 RuntimeError。
    """

    def __init__(self, ctx, allowed: list[str]):
        object.__setattr__(self, '_ctx', ctx)
        object.__setattr__(self, '_allowed', set(allowed))

    def __getattr__(self, name):
        if name.startswith('_'):
            return object.__getattribute__(self, name)
        return getattr(self._ctx, name)

    def __setattr__(self, name, value):
        if name.startswith('_'):
            object.__setattr__(self, name, value)
            return
        if name not in self._allowed:
            raise RuntimeError(
                f"Stage 不允许写入 ctx.{name}，允许: {sorted(self._allowed)}"
            )
        setattr(self._ctx, name, value)
