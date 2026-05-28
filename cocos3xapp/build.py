#!/usr/bin/env python3
"""
CocosCreator3.x 资源与脚本构建
流程: 参数选择 → 确认 → 触发构建 → 轮询等待 → 下载产物 → 钉钉通知
"""
import os, sys, time, re, urllib.parse, subprocess
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'))
from common import (
    TICK, CROSS, ROCKET, CLIP, WARN, HOURGLASS,
    SCRIPT_DIR, JENKINS_URL, DOWNLOAD_BASE,
    DINGTALK_AT_MOBILES, DINGTALK_AT_USERIDS,
    trigger_build, get_job_info, get_build_params,
    dingtalk_send_markdown, download_file, get_changelog,
    prompt_branch, parse_failure_reason, format_duration, format_seconds,
    resolve_job_info, build_jenkins_url, build_dingtalk_footer,
    poll_build, get_console_tail, extract_download_url,
    get_project_config
)

# =========================================
# CocosCreator3.x 项目映射
# =========================================
PROJECT_MAP = {
    "重构版双扣": "双扣(资源与脚本)",
    "重构双扣": "双扣(资源与脚本)",
    "双扣": "双扣(资源与脚本)",
    "重构版癞子双扣": "癞子双扣(资源与脚本)",
    "重构癞子双扣": "癞子双扣(资源与脚本)",
    "癞子双扣": "癞子双扣(资源与脚本)",
}

PROJECT_DISPLAY = {
    "重构版双扣": "双扣 Cocos3.x",
    "重构双扣": "双扣 Cocos3.x",
    "双扣": "双扣 Cocos3.x",
    "重构版癞子双扣": "癞子双扣 Cocos3.x",
    "重构癞子双扣": "癞子双扣 Cocos3.x",
    "癞子双扣": "癞子双扣 Cocos3.x",
}

AVAILABLE_PLATFORMS = ["android", "ios", "harmonyos-next"]
PLATFORM_ALIAS = {"鸿蒙": "harmonyos-next", "安卓": "android", "ios": "ios"}
CHANNEL_ALIAS = {
    "官方": "official", "官网": "official",
    "华为": "huawei",
    "荣耀": "honor",
    "小米": "xiaomi",
    "oppo": "oppo",
    "vivo": "vivo",
    "魅族": "meizu",
    "360": "qh360",
    "努比亚": "nubia",
    "阿里游戏": "aligame", "阿里": "aligame",
    "应用宝": "txysdk", "腾讯": "txysdk",
    "百度多酷": "bdgamesinglebddk", "bddk": "bdgamesinglebddk",
    "百度助手": "bdgamesinglebdzs", "bdzs": "bdgamesinglebdzs",
}
AVAILABLE_ENVS = ["外网", "内网"]
AVAILABLE_MODES = ["测试", "正式"]

# 资源构建成功后对应触发的 APP 构建任务
APP_JOB_MAP = {
    "双扣(资源与脚本)": ("双扣（CocosCreator3.x移动端）", "双扣 CocosCreator"),
    "癞子双扣(资源与脚本)": ("癞子双扣（CocosCreator3.x移动端）", "癞子双扣 CocosCreator"),
}
PLATFORM_TO_APP = {"harmonyos-next": "harmonyos-next", "android": "android", "ios": "ios"}


def prompt_choice(label, options, default=0, allow_none=False):
    print(f"\n请选择 {label}:")
    opts = list(options)
    if allow_none:
        opts = ["不选择"] + opts
    for i, opt in enumerate(opts):
        marker = " (默认)" if i == default else ""
        print(f"  {i + 1}) {opt}{marker}")
    try:
        raw = input(f"请输入 (1-{len(opts)}, 默认 {default + 1}): ").strip()
    except (EOFError, OSError):
        print(f"  {WARN} 非交互模式，使用默认值")
        sel = opts[default]
        if allow_none and sel == "不选择":
            return ""
        return sel
    if not raw:
        idx = default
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
    print(f"  {WARN} 输入无效，使用默认值")
    sel = opts[default]
    if allow_none and sel == "不选择":
        return ""
    return sel


def prompt_input(label, default=None):
    """友好的文本输入提示"""
    if default:
        prompt_str = f"\n{label} (默认 {default}): "
    else:
        prompt_str = f"\n{label}: "
    try:
        raw = input(prompt_str).strip()
        return raw or default
    except (EOFError, OSError):
        print(f"  {WARN} 非交互模式，使用默认值")
        return default


def get_latest_res_version(job, branch):
    """从 Jenkins 最后一次成功构建中获取 RES_VERSION 参数"""
    try:
        job_info = get_job_info(job, branch)
        if not job_info:
            return None
        last = job_info.get('lastSuccessfulBuild')
        if not last:
            return None
        params = get_build_params(job, branch, last['number'])
        if params and 'RES_VERSION' in params:
            ver = params['RES_VERSION']
            if ver:
                return str(ver).strip()
    except Exception:
        pass
    return None


def main():
    args = sys.argv[1:]

    auto_yes = False
    app_only = False
    app_version = None
    app_channel = None
    cocos_assets_version_input = None  # --cocos-assets-version= 手工指定的资源版本号
    pos_args = []
    for arg in args:
        if arg in ('--yes', '-y'):
            auto_yes = True
        elif arg == '--app-only':
            app_only = True
        elif arg.startswith('--app-version='):
            app_version = arg.split('=', 1)[1]
        elif arg.startswith('--channel='):
            app_channel = arg.split('=', 1)[1]
            app_channel = CHANNEL_ALIAS.get(app_channel.lower(), app_channel)
        elif arg.startswith('--cocos-assets-version='):
            cocos_assets_version_input = arg.split('=', 1)[1]
        else:
            pos_args.append(arg)
    args = pos_args

    if len(args) < 1:
        print("用法: python cocos3xapp/build.py <项目名> [分支/参数...]")
        print("       [--cocos-assets-version=版本号] [--channel=渠道] [--app-only] [--yes]")
        print("示例:")
        print("  python cocos3xapp/build.py 双扣 dev android 外网 测试 7.0.1")
        print("  python cocos3xapp/build.py 重构双扣 dev 鸿蒙 外网 测试 7.0.1")
        print("  python cocos3xapp/build.py 双扣 dev --yes")
        print("  python cocos3xapp/build.py 双扣 dev android --channel=huawei --yes")
        print("  python cocos3xapp/build.py 双扣 dev --cocos-assets-version=0.0.1.140 --yes")
        print("  # 支持中文标签:")
        print("  python cocos3xapp/build.py 双扣 dev 鸿蒙 外网 测试 应用版本号：7.0.1 资源版本号：0.0.1.140")
        sys.exit(1)

    project_name = args[0]
    branch = platform = env = mode = res_version = None
    hotupdate = ""
    use_poco = ""
    is_multibranch = False
    trigger_start = time.time()

    # 中文标签参数解析（先扫描带标签的参数）
    LABEL_MAP = {
        '应用版本号': 'res_version',
        '应用版本': 'res_version',
        '资源版本号': 'cocos_assets_version_input',
        '资源版本': 'cocos_assets_version_input',
        '分支': 'branch',
        '平台': 'platform',
        '环境': 'env',
        '模式': 'mode',
        '渠道': 'app_channel',
        '版本': 'res_version',
    }
    label_pattern = re.compile(r'^(应用版本号|应用版本|资源版本号|资源版本|分支|平台|环境|模式|渠道|版本)[：:]\s*(.+)$')
    labeled_args = []
    for arg in args[1:]:
        m = label_pattern.match(arg)
        if m:
            key, val = m.group(1), m.group(2).strip()
            target = LABEL_MAP.get(key)
            if target == 'res_version':
                res_version = val
            elif target == 'cocos_assets_version_input':
                cocos_assets_version_input = val
            elif target == 'branch':
                branch = val
            elif target == 'platform':
                platform = PLATFORM_ALIAS.get(val, val)
            elif target == 'env':
                env = val
            elif target == 'mode':
                mode = val
            elif target == 'app_channel':
                app_channel = CHANNEL_ALIAS.get(val.lower(), val)
        else:
            labeled_args.append(arg)

    # 智能分类剩余参数
    for arg in labeled_args:
        # 平台别名检测
        if arg in PLATFORM_ALIAS:
            platform = PLATFORM_ALIAS[arg]
            continue
        # 平台检测
        if arg in AVAILABLE_PLATFORMS:
            platform = arg
            continue
        # 环境检测
        if arg in AVAILABLE_ENVS:
            env = arg
            continue
        # 模式检测
        if arg in AVAILABLE_MODES:
            mode = arg
            continue
        # 第一个剩余的当分支
        if branch is None:
            branch = arg
        elif res_version is None:
            res_version = arg

    # 项目匹配
    job = None
    display = project_name
    app_job = None

    # YAML 优先：从 ConfigLoader 加载项目配置
    try:
        from core.config.loader import ConfigLoader
        loader = ConfigLoader()
        yaml_project = loader.load(project_name)
        job = yaml_project.jenkins.job
        display = yaml_project.display_name
        if yaml_project.depends_on:
            app_job = yaml_project.depends_on[0].get('job')
    except Exception:
        pass  # YAML 未找到，回退

    # 回退到旧 YAML 配置
    if not job:
        pinfo = get_project_config('cocos3xapp', project_name)
        if pinfo:
            job = pinfo.get('job')
            display = pinfo.get('display', project_name)
            app_job = pinfo.get('app_job')

    # 回退到硬编码映射
    if not job:
        job = PROJECT_MAP.get(project_name)
        display = PROJECT_DISPLAY.get(project_name, project_name)
    if not job:
        print(f"{CROSS} 未知项目: {project_name}")
        print("支持的项目:")
        for key, j in PROJECT_MAP.items():
            print(f"  - {key} -> {j}")
        sys.exit(1)

    # 交互选择缺失参数
    if not branch:
        branch = prompt_branch(job, display)
    # 资源构建分支映射：资源构建 Jenkins 没有 master，自动用 dev
    resource_branch = "dev" if branch in ("master", "main") else branch
    if resource_branch != branch:
        print(f"  {WARN} 资源构建没有 '{branch}' 分支，自动使用 '{resource_branch}'")
    if not platform:
        platform = prompt_choice("平台", AVAILABLE_PLATFORMS, default=0)
    if not env:
        env = prompt_choice("环境", ["外网 (正式环境，连接生产仓库)", "内网 (测试环境)"], default=0)
        env = env.split(" ")[0]
    if not mode:
        mode = prompt_choice("模式", [
            "测试 (SNAPSHOT 版本 + gradle-snapshots 仓库)",
            "正式 (正式版本 + 自动创建 Git tag)",
        ], default=0)
        mode = mode.split(" ")[0]
    if not app_only:
        if not res_version:
            latest_ver = get_latest_res_version(job, resource_branch)
            default_ver = latest_ver or "7.0.1"
            res_version = prompt_input("应用版本号，用于文件命名和分类", default_ver) or default_ver
        hotupdate = prompt_input("HOTUPDATE (留空跳过)") or ""
        use_poco = prompt_input("USE_POCO (留空跳过)") or ""
    elif auto_yes:
        env = env or AVAILABLE_ENVS[0]
        mode = mode or AVAILABLE_MODES[0]

    # 确认
    print(f"\n{ROCKET} 构建参数确认:")
    print(f"    项目: {display}")
    print(f"    用户分支: {branch} | 资源分支: {resource_branch}")
    print(f"    平台: {platform} | 环境: {env} | 模式: {mode}")
    print(f"    应用版本: {res_version or '(跳过, --app-only)'} | 资源版本: {cocos_assets_version_input or '(Jenkins自动计算)'}")
    if hotupdate:
        print(f"    HOTUPDATE: {hotupdate}")
    if use_poco:
        print(f"    POCO: {use_poco}")

    if not auto_yes:
        try:
            confirm = input(f"\n确认构建? (Y/n): ").strip()
        except (EOFError, OSError):
            print("非交互模式，请使用 --yes 参数")
            sys.exit(42)
        if confirm and confirm.lower() not in ('y', 'yes', ''):
            print("已取消")
            sys.exit(0)

    if app_only:
        # --app-only 模式：跳过资源构建，直接触发 APP 构建
        if not app_version:
            app_version = cocos_assets_version_input  # 也接受 --cocos-assets-version=
        if not app_version:
            if mode == '测试' and job:
                print(f"  {ROCKET} 从 {job} 最后一次成功构建中检测组装资源版本...")
                detect_branches = [resource_branch, 'dev']
                for b in detect_branches:
                    if not b:
                        continue
                    job_info = get_job_info(job, b)
                    if job_info:
                        last = job_info.get('lastSuccessfulBuild')
                        if last:
                            console = get_console_tail(job, b, last['number'], is_multibranch=True)
                            if console:
                                m = re.search(r'测试版本:\s*(\S+)', console)
                                if m:
                                    app_version = m.group(1).replace('-SNAPSHOT', '')
                                    print(f"  {TICK} 从 {b} 检测到组装资源版本: {app_version}")
                                    break
            if not app_version:
                print(f"{CROSS} --app-only 模式需要指定 --app-version=版本号")
                sys.exit(1)
        build_result = 'SUCCESS'
        cocos_assets_version = app_version
        build_duration = '-'
        download_url = None
        next_build_num = None
        update_lines = []
        fail_reason = None
        print(f"\n{TICK} 跳过资源构建，直接触发 APP 构建 (版本: {cocos_assets_version})")
    else:
        # 获取构建信息
        print(f"\n  {ROCKET} 获取构建信息...")
        is_multibranch, next_build_num = resolve_job_info(job, resource_branch)
        if next_build_num is None:
            print(f"  {WARN} 无法获取构建号，可能为单 Job 模式")

        if next_build_num:
            print(f"  下次构建号: {next_build_num}")

        # 触发构建
        build_params = {
            'PLATFORM': platform,
            'RES_VERSION': res_version,
            'ENV': env,
            'MODE': mode,
        }
        if cocos_assets_version_input:
            build_params['VERSION'] = cocos_assets_version_input
        if hotupdate:
            build_params['HOTUPDATE'] = hotupdate
        if use_poco:
            build_params['USE_POCO'] = use_poco

        print(f"\n{ROCKET} 触发构建: {display}")
        print(f"    项目: {display}")
        print(f"    分支: {branch}")
        print(f"    参数: {build_params}")
        trigger_start = time.time()

        success = trigger_build(job, resource_branch, params=build_params)
        if not success:
            print(f"{CROSS} 构建触发失败")
            sys.exit(1)

        if next_build_num is None:
            print(f"  {WARN} 无法确定构建号，跳过轮询")
            print(f"\n{TICK} 构建已触发！请在 Jenkins 查看进度")
            sys.exit(0)

        # 轮询等待
        print(f"\n{HOURGLASS} 构建中...#{next_build_num}")
        build_result, info = poll_build(job, resource_branch, next_build_num, is_multibranch=is_multibranch)

        build_duration = format_duration(info)

        # 更新内容
        update_lines = []
        if build_result == 'SUCCESS':
            changelog = get_changelog(job, resource_branch, next_build_num) if is_multibranch else None
            if changelog:
                update_lines = changelog[:10]

        # 提取下载链接和组装资源版本号
        download_url = None
        output_filename = None
        cocos_assets_version = None
        if build_result == 'SUCCESS':
            print(f"\n  {ROCKET} 获取下载链接...")
            console_text = get_console_tail(job, resource_branch, next_build_num, is_multibranch=is_multibranch)
            if console_text:
                download_url, output_filename = extract_download_url(console_text, ('.zip', '.apk', '.7z'))
                if download_url:
                    print(f"  {TICK} 找到产物: {output_filename or os.path.basename(urllib.parse.urlparse(download_url).path)}")
                    print(f"  {CLIP} {download_url}")
                else:
                    print(f"  {WARN} 未在控制台输出中找到下载链接")
                # 从控制台提取资源构建的组装资源版本号
                ver_match = re.search(r'测试版本:\s*(\S+)', console_text)
                if ver_match:
                    console_ver = ver_match.group(1).replace('-SNAPSHOT', '')
                    print(f"  {TICK} 组装资源版本号: {console_ver}")
                else:
                    console_ver = None

                # 优先用控制台实际生成的版本，没有则回退到 --cocos-assets-version=
                cocos_assets_version = console_ver or cocos_assets_version_input

        # 失败原因
        fail_reason = None
        fail_suggestion = None
        if build_result != 'SUCCESS':
            print(f"\n  {ROCKET} 分析失败原因...")
            body = get_console_tail(job, resource_branch, next_build_num, tail_bytes=100*1024, is_multibranch=is_multibranch)
            if body:
                fail_reason, fail_suggestion = parse_failure_reason(body)
            if fail_reason:
                print(f"  {WARN} 原因: {fail_reason}")

    # 构建信息
    build_info = {
        'project': display,
        'job': job,
        'branch': branch,
        'channel': '-',
        'tag': '-',
        'spm': '-',
        'build_num': next_build_num,
        'result': build_result,
        'download_url': download_url or '(无)',
        'jenkins_url': JENKINS_URL,
    }

    build_info['build_url'] = build_jenkins_url(job, resource_branch if is_multibranch else None, next_build_num)

    print(f"\n  {ROCKET} 摘要: {display} #{next_build_num} [{build_result}]")
    print(f"  {CLIP} {build_info['build_url']}")
    if download_url:
        print(f"  {CLIP} {download_url}")

    # 钉钉通知（仅失败时通知，成功则由 APP 构建通知）
    if build_result != 'SUCCESS':
        print(f"\n  {ROCKET} 发送钉钉通知...")
        result_emoji = TICK if build_result == 'SUCCESS' else CROSS
        title = f"{result_emoji} {job} 构建{'成功' if build_result == 'SUCCESS' else '失败'}"

        total_str = format_seconds(time.time() - trigger_start)

        text = f"## {title}\n\n"
        text += f"| 参数 | 值 |\n|------|-----|\n"
        text += f"| 项目 | {job} |\n"
        text += f"| 分支 | {branch} |\n"
        text += f"| 平台 | {platform} |\n"
        text += f"| 环境 | {env} |\n"
        text += f"| 模式 | {mode} |\n"
        text += f"| 版本 | {res_version} |\n"
        text += f"| 构建号 | #{next_build_num} |\n"
        text += f"| 构建耗时 | {build_duration} |\n"
        text += f"| 通知耗时 | {total_str} |\n"
        text += f"| 结果 | {build_result} |\n"
        if hotupdate:
            text += f"| HOTUPDATE | {hotupdate} |\n"
        if use_poco:
            text += f"| POCO | {use_poco} |\n"
        text = build_dingtalk_footer(text, fail_reason, fail_suggestion, update_lines, download_url, build_info['build_url'])

        at_mobs = DINGTALK_AT_MOBILES if fail_reason else None
        at_uids = DINGTALK_AT_USERIDS if fail_reason else None
        dingtalk_send_markdown(title, text, at_mobiles=at_mobs, at_userids=at_uids, at_all=bool(fail_reason))

    # 下载产物
    local_path = None
    if download_url:
        print(f"\n  {ROCKET} 下载产物...")
        save_dir = os.path.join(DOWNLOAD_BASE, project_name)
        local_path = download_file(download_url, save_dir)
        if local_path:
            print(f"  {TICK} {local_path}")

    # 资源构建成功后触发 APP 构建
    if build_result == 'SUCCESS' and job in APP_JOB_MAP:
        app_job, app_display = APP_JOB_MAP[job]
        app_platform = PLATFORM_TO_APP.get(platform, 'harmony')

        print(f"\n{ROCKET} 资源构建成功，触发 APP 构建: {app_display}")
        print(f"    分支: {branch}")
        print(f"    平台: {app_platform}")
        print(f"    资源版本: {res_version}")
        if cocos_assets_version:
            print(f"    组装资源版本: {cocos_assets_version}")
        else:
            print(f"  {WARN} 未从控制台提取到组装资源版本")
            try:
                cocos_assets_version = input("请手动输入组装资源版本 (如 7.0.1.138): ").strip()
            except (EOFError, OSError):
                cocos_assets_version = ""
            if not cocos_assets_version:
                print(f"{CROSS} 未提供组装资源版本，跳过 APP 构建")
                print(f"\n{TICK} 完成!")
                return

        if not auto_yes:
            try:
                confirm = input("是否继续 APP 构建? (Y/n): ").strip()
            except (EOFError, OSError):
                confirm = 'y'
            if confirm.lower() not in ('y', 'yes', ''):
                print("  跳过 APP 构建")
                print(f"\n{TICK} 完成!")
                return

        # APP 版本 = APP 构建上一次成功构建的 VERSION
        app_version_param = None
        print(f"\n  {ROCKET} 检测 APP 上一次成功构建的版本...")
        for b in [branch, 'dev']:
            if not b:
                continue
            app_job_info = get_job_info(app_job, b)
            if app_job_info:
                last = app_job_info.get('lastSuccessfulBuild')
                if last:
                    params = get_build_params(app_job, b, last['number'])
                    if params and params.get('VERSION'):
                        app_version_param = str(params['VERSION']).strip()
                        print(f"  {TICK} 从 {b} 上次成功构建 (#{last['number']}) 获取到 VERSION: {app_version_param}")
                        break
        if not app_version_param:
            print(f"  {WARN}  未检测到 APP 上次成功版本")
            try:
                app_version_param = input("请手动输入 VERSION: ").strip()
            except (EOFError, OSError):
                app_version_param = ""
            if not app_version_param:
                print(f"{CROSS} VERSION 不能为空，取消构建")
                sys.exit(1)

        app_params = {
            'PLATFORM': app_platform,
            'COCOS_CREATOR_ASSETS_VERSION': cocos_assets_version,
        }
        if app_channel:
            app_params['CHANNEL'] = app_channel
        elif platform in ('harmonyos-next', 'android'):
            app_params['CHANNEL'] = 'official'
        elif platform == 'ios':
            app_params['CHANNEL'] = 'appstore'
        if app_version_param:
            app_params['VERSION'] = app_version_param
        if env:
            app_params['ENV'] = env
        if mode:
            app_params['MODE'] = mode

        # 获取 APP 构建信息
        app_job_info = get_job_info(app_job, branch)
        app_next_build = None
        if not app_job_info:
            app_job_info = get_job_info(app_job)
            if app_job_info:
                app_next_build = app_job_info.get('nextBuildNumber')
        else:
            app_next_build = app_job_info.get('nextBuildNumber')

        if app_next_build:
            print(f"  APP 下次构建号: {app_next_build}")

        # 触发 APP 构建
        app_success = trigger_build(app_job, branch, params=app_params)
        if not app_success:
            print(f"{CROSS} APP 构建触发失败")
            print(f"\n{TICK} 完成!")
            return

        if app_next_build:
            print(f"\n{TICK} APP 构建已触发 #{app_next_build}")
            # 轮询等待 APP 构建完成
            print(f"\n{HOURGLASS} APP 构建中...#{app_next_build}")
            app_result, app_info = poll_build(app_job, branch, app_next_build, is_multibranch=True)

            # 提取下载链接（根据平台区分扩展名）
            app_download_url = None
            if app_result == 'SUCCESS':
                app_console = get_console_tail(app_job, branch, app_next_build, is_multibranch=True)
                if app_console:
                    app_exts = ('.app', '.apk') if platform in ('harmonyos-next',) else ('.apk', '.zip')
                    app_download_url, _ = extract_download_url(app_console, app_exts)
                    if not app_download_url:
                        # 调试：打印控制台中包含扩展名的行
                        print(f"  {WARN} 未找到下载链接，控制台相关行:")
                        for ext in app_exts:
                            for ln in app_console.splitlines():
                                if ext in ln and ('nxrm' in ln or 'upload' in ln.lower() or 'nexus' in ln.lower()):
                                    print(f"    {ln.strip()[:200]}")

            # APP 失败原因分析
            app_fail_reason = None
            app_fail_suggestion = None
            if app_result != 'SUCCESS':
                app_body = get_console_tail(app_job, branch, app_next_build, tail_bytes=200*1024, is_multibranch=True)
                if app_body:
                    app_fail_reason, app_fail_suggestion = parse_failure_reason(app_body)

            # APP 构建耗时
            app_duration = format_duration(app_info)

            # 更新内容
            app_changelog = get_changelog(app_job, branch, app_next_build)
            app_update_lines = app_changelog[:10] if app_changelog else []

            # 钉钉通知 APP 构建结果（人为终止不通知）
            if app_result != 'ABORTED':
                app_result_emoji = TICK if app_result == 'SUCCESS' else CROSS
                app_title = f"{app_result_emoji} {app_display} 构建{'成功' if app_result == 'SUCCESS' else '失败'}"
                app_text = f"## {app_title}\n\n"
                app_text += f"| 参数 | 值 |\n|------|-----|\n"
                app_text += f"| 项目 | {app_display} |\n"
                app_text += f"| 分支 | {branch} |\n"
                app_text += f"| 平台 | {app_platform} |\n"
                app_text += f"| 资源版本 | {cocos_assets_version or '-'} |\n"
                app_text += f"| VERSION | {app_version_param or '-'} |\n"
                app_text += f"| 构建号 | #{app_next_build} |\n"
                app_text += f"| 构建耗时 | {app_duration} |\n"
                app_text += f"| 结果 | {app_result} |\n"
                app_build_url = build_jenkins_url(app_job, branch, app_next_build)
                app_text = build_dingtalk_footer(app_text, app_fail_reason, app_fail_suggestion, app_update_lines, app_download_url, app_build_url)

                app_at_mobs = DINGTALK_AT_MOBILES if app_fail_reason else None
                app_at_uids = DINGTALK_AT_USERIDS if app_fail_reason else None
                dingtalk_send_markdown(app_title, app_text, at_mobiles=app_at_mobs, at_userids=app_at_uids, at_all=bool(app_fail_reason))

                # 下载产物
                app_local_path = None
                if app_download_url:
                    print(f"\n  {ROCKET} 下载产物...")
                    app_save_dir = os.path.join(DOWNLOAD_BASE, project_name)
                    app_local_path = download_file(app_download_url, app_save_dir)

                # 安装到设备
                if app_local_path and os.path.exists(app_local_path):
                    ext = os.path.splitext(app_local_path)[1].lower()
                    if ext == '.app':
                        install_script = os.path.join(SCRIPT_DIR, 'tools', 'hdc_install.py')
                        if os.path.exists(install_script):
                            try:
                                install_input = input(f"\n  是否安装到鸿蒙设备? (Y/n): ").strip()
                            except (EOFError, OSError):
                                install_input = 'y' if auto_yes else ''
                            if install_input.lower() in ('y', 'yes', ''):
                                print(f"\n  {ROCKET} 安装到鸿蒙设备...")
                                subprocess.run([sys.executable, install_script, '--app', app_local_path, '--replace'])
                    elif ext == '.apk':
                        install_exe = os.path.join(SCRIPT_DIR, 'tools', 'APK安装_卸载旧版本.exe')
                        if os.path.exists(install_exe):
                            try:
                                install_input = input(f"\n  是否安装到手机? (Y/n): ").strip()
                            except (EOFError, OSError):
                                install_input = 'y' if auto_yes else ''
                            if install_input.lower() in ('y', 'yes', ''):
                                print(f"\n  {ROCKET} 安装 APK 到手机...")
                                ret = subprocess.run([install_exe, '--apk', app_local_path], input='\n', text=True)
                                print(f"  {TICK if ret.returncode == 0 else WARN} {'安装完成' if ret.returncode == 0 else f'安装失败 (exit {ret.returncode})'}")

                # 正式包保存测试通过邮件
                if app_download_url and mode == '正式':
                    send_script = os.path.join(SCRIPT_DIR, 'tools', 'send_email.py')
                    if os.path.exists(send_script):
                        changes_str = "|".join(app_update_lines[:10]) if app_update_lines else ""
                        try:
                            email_confirm = input(f"\n  {CLIP} 是否保存测试通过邮件到草稿箱? (Y/n): ").strip()
                        except (EOFError, OSError):
                            email_confirm = 'y' if auto_yes else ''
                        if email_confirm.lower() in ('y', 'yes', ''):
                            print(f"\n  {ROCKET} 启动邮件草稿...")
                            if changes_str:
                                subprocess.run([sys.executable, send_script, '--url', app_download_url, '--draft', '--changes', changes_str, '--yes'])
                            else:
                                subprocess.run([sys.executable, send_script, '--url', app_download_url, '--draft'])
            else:
                print(f"  {WARN} 构建被手动终止，跳过通知")
        else:
            print(f"\n{TICK} APP 构建已触发！请在 Jenkins 查看进度")

    print(f"\n{TICK} 完成!")


if __name__ == '__main__':
    main()
