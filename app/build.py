#!/usr/bin/env python3
"""
Jenkins Build + Notify + Download 自动化脚本（APP 构建）
流程: 参数选择 → 确认 → 触发构建 → 轮询等待 → 下载APK → 钉钉通知 → 安装 → 邮件草稿
"""
import os, sys, time, re, subprocess, urllib.parse
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'))
from common import (
    TICK, CROSS, ROCKET, CLIP, WARN, HOURGLASS,
    SCRIPT_DIR, JENKINS_URL, DOWNLOAD_BASE,
    DINGTALK_AT_MOBILES, DINGTALK_AT_USERIDS, DINGTALK_RC_NOTIFY_MOBILE,
    trigger_build,
    dingtalk_send_markdown, download_file, get_changelog,
    prompt_branch, parse_failure_reason, format_duration, format_seconds,
    resolve_job_info, build_jenkins_url, build_dingtalk_footer,
    poll_build, get_console_tail, extract_download_url,
    get_project_config
)

INSTALL_EXE = os.path.join(SCRIPT_DIR, 'tools', 'APK安装_卸载旧版本.exe')

# =========================================
# Jenkins 项目映射（来自 build.sh）
# =========================================
PROJECT_MAP = {
    "双扣": "app_shuangkou_android", "双扣-android": "app_shuangkou_android", "双扣-ios": "app_shuangkou_ios", "双扣-win": "app_shuangkou_win",
    "升级": "app_shengji_android", "升级-android": "app_shengji_android", "升级-ios": "app_shengji_ios", "升级-win": "app_shengji_win",
    "双升": "app_shuangsheng_android", "双升-android": "app_shuangsheng_android", "双升-ios": "app_shuangsheng_ios",
    "掼蛋": "app_guandan_android", "掼蛋-android": "app_guandan_android", "掼蛋-ios": "app_guandan_ios", "掼蛋-harmony": "app_guandan_harmony", "掼蛋-win": "app_guandan_win", "掼蛋海外-android": "app_guandan_overseas_android",
    "black7": "app_black7_android", "black7-android": "app_black7_android", "black7-ios": "app_black7_ios",
    "斗地主": "app_ddz_android", "斗地主-android": "app_ddz_android",
    "干瞪眼": "app_gdy_android", "干瞪眼-android": "app_gdy_android",
    "扣点麻将": "app_kdmj_android", "扣点麻将-android": "app_kdmj_android",
    "立四麻将": "app_lsmj_android", "立四麻将-android": "app_lsmj_android",
    "四人斗地主": "app_qddz_android", "四人斗地主-android": "app_qddz_android", "四人斗地主-ios": "app_qddz_ios",
    "清墩": "app_qingdun_android", "清墩-android": "app_qingdun_android",
    "驻马店3v1": "app_zhumadian3v1_android", "驻马店3v1-android": "app_zhumadian3v1_android",
    "癞子双扣": "app_shuangkoulaizi_android", "癞子双扣-android": "app_shuangkoulaizi_android",
    "dev-builder": "dev-builder", "devbuilder": "dev-builder",
    "双扣-cocos": "双扣（CocosCreator3.x移动端）",
    "癞子双扣-cocos": "癞子双扣（CocosCreator3.x移动端）",
}

PROJECT_DISPLAY = {
    "双扣": "双扣 Android", "双扣-android": "双扣 Android", "双扣-ios": "双扣 iOS", "双扣-win": "双扣 Windows",
    "升级": "升级 Android", "升级-android": "升级 Android", "升级-ios": "升级 iOS", "升级-win": "升级 Windows",
    "双升": "双升 Android", "双升-android": "双升 Android", "双升-ios": "双升 iOS",
    "掼蛋": "掼蛋 Android", "掼蛋-android": "掼蛋 Android", "掼蛋-ios": "掼蛋 iOS", "掼蛋-harmony": "掼蛋 Harmony", "掼蛋-win": "掼蛋 Windows", "掼蛋海外-android": "掼蛋海外 Android",
    "black7": "Black7 Android", "black7-android": "Black7 Android", "black7-ios": "Black7 iOS",
    "斗地主": "斗地主 Android", "斗地主-android": "斗地主 Android",
    "干瞪眼": "干瞪眼 Android", "干瞪眼-android": "干瞪眼 Android",
    "扣点麻将": "扣点麻将 Android", "扣点麻将-android": "扣点麻将 Android",
    "立四麻将": "立四麻将 Android", "立四麻将-android": "立四麻将 Android",
    "四人斗地主": "四人斗地主 Android", "四人斗地主-android": "四人斗地主 Android", "四人斗地主-ios": "四人斗地主 iOS",
    "清墩": "清墩 Android", "清墩-android": "清墩 Android",
    "驻马店3v1": "驻马店3v1 Android", "驻马店3v1-android": "驻马店3v1 Android",
    "癞子双扣": "癞子双扣 Android", "癞子双扣-android": "癞子双扣 Android",
    "dev-builder": "dev-builder", "devbuilder": "dev-builder",
    "双扣-cocos": "双扣 CocosCreator3.x", "癞子双扣-cocos": "癞子双扣 CocosCreator3.x",
}

AVAILABLE_CHANNELS = ["Official", "Oppo", "Huawei", "Honor", "Vivo", "Xiaomi", "Meizu", "Txysdk", "Qh360", "Nubia", "Aligame", "Bdgamesinglebddk", "Bdgamesinglebdzs"]
AVAILABLE_TAGS = ["Beta", "RC"]
AVAILABLE_SPMS = ["9.106520", "9.14472"]

# 渠道中文名 → 英文名映射
CHANNEL_ALIAS = {
    "官方": "Official", "官网": "Official",
    "华为": "Huawei",
    "荣耀": "Honor",
    "小米": "Xiaomi",
    "oppo": "Oppo",
    "vivo": "Vivo",
    "魅族": "Meizu",
    "360": "Qh360",
    "努比亚": "Nubia",
    "阿里游戏": "Aligame","阿里": "Aligame",
    "应用宝": "Txysdk", "腾讯": "Txysdk",
    "百度多酷": "Bdgamesinglebddk","bddk": "Bdgamesinglebddk",
    "百度助手": "Bdgamesinglebdzs", "bdzs": "Bdgamesinglebdzs",
}
# 标签中文名 → 英文名映射
TAG_ALIAS = {
    "内测": "Beta", "测试": "Beta", "beta": "Beta",
    "正式": "RC", "发布": "RC", "rc": "RC",
}


def get_platform(project_key):
    job = PROJECT_MAP.get(project_key, '')
    if 'android' in job or job == 'dev-builder':
        return 'android'
    if 'ios' in job:
        return 'ios'
    if 'win' in job:
        return 'win'
    if 'harmony' in job:
        return 'harmony'
    if 'CocosCreator' in job:
        return 'cocos'
    return 'other'


def prompt_choice(label, options, allow_none=False):
    print(f"\n请选择 {label}:")
    opts = list(options)
    if allow_none:
        opts = ["不选择"] + opts
    for i, opt in enumerate(opts):
        print(f"  {i + 1}) {opt}")
    try:
        raw = input(f"请输入 (1-{len(opts)}, 默认 1): ").strip()
    except (EOFError, OSError):
        print(f"提示: 请指定 {label} 参数")
        sys.exit(42)
    if not raw:
        idx = 0
    else:
        try:
            idx = int(raw) - 1
        except ValueError:
            idx = -1
    if 0 <= idx < len(opts):
        sel = opts[idx]
        if allow_none and sel == "不选择":
            return ""
        return sel
    print(f"提示: 请指定 {label} 参数")
    sys.exit(42)


# 项目中文别名（不额外加PROJECT_MAP条目，通过resolve_project统一处理）
PROJECT_ALIAS = {"黑七": "black7"}

# 分支中文别名
BRANCH_ALIAS = {"百度分支": "baidu", "百度": "baidu", "主分支": "master", "主线": "master"}

# 平台关键词（写在分支位置时自动合并到项目名）
PLATFORM_KEYWORDS = {
    "安卓": "-android", "android": "-android",
    "ios": "-ios",
    "win": "-win", "windows": "-win",
    "harmony": "-harmony", "鸿蒙": "-harmony",
}


def resolve_project(name):
    """智能匹配项目名，支持空格/连字符/大小写混合/中文别名"""
    # 0) 优先从 YAML 配置加载
    pinfo = get_project_config('app', name)
    if pinfo:
        return pinfo.get('job', name)

    # 1) 先查中文别名（向后兼容）
    if name in PROJECT_ALIAS:
        return PROJECT_ALIAS[name]
    # 2) 精确匹配
    if name in PROJECT_MAP:
        return name
    # 3) 空格转连字符再匹配：'双升 ios' → '双升-ios'
    normalized = name.replace(' ', '-')
    if normalized in PROJECT_MAP:
        return normalized
    if normalized in PROJECT_ALIAS:
        return PROJECT_ALIAS[normalized]
    # 3) 取前半部分（项目名去掉平台后缀），匹配 Android 默认
    base = normalized.rsplit('-', 1)[0]
    if base in PROJECT_MAP:
        return base
    if base in PROJECT_ALIAS:
        mapped = PROJECT_ALIAS[base]
        # 如果有平台后缀，尝试拼接：'黑七-ios' → alias 'black7' + 'ios' = 'black7-ios'
        if '-' in normalized:
            suffix = normalized.rsplit('-', 1)[1]
            candidate = f"{mapped}-{suffix}"
            if candidate in PROJECT_MAP:
                return candidate
        return mapped
    # 4) 平台后缀大小写不敏感：'双升-IOS' → 找到 '双升-ios'
    if '-' in normalized:
        parts = normalized.rsplit('-', 1)
        for key in list(PROJECT_MAP.keys()) + list(PROJECT_ALIAS.keys()):
            if key.lower() == normalized.lower():
                return PROJECT_ALIAS.get(key, key)
            # 模糊匹配：项目名+平台都大小写不敏感
            if '-' in key:
                kp = key.rsplit('-', 1)
                if len(kp) == 2 and len(parts) == 2:
                    if kp[0] == parts[0] and kp[1].lower() == parts[1].lower():
                        return PROJECT_ALIAS.get(key, key)
    return name  # 没匹配到，让调用方报错


def normalize_choice(value, options, aliases=None):
    """大小写不敏感匹配，支持中文别名映射"""
    if not value:
        return value
    # 先查别名映射
    if aliases:
        mapped = aliases.get(value)
        if mapped:
            return mapped
    # 再大小写不敏感匹配
    for opt in options:
        if value.lower() == opt.lower():
            return opt
    return value


def main():
    args = sys.argv[1:]

    auto_yes = False
    pos_args = []
    for arg in args:
        if arg in ('--yes', '-y'):
            auto_yes = True
        else:
            pos_args.append(arg)
    args = pos_args

    if len(args) < 1:
        print("用法: python app/build.py <项目名> [分支] [channel] [tag] [spm]")
        print("示例: python app/build.py 升级 baidu Official RC 9.106520")
        print("      python app/build.py 升级  (不指定分支，交互式选择)")
        sys.exit(1)

    project_name = args[0]
    branch = channel = tag = spm = None

    # 智能分类：遍历剩余参数，根据值本身识别类型，不分顺序
    for arg in args[1:]:
        # 1) 平台关键词 → 合并到项目名（安卓/ios/win/harmony/鸿蒙）
        if arg.lower() in PLATFORM_KEYWORDS:
            project_name += PLATFORM_KEYWORDS[arg.lower()]
            continue
        # 2) 渠道别名检测
        mapped = normalize_choice(arg, AVAILABLE_CHANNELS, CHANNEL_ALIAS)
        if mapped in AVAILABLE_CHANNELS:
            channel = mapped
            continue
        # 3) 标签别名检测
        mapped = normalize_choice(arg, AVAILABLE_TAGS, TAG_ALIAS)
        if mapped in AVAILABLE_TAGS:
            tag = mapped
            continue
        # 4) 分支别名映射（百度分支 → baidu）
        if arg in BRANCH_ALIAS:
            arg = BRANCH_ALIAS[arg]
        # 5) 其余：第一个当分支，第二个当 spm
        if branch is None:
            branch = arg
        elif spm is None:
            spm = arg

    # 智能匹配项目名
    resolved = resolve_project(project_name)

    # YAML 优先：从 ConfigLoader 加载项目配置
    job = None
    display = None
    platform = None
    try:
        from core.config.loader import ConfigLoader
        loader = ConfigLoader()
        yaml_project = loader.load(project_name)
        job = yaml_project.jenkins.job
        display = yaml_project.display_name
        platform = yaml_project.platform.value
    except Exception:
        pass  # YAML 未找到，回退到硬编码

    if not job:
        job = PROJECT_MAP.get(resolved)
        display = PROJECT_DISPLAY.get(resolved, project_name)
    if not job:
        print(f"{CROSS} 未知项目: {project_name}")
        print("支持的项目:")
        shown = set()
        for key, j in sorted(PROJECT_MAP.items()):
            if j not in shown:
                shown.add(j)
                print(f"  - {key} -> {j}")
        sys.exit(1)

    if platform is None:
        platform = get_platform(resolved)
    is_android = platform == 'android'

    # 交互式选择缺失参数
    if not branch:
        branch = prompt_branch(job, display)
    if is_android:
        if not channel:
            channel = prompt_choice("渠道", AVAILABLE_CHANNELS)
        if not tag:
            tag = prompt_choice("标签", AVAILABLE_TAGS)
        if spm is None and branch == 'baidu':
            spm = prompt_choice("SPM", AVAILABLE_SPMS, allow_none=True)
        if not channel:
            channel = "Official"
        if not tag:
            tag = "Beta"

    # 确认
    print(f"\n{ROCKET} 确认参数: {display} | {branch} | ", end='')
    if is_android:
        print(f"{channel} | {tag} | SPM:{spm or '-'}")
    else:
        print(f"{platform}")
    if is_android:
        print("  流程: 构建 -> 通知 + 下载APK -> 安装 -> 邮件草稿")
    else:
        print("  流程: 构建 -> 通知 + 下载")

    if not auto_yes:
        try:
            confirm = input("确认? (Y/n): ").strip()
        except (EOFError, OSError):
            print("非交互模式，请使用 --yes 参数跳过确认")
            sys.exit(42)
        if confirm and confirm.lower() not in ('y', 'yes', ''):
            print("已取消")
            sys.exit(0)

    # 获取构建信息
    print(f"\n  {ROCKET} 获取构建信息...")
    is_multibranch, next_build_num = resolve_job_info(job, branch)
    if next_build_num is None:
        print(f"  {WARN}  无法获取 Job 信息，将使用未知构建号")

    if next_build_num:
        print(f"  下次构建号: {next_build_num}")

    # 触发构建
    build_params = {}
    if is_android:
        if channel:
            build_params['channel'] = channel
        if tag:
            build_params['tag'] = tag
        if spm:
            build_params['spm'] = spm

    print(f"\n{ROCKET} 触发构建: {display}")
    print(f"    项目: {display}")
    print(f"    分支: {branch}")
    if is_android:
        print(f"    渠道: {channel} | 标签: {tag} | SPM: {spm or '-'}")
    print(f"    构建号: # {next_build_num or '未知'}")
    trigger_start = time.time()

    success = trigger_build(job, branch, params=build_params if build_params else None)
    if not success:
        print(f"{CROSS} 构建触发失败")
        sys.exit(1)

    if next_build_num is None:
        print(f"  {WARN}  无法确定构建号，跳过轮询")
        print(f"\n{TICK} 构建已触发！请在 Jenkins 查看进度")
        if is_android:
            print(f"  下载链接和通知需手动处理")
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
            download_url, _ = extract_download_url(console_text, ('.apk',))
            if download_url:
                filename = os.path.basename(urllib.parse.urlparse(download_url).path)
                print(f"  {TICK} 找到 APK: {filename}")
                print(f"  {CLIP} {download_url}")
            else:
                print(f"  {WARN}  未在控制台输出中找到下载链接")

    # 失败原因分析
    fail_reason = None
    fail_suggestion = None
    if build_result != 'SUCCESS':
        print(f"\n  {ROCKET} 分析失败原因...")
        body = get_console_tail(job, branch, next_build_num, tail_bytes=100*1024, is_multibranch=is_multibranch)
        if body:
            fail_reason, fail_suggestion = parse_failure_reason(body)
        if fail_reason:
            print(f"  {WARN}  原因: {fail_reason}")

    # 构建信息
    build_info = {
        'project': display,
        'job': job,
        'branch': branch,
        'channel': channel or '-',
        'tag': tag or '-',
        'spm': spm or '(未选择)',
        'build_num': next_build_num,
        'result': build_result,
        'download_url': download_url or '(无)',
        'local_path': '(下载中...)',
        'jenkins_url': JENKINS_URL,
    }
    if download_url:
        path_parts = urllib.parse.urlparse(download_url).path.rstrip('/').split('/')
        build_info['version'] = path_parts[-2] if len(path_parts) >= 2 else '-'
        filename = path_parts[-1]
        spm_match = re.search(r'-(\d+\.\d+)-Build', filename)
        if spm_match:
            build_info['spm'] = spm_match.group(1)
    else:
        build_info['version'] = '-'

    build_info['build_url'] = build_jenkins_url(job, branch if is_multibranch else None, next_build_num)

    print(f"\n  {ROCKET} 摘要: {display} #{next_build_num} [{build_result}]")
    print(f"  {CLIP} {build_info['build_url']}")
    if download_url:
        print(f"  {CLIP} {download_url}")

    # 钉钉通知
    print(f"\n  {ROCKET} 发送钉钉通知...")
    result_emoji = TICK if build_result == 'SUCCESS' else CROSS
    title = f"{result_emoji} {display} 构建{'成功' if build_result == 'SUCCESS' else '失败'}"

    total_str = format_seconds(time.time() - trigger_start)

    text = f"## {title}\n\n"
    text += f"| 参数 | 值 |\n|------|-----|\n"
    text += f"| 项目 | {display} |\n"
    text += f"| 分支 | {branch} |\n"
    if is_android:
        text += f"| 渠道 | {channel} |\n"
        text += f"| 标签 | {tag} |\n"
        text += f"| SPM | {build_info['spm']} |\n"
    text += f"| 版本 | {build_info['version']} |\n"
    text += f"| 构建号 | #{next_build_num} |\n"
    text += f"| 构建耗时 | {build_duration} |\n"
    text += f"| 通知耗时 | {total_str} |\n"
    text += f"| 结果 | {build_result} |\n"
    text = build_dingtalk_footer(text, fail_reason, fail_suggestion, update_lines, download_url, build_info['build_url'])

    # RC 成功时 @指定人 提示开启审核
    if build_result == 'SUCCESS' and tag == 'RC' and DINGTALK_RC_NOTIFY_MOBILE:
        text += f"| ⚠️ 操作提醒 | @{DINGTALK_RC_NOTIFY_MOBILE} 请开启审核 |\n"
        at_mobs = [DINGTALK_RC_NOTIFY_MOBILE]
    else:
        at_mobs = DINGTALK_AT_MOBILES if fail_reason else None
    at_uids = DINGTALK_AT_USERIDS if fail_reason else None
    dingtalk_send_markdown(title, text, at_mobiles=at_mobs, at_userids=at_uids, at_all=bool(fail_reason))

    # 下载 APK
    local_path = None
    if download_url:
        print(f"\n  {ROCKET} 下载 APK...")
        save_dir = os.path.join(DOWNLOAD_BASE, project_name)
        local_path = download_file(download_url, save_dir)
        if local_path:
            print(f"  {TICK} {local_path}")

    # 安装到手机
    if local_path and os.path.exists(INSTALL_EXE) and os.path.splitext(local_path)[1].lower() == '.apk':
        try:
            install_input = input(f"\n  是否安装到手机? (Y/n): ").strip()
        except (EOFError, OSError):
            install_input = 'y' if auto_yes else ''
        if install_input.lower() in ('y', 'yes', ''):
            print(f"\n  {ROCKET} 安装 APK 到手机...")
            ret = subprocess.run([INSTALL_EXE, '--apk', local_path], input='\n', text=True)
            if ret.returncode == 0:
                print(f"  {TICK} 安装完成")
            else:
                print(f"  {WARN}  安装失败 (exit {ret.returncode})")
        else:
            print("  跳过安装")

    # RC 包保存测试通过邮件
    if download_url and is_android and tag == 'RC':
        send_script = os.path.join(SCRIPT_DIR, 'tools', 'send_email.py')
        if not os.path.exists(send_script):
            print(f"  {WARN}  找不到 send_email.py")
        else:
            # 如果有构建变更内容，取前 10 条；否则非自动模式下让用户填写
            changes_str = "|".join(update_lines[:10]) if update_lines else ""
            if not changes_str and not auto_yes:
                print(f"\n  {CLIP} RC 包已生成: {download_url}")
                print("  请输入更新内容（输入空行结束）:")
                manual_lines = []
                try:
                    while True:
                        line = input()
                        if not line:
                            break
                        manual_lines.append(line)
                except (EOFError, OSError):
                    pass
                if manual_lines:
                    changes_str = "|".join(manual_lines)
            if auto_yes:
                print(f"\n  {CLIP} RC 包已生成: {download_url}")
                if changes_str:
                    subprocess.run([sys.executable, send_script, '--url', download_url, '--draft', '--changes', changes_str, '--yes'])
                else:
                    subprocess.run([sys.executable, send_script, '--url', download_url, '--draft', '--yes'])
            else:
                try:
                    email_input = input(f"\n  是否保存测试通过邮件到草稿箱? (Y/n): ").strip()
                except (EOFError, OSError):
                    email_input = ''
                if email_input.lower() in ('y', 'yes', ''):
                    if changes_str:
                        print(f"\n  {ROCKET} 启动邮件草稿（{'(手动)' if not update_lines else '自动填充'}变更内容）...")
                        subprocess.run([sys.executable, send_script, '--url', download_url, '--draft', '--changes', changes_str, '--yes'])
                    else:
                        print(f"\n  {ROCKET} 启动邮件草稿...")
                        subprocess.run([sys.executable, send_script, '--url', download_url, '--draft'])

    print(f"\n{TICK} 完成!")


if __name__ == '__main__':
    main()
