"""集中管理所有环境变量和配置读取，不散落在各模块"""
import os
import re

SCRIPT_DIR = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))


def _read_config_sh():
    """读取 config.sh，返回 dict"""
    config = {}
    filepath = os.path.join(SCRIPT_DIR, 'config.sh')
    if not os.path.exists(filepath):
        return config
    with open(filepath, 'r', encoding='utf-8') as f:
        for line in f:
            line = line.strip()
            if '=' in line and not line.startswith('#'):
                k, v = line.split('=', 1)
                config[k.strip()] = v.strip('"').strip("'")
    return config


_cfg = _read_config_sh()


class Env:
    """所有环境配置的唯一入口"""

    # Jenkins
    JENKINS_URL = _cfg.get('JENKINS_URL', 'http://purple-jenkins.kaiqitech.com').rstrip('/')
    JENKINS_USER = _cfg.get('JENKINS_USER', '')
    JENKINS_TOKEN = _cfg.get('JENKINS_TOKEN', '')

    # Green Jenkins
    GREEN_JENKINS_URL = _cfg.get('GREEN_JENKINS_URL', '').rstrip('/')
    GREEN_JENKINS_USER = _cfg.get('GREEN_JENKINS_USER', '')
    GREEN_JENKINS_TOKEN = _cfg.get('GREEN_JENKINS_TOKEN', '')

    # DingTalk
    DINGTALK_WEBHOOK = _cfg.get('DINGTALK_WEBHOOK_URL', '')
    DINGTALK_SECRET = _cfg.get('DINGTALK_SECRET', '')
    DINGTALK_AT_MOBILES = [re.sub(r'^\+86-', '', m.strip()) for m in _cfg.get('DINGTALK_AT_MOBILES', '').split(',') if m.strip()]
    DINGTALK_AT_USERIDS = [u.strip() for u in _cfg.get('DINGTALK_AT_USERID', '').split(',') if u.strip()]
    DINGTALK_RC_NOTIFY_MOBILE = re.sub(r'^\+86-', '', _cfg.get('DINGTALK_RC_NOTIFY_MOBILE', '').strip()) if _cfg.get('DINGTALK_RC_NOTIFY_MOBILE', '') else ''

    # Nexus
    NEXUS_USER = _cfg.get('NEXUS_USER', '')
    NEXUS_PASS = _cfg.get('NEXUS_PASS', '')

    # Email
    EMAIL_SMTP_SERVER = _cfg.get('EMAIL_SMTP_SERVER', '')
    EMAIL_SMTP_PORT = int(_cfg.get('EMAIL_SMTP_PORT', 465))
    EMAIL_USE_SSL = _cfg.get('EMAIL_USE_SSL', 'true').lower() == 'true'
    EMAIL_ADDRESS = _cfg.get('EMAIL_ADDRESS', '')
    EMAIL_PASSWORD = _cfg.get('EMAIL_PASSWORD', '')
    EMAIL_TO = _cfg.get('EMAIL_TO', '')
    EMAIL_CC = _cfg.get('EMAIL_CC', '')

    @classmethod
    def is_jenkins_configured(cls) -> bool:
        return bool(cls.JENKINS_USER and cls.JENKINS_TOKEN)

    @classmethod
    def is_dingtalk_configured(cls) -> bool:
        return bool(cls.DINGTALK_WEBHOOK)

    @classmethod
    def get_jenkins_config(cls, name: str = "default") -> tuple[str, str, str]:
        if name == "green" and cls.GREEN_JENKINS_URL:
            return cls.GREEN_JENKINS_URL, cls.GREEN_JENKINS_USER, cls.GREEN_JENKINS_TOKEN
        return cls.JENKINS_URL, cls.JENKINS_USER, cls.JENKINS_TOKEN
