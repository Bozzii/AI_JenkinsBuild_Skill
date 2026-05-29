"""DownloadStage —— 下载 Jenkins 产物到本地。包装 common.download_file()。"""
import os
from core.pipeline.stages.base import Stage


class DownloadStage(Stage):
    name = "download"
    preconditions = ["artifact.url"]
    writes = ["artifact"]

    def __init__(self, save_dir: str = ""):
        self.save_dir = save_dir

    def run(self, ctx):
        from common import download_file, DOWNLOAD_BASE

        save_dir = self.save_dir or os.path.join(DOWNLOAD_BASE, ctx.request.project)
        local_path = download_file(ctx.artifact.url, save_dir)

        if local_path is None:
            raise RuntimeError(f"download_failed: {ctx.artifact.url}")

        ctx.artifact.local_path = local_path
        if not ctx.artifact.filename:
            ctx.artifact.filename = os.path.basename(local_path)
        return ctx
