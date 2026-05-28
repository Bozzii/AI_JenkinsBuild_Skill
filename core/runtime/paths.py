"""路径常量"""
import os


class Paths:
    SCRIPT_DIR = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

    @classmethod
    def get_download_dir(cls) -> str:
        home = os.path.expanduser('~/Desktop/APP-Download')
        if os.path.exists(home):
            return home
        return 'E:/桌面/APP-Download'

    @classmethod
    def get_config_dir(cls) -> str:
        return os.path.join(cls.SCRIPT_DIR, 'configs', 'projects')

    @classmethod
    def get_tools_dir(cls) -> str:
        return os.path.join(cls.SCRIPT_DIR, 'tools')

    @classmethod
    def get_install_exe(cls) -> str:
        return os.path.join(cls.SCRIPT_DIR, 'tools', 'APK安装_卸载旧版本.exe')

    @classmethod
    def get_hdc_install_script(cls) -> str:
        return os.path.join(cls.SCRIPT_DIR, 'tools', 'hdc_install.py')

    @classmethod
    def get_send_email_script(cls) -> str:
        return os.path.join(cls.SCRIPT_DIR, 'tools', 'send_email.py')
