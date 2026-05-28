"""YAML 配置校验 —— 必填字段 + 类型检查"""
from core.types.enums import Platform


class ConfigValidationError(Exception):
    def __init__(self, project_name: str, errors: list[str]):
        self.project_name = project_name
        self.errors = errors
        super().__init__(f"配置校验失败 [{project_name}]: {'; '.join(errors)}")


class ConfigValidator:
    REQUIRED_TOP = ["name", "display_name", "platform"]
    REQUIRED_JENKINS = ["job"]
    REQUIRED_ARTIFACT = ["extensions"]

    @classmethod
    def validate(cls, raw: dict, filepath: str = "") -> dict:
        """校验并返回清理后的 dict。校验失败抛 ConfigValidationError。"""
        errors = []
        name = raw.get("name", filepath)

        for field in cls.REQUIRED_TOP:
            if field not in raw:
                errors.append(f"缺少必填字段: {field}")

        if "platform" in raw:
            try:
                Platform(raw["platform"])
            except ValueError:
                errors.append(f"无效的 platform: {raw['platform']}，有效值: {[p.value for p in Platform]}")

        jenkins = raw.get("jenkins", {})
        if not isinstance(jenkins, dict):
            errors.append("jenkins 必须是 dict")
        else:
            for field in cls.REQUIRED_JENKINS:
                if field not in jenkins:
                    errors.append(f"jenkins 缺少必填字段: {field}")

        artifact = raw.get("artifact", {})
        if not isinstance(artifact, dict):
            errors.append("artifact 必须是 dict")
        else:
            for field in cls.REQUIRED_ARTIFACT:
                if field not in artifact:
                    errors.append(f"artifact 缺少必填字段: {field}")

        install = raw.get("install", {})
        if not isinstance(install, dict):
            errors.append("install 必须是 dict")
        elif install.get("driver", "none") not in ("adb", "hdc", "none"):
            errors.append(f"install.driver 无效: {install.get('driver')}，有效值: adb, hdc, none")

        if "parameters" in raw.get("build", {}):
            for pname, pdef in raw["build"]["parameters"].items():
                if not isinstance(pdef, dict):
                    errors.append(f"build.parameters.{pname} 必须是 dict")
                    continue
                if pdef.get("type") not in ("choice", "bool", "string"):
                    errors.append(f"build.parameters.{pname}.type 无效: {pdef.get('type')}")

        if errors:
            raise ConfigValidationError(name, errors)

        return raw
