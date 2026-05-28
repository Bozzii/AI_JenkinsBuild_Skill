"""配置数据模型 —— YAML 的反序列化目标"""
from dataclasses import dataclass, field
from core.types.enums import Platform


@dataclass
class JenkinsConfig:
    job: str
    url: str = ""


@dataclass
class ParameterDef:
    type: str          # "choice" | "bool" | "string"
    values: list[str] = field(default_factory=list)
    default: str = ""


@dataclass
class BuildOptions:
    default_branch: str = "master"
    channels: list[str] = field(default_factory=list)
    tags: list[str] = field(default_factory=list)
    spms: list[str] = field(default_factory=list)
    parameters: dict[str, ParameterDef] = field(default_factory=dict)


@dataclass
class ArtifactConfig:
    extensions: list[str] = field(default_factory=list)
    resolver: str = "nexus_console"


@dataclass
class InstallConfig:
    driver: str = "none"       # "adb" | "hdc" | "none"
    package_name: str = ""


@dataclass
class PresetConfig:
    branch: str | None = None
    channel: str | None = None
    tag: str | None = None
    spm: str | None = None


@dataclass
class ProjectConfig:
    name: str
    display_name: str
    platform: Platform
    schema_version: int = 1

    jenkins: JenkinsConfig = field(default_factory=lambda: JenkinsConfig(job=""))
    build: BuildOptions = field(default_factory=BuildOptions)
    artifact: ArtifactConfig = field(default_factory=ArtifactConfig)
    install: InstallConfig = field(default_factory=InstallConfig)
    presets: dict[str, PresetConfig] = field(default_factory=dict)
    depends_on: list[dict] = field(default_factory=list)
    aliases: list[str] = field(default_factory=list)

    @property
    def job(self) -> str:
        """便捷属性：直接返回 Jenkins job 名"""
        return self.jenkins.job
