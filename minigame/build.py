#!/usr/bin/env python3
"""
小游戏（CocosCreator）构建脚本
流程: 参数确认 → 触发构建 → 轮询等待 → 钉钉通知 → 邮件草稿
"""
import os, sys, subprocess, urllib.parse, time
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'))
from common import (
    TICK, CROSS, ROCKET, CLIP, WARN, HOURGLASS,
    SCRIPT_DIR, JENKINS_URL, DINGTALK_AT_MOBILES, DINGTALK_AT_USERIDS,
    trigger_build,
    dingtalk_send_markdown, get_changelog, parse_failure_reason,
    prompt_branch, format_duration, format_seconds,
    resolve_job_info, build_jenkins_url, build_dingtalk_footer,
    poll_build, get_console_tail, extract_download_url,
    get_project_config
)

# =========================================
# 小游戏项目映射
# =========================================
GAME_PROJECTS = {
    "双扣-cocos": "双扣（CocosCreator3.x移动端）",
    "癞子双扣-cocos": "癞子双扣（CocosCreator3.x移动端）",
    "掼蛋小游戏": "guandan-mini",
    "升级小游戏": "shengji-mini",
    "双升小游戏": "shuangsheng-mini",
    "双扣小游戏": "shuangkou-mini",
    "四人斗地主小游戏": "qddz-mini",
    "干瞪眼小游戏": "gdy-mini",
    "扣点麻将小游戏": "kdmj-mini",
    "掼蛋小游戏-蚂蚁庄园": "guandan-mini-my",
    "癞子双扣小游戏": "shuangkoulaizi-mini",
    "黑七小游戏": "black7-mini",
}

GAME_DISPLAY = {
    "双扣-cocos": "双扣 CocosCreator",
    "癞子双扣-cocos": "癞子双扣 CocosCreator",
}

GAME_PARAMS = {
    "掼蛋小游戏": ["platform", "stage", "tree", "noCheckTag", "OpenSourceMaps", "config", "webDebug"],
    "四人斗地主小游戏": ["platform", "stage", "tree", "noCheckTag", "OpenSourceMaps", "config", "webDebug"],
    "升级小游戏": ["platform", "stage", "tree", "noCheckTag", "OpenSourceMaps", "config", "webDebug", "gameServer", "mailreceive"],
    "双升小游戏": ["platform", "stage", "tree", "noCheckTag", "OpenSourceMaps", "config", "webDebug"],
    "双扣小游戏": ["platform", "stage", "tree", "noCheckTag", "OpenSourceMaps", "config", "webDebug", "configUrl"],
    "干瞪眼小游戏": ["platform", "stage", "tree", "noCheckTag", "OpenSourceMaps", "config", "webDebug"],
    "扣点麻将小游戏": ["platform", "stage", "tree", "noCheckTag", "OpenSourceMaps", "config", "webDebug"],
    "掼蛋小游戏-蚂蚁庄园": ["platform", "stage", "tree", "noCheckTag", "OpenSourceMaps", "config", "webDebug"],
    "癞子双扣小游戏": ["platform", "stage", "tree", "noCheckTag", "OpenSourceMaps", "config", "webDebug"],
    "黑七小游戏": ["platform", "stage", "tree", "noCheckTag", "OpenSourceMaps", "config", "webDebug"],
}

# 参数可选值（交互选择用）
PARAM_CHOICES = {
    "platform": ["web", "weixinmini", "qqmini", "alipaymini", "xiaomimini", "oppomini", "chinagamesh5", "qqgame", "diantao", "360h5", "jdh5", "iqiyih5", "huaweimini", "clickjoysh5", "ai7gameh5", "jhyh5", "dxmh5", "iqiyiweb", "jdmini", "honormini"],
    "stage": ["prod", "test"],
    "tree": ["guandanH5.v2", "guandan.h5", "guandanh5.v5"],
}
PARAM_DEFAULTS = {
    "platform": "web",
    "stage": "prod",
    "tree": "guandanH5.v2",
}


def prompt_choice(label, options, default=None):
    """交互式选择参数"""
    print(f"\n  请选择 {label}:")
    for i, opt in enumerate(options):
        mark = " (默认)" if opt == default else ""
        print(f"    {i + 1}) {opt}{mark}")
    try:
        raw = input(f"  请输入 (1-{len(options)}, 默认 {'1' if default else '跳过'}): ").strip()
    except (EOFError, OSError):
        return default or ""
    if not raw:
        return default or ""
    try:
        idx = int(raw) - 1
        if 0 <= idx < len(options):
            return options[idx]
    except ValueError:
        pass
    return default or ""


def prompt_yes_no(label, default=False):
    """交互式选择布尔参数"""
    hint = "y/N" if not default else "Y/n"
    try:
        raw = input(f"  {label}? ({hint}): ").strip().lower()
    except (EOFError, OSError):
        return default
    if not raw:
        return default
    return raw in ('y', 'yes', 'true')


def main():
    args = sys.argv[1:]
    auto_yes = False
    pos_args = []
    extra_params = {}
    i = 0
    while i < len(args):
        arg = args[i]
        if arg in ('--yes', '-y'):
            auto_yes = True
        elif arg.startswith('--'):
            key = arg[2:]
            i += 1
            if i < len(args):
                extra_params[key] = args[i]
        else:
            pos_args.append(arg)
        i += 1
    args = pos_args

    if len(args) < 1:
        print("用法: python minigame/build.py <项目名> [分支] [--参数名 值 ...] [--yes]")
        print("项目: 双扣-cocos, 癞子双扣-cocos, 掼蛋小游戏, 升级小游戏, ...")
        sys.exit(1)

    project_name = args[0]
    branch = args[1] if len(args) > 1 else None

    job = None
    display = project_name

    # YAML 优先：从 ConfigLoader 加载项目配置
    try:
        from core.config.loader import ConfigLoader
        loader = ConfigLoader()
        yaml_project = loader.load(project_name)
        job = yaml_project.jenkins.job
        display = yaml_project.display_name
    except Exception:
        pass  # YAML 未找到，回退

    # 回退到旧 YAML 配置
    if not job:
        pinfo = get_project_config('minigame', project_name)
        if pinfo:
            job = pinfo.get('job')
            display = pinfo.get('display', project_name)

    # 回退到硬编码映射
    if not job:
        job = GAME_PROJECTS.get(project_name)
        display = GAME_DISPLAY.get(project_name, project_name)

    if not job:
        print(f"{CROSS} 未知小游戏项目: {project_name}")
        print("支持的项目:")
        for key in GAME_PROJECTS:
            print(f"  - {key}")
        sys.exit(1)

    # 交互式选择分支
    if not branch:
        branch = prompt_branch(job, display)

    supported_params = GAME_PARAMS.get(project_name, [])
    build_params = {k: v for k, v in extra_params.items() if k in supported_params}

    # 交互式选择缺失的参数
    if not auto_yes:
        for pname in supported_params:
            if pname in build_params:
                continue  # 已在命令行指定
            if pname in PARAM_CHOICES:
                choices = PARAM_CHOICES.get(pname, [])
                default = PARAM_DEFAULTS.get(pname, choices[0] if choices else "")
                val = prompt_choice(pname, choices, default=default)
                if val:
                    build_params[pname] = val
            elif pname in ("noCheckTag", "OpenSourceMaps", "config", "webDebug"):
                if prompt_yes_no(pname, default=False):
                    build_params[pname] = "true"

    extra_display = "  ".join(f"{k}={v}" for k, v in build_params.items())

    # 确认
    print(f"\n{ROCKET} 确认参数: {display} | {branch} {extra_display}")
    print("  流程: 构建 -> 通知 + 下载")
    if not auto_yes:
        try:
            confirm = input("确认? (Y/n): ").strip()
        except (EOFError, OSError):
            print("非交互模式，请使用 --yes 参数")
            sys.exit(42)
        if confirm and confirm.lower() not in ('y', 'yes', ''):
            print("已取消")
            sys.exit(0)

    # 获取 Job 信息
    print(f"\n  {ROCKET} 获取构建信息...")
    is_multibranch, next_build_num = resolve_job_info(job, branch)
    if next_build_num is None:
        print(f"  {WARN}  无法获取 Job 信息")

    if next_build_num:
        print(f"  下次构建号: {next_build_num}")

    # 触发构建
    extra_display = "  ".join(f"{k}={v}" for k, v in build_params.items())
    print(f"\n{ROCKET} 触发构建: {display}")
    print(f"    项目: {display}")
    print(f"    分支: {branch}")
    if extra_display:
        print(f"    参数: {extra_display}")
    print(f"    构建号: # {next_build_num or '未知'}")
    trigger_start = time.time()
    success = trigger_build(job, branch, params=build_params if build_params else None)
    if not success:
        print(f"{CROSS} 构建触发失败")
        sys.exit(1)

    if next_build_num is None:
        print(f"  {WARN}  无法确定构建号，跳过轮询")
        print(f"\n{TICK} 构建已触发！请在 Jenkins 查看进度")
        sys.exit(0)

    # 轮询等待
    print(f"\n{HOURGLASS} 构建中...#{next_build_num}")
    build_result, info = poll_build(job, branch, next_build_num, is_multibranch=is_multibranch)

    # 构建耗时
    build_duration = format_duration(info)

    # 更新内容
    update_lines = []
    if build_result == 'SUCCESS':
        changelog = get_changelog(job, branch, next_build_num) if is_multibranch else None
        if changelog:
            update_lines = changelog[:10]

    # 提取下载链接
    download_url = None
    if build_result == 'SUCCESS':
        print(f"\n  {ROCKET} 获取下载链接...")
        console_text = get_console_tail(job, branch, next_build_num, is_multibranch=is_multibranch)
        if console_text:
            download_url, filename = extract_download_url(console_text, ('.apk', '.zip', '.rpk'))
            if download_url:
                print(f"  {TICK} 找到文件: {filename}")
                print(f"  {CLIP} {download_url}")
            else:
                print(f"  {WARN}  未找到下载链接")

    # 失败原因分析
    fail_reason = None
    fail_suggestion = None
    if build_result and build_result != 'SUCCESS':
        print(f"\n  {ROCKET} 分析失败原因...")
        body = get_console_tail(job, branch, next_build_num, tail_bytes=100*1024, is_multibranch=is_multibranch)
        if body:
            fail_reason, fail_suggestion = parse_failure_reason(body)
        if fail_reason:
            print(f"  {WARN}  原因: {fail_reason}")

    # 构建信息
    build_url = build_jenkins_url(job, branch if is_multibranch else None, next_build_num)

    # 版本号
    version = '-'
    if download_url:
        path_parts = urllib.parse.urlparse(download_url).path.rstrip('/').split('/')
        if len(path_parts) >= 2:
            version = path_parts[-2]

    # 输出摘要
    print(f"\n  {ROCKET} 摘要: {display} #{next_build_num} [{build_result}]")
    print(f"  {CLIP} {build_url}")
    if download_url:
        print(f"  {CLIP} {download_url}")

    # 发送钉钉通知
    print(f"\n  {ROCKET} 发送钉钉通知...")
    result_emoji = TICK if build_result == 'SUCCESS' else CROSS
    title = f"{result_emoji} {display} 构建{'成功' if build_result == 'SUCCESS' else '失败'}"

    total_str = format_seconds(time.time() - trigger_start)

    text = f"## {title}\n\n"
    text += f"| 参数 | 值 |\n|------|-----|\n"
    text += f"| 项目 | {display} |\n"
    text += f"| 分支 | {branch} |\n"
    if build_params:
        for k, v in build_params.items():
            text += f"| {k} | {v} |\n"
    text += f"| 版本 | {version} |\n"
    text += f"| 构建号 | #{next_build_num} |\n"
    text += f"| 构建耗时 | {build_duration} |\n"
    text += f"| 通知耗时 | {total_str} |\n"
    text += f"| 结果 | {build_result} |\n"
    text = build_dingtalk_footer(text, fail_reason, fail_suggestion, update_lines, download_url, build_url)

    at_mobs = DINGTALK_AT_MOBILES if fail_reason else None
    at_uids = DINGTALK_AT_USERIDS if fail_reason else None
    dingtalk_send_markdown(title, text, at_mobiles=at_mobs, at_userids=at_uids, at_all=bool(fail_reason))

    # 保存测试通过邮件草稿
    if build_result == 'SUCCESS' and download_url:
        if auto_yes:
            print(f"\n  {CLIP} 下载链接: {download_url}")
            print(f"  邮件草稿请手动执行: python tools/send_email.py --url \"{download_url}\" --draft --type minigame")
        else:
            try:
                reply = input("\n是否保存测试通过邮件到草稿箱? (Y/n): ").strip()
            except (EOFError, OSError):
                reply = ''
            if not reply or reply.lower() in ('y', 'yes', ''):
                send_script = os.path.join(SCRIPT_DIR, 'tools', 'send_email.py')
                ret = subprocess.call([sys.executable, send_script, '--url', download_url, '--draft', '--type', 'minigame'])
                if ret != 0:
                    print(f"  {WARN}  邮件草稿保存过程异常")
            else:
                print("  跳过邮件")

    print(f"\n{TICK} 完成!")


if __name__ == '__main__':
    main()
