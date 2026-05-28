"""YAML → ProjectConfig 加载器，支持模糊匹配项目名"""
import os
import yaml
from core.config.models import (
    ProjectConfig, JenkinsConfig, BuildOptions, ParameterDef,
    ArtifactConfig, InstallConfig, PresetConfig,
)
from core.config.validator import ConfigValidator, ConfigValidationError
from core.types.enums import Platform


class ProjectNotFoundError(Exception):
    def __init__(self, name: str, searched_paths: list[str]):
        self.name = name
        self.searched_paths = searched_paths
        super().__init__(f"未找到项目 '{name}'。已搜索: {', '.join(searched_paths)}")


class ConfigLoader:
    def __init__(self, config_dir: str | None = None):
        if config_dir is None:
            from core.runtime.paths import Paths
            config_dir = Paths.get_config_dir()
        self.config_dir = config_dir

    def load(self, name: str) -> ProjectConfig:
        """加载单个项目配置。name 支持英文文件名和中文 display_name 模糊匹配。"""
        if not os.path.isdir(self.config_dir):
            raise ProjectNotFoundError(name, [self.config_dir])

        # 1) 精确匹配文件名（递归搜索子目录）
        yaml_path = self._find_exact(name)
        if yaml_path:
            return self._load_file(yaml_path)

        # 2) 遍历所有 YAML，匹配 display_name / name / aliases
        for fpath in self._iter_yaml_files():
            try:
                with open(fpath, 'r', encoding='utf-8') as f:
                    raw = yaml.safe_load(f) or {}
                if raw.get('display_name') == name or raw.get('name') == name:
                    return self._load_file(fpath)
                if name in (raw.get('aliases') or []):
                    return self._load_file(fpath)
            except Exception:
                continue

        searched = [self.config_dir]
        raise ProjectNotFoundError(name, searched)

    def load_all(self) -> list[ProjectConfig]:
        """加载全部项目配置"""
        if not os.path.isdir(self.config_dir):
            return []
        configs = []
        for fpath in self._iter_yaml_files():
            try:
                configs.append(self._load_file(fpath))
            except ConfigValidationError:
                pass
        return configs

    def list_projects(self) -> list[str]:
        """列出所有可用项目名（display_name）"""
        configs = self.load_all()
        return [c.display_name for c in configs]

    def _find_exact(self, name: str) -> str | None:
        for fpath in self._iter_yaml_files():
            base = os.path.splitext(os.path.basename(fpath))[0]
            if base == name:
                return fpath
        return None

    def _iter_yaml_files(self):
        """递归遍历 config_dir 下所有 .yaml/.yml 文件"""
        for root, _dirs, files in os.walk(self.config_dir):
            for fname in sorted(files):
                if fname.endswith(('.yaml', '.yml')):
                    yield os.path.join(root, fname)

    def _load_file(self, filepath: str) -> ProjectConfig:
        with open(filepath, 'r', encoding='utf-8') as f:
            raw = yaml.safe_load(f) or {}
        raw = ConfigValidator.validate(raw, filepath)

        build_raw = raw.get('build', {})
        parameters = {}
        for pname, pdef in build_raw.get('parameters', {}).items():
            parameters[pname] = ParameterDef(
                type=pdef.get('type', 'string'),
                values=pdef.get('values', []),
                default=pdef.get('default', ''),
            )

        presets = {}
        for pname, pdata in raw.get('presets', {}).items():
            presets[pname] = PresetConfig(
                branch=pdata.get('branch'),
                channel=pdata.get('channel'),
                tag=pdata.get('tag'),
                spm=pdata.get('spm'),
            )

        return ProjectConfig(
            name=raw['name'],
            display_name=raw['display_name'],
            platform=Platform(raw['platform']),
            schema_version=raw.get('schema_version', 1),
            jenkins=JenkinsConfig(
                job=raw['jenkins']['job'],
                url=raw.get('jenkins', {}).get('url', ''),
            ),
            build=BuildOptions(
                default_branch=build_raw.get('default_branch', 'master'),
                channels=build_raw.get('channels', []),
                tags=build_raw.get('tags', []),
                spms=build_raw.get('spms', []),
                parameters=parameters,
            ),
            artifact=ArtifactConfig(
                extensions=raw['artifact'].get('extensions', []),
                resolver=raw['artifact'].get('resolver', 'nexus_console'),
            ),
            install=InstallConfig(
                driver=raw.get('install', {}).get('driver', 'none'),
                package_name=raw.get('install', {}).get('package_name', ''),
            ),
            presets=presets,
            depends_on=raw.get('depends_on', []),
            aliases=raw.get('aliases', []),
        )
