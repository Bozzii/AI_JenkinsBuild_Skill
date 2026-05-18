#!/usr/bin/env python3
"""
Jenkins 构建公共模块 —— 配置、HTTP 请求、钉钉通知、失败分析、下载等
被 build_and_notify.py 和 build_minigame.py 共用
"""
import os, sys, time, re, json, urllib.request, urllib.parse, base64, hmac, hashlib
import http.cookiejar as cookiejar

# Windows GBK 编码兼容
if hasattr(sys.stdout, 'reconfigure'):
    sys.stdout.reconfigure(encoding='utf-8', errors='replace')
if hasattr(sys.stderr, 'reconfigure'):
    sys.stderr.reconfigure(encoding='utf-8', errors='replace')

# 控制台安全输出
TICK = "[OK]"
CROSS = "[X]"
ROCKET = "[>]"
CLIP = "[LINK]"
WARN = "[!]"
HOURGLASS = "[WAIT]"

SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))

# =========================================
# 配置
# =========================================
def read_config(filepath):
    config = {}
    if not os.path.exists(filepath):
        return config
    with open(filepath, 'r', encoding='utf-8') as f:
        for line in f:
            line = line.strip()
            if '=' in line and not line.startswith('#'):
                k, v = line.split('=', 1)
                config[k.strip()] = v.strip('"').strip("'")
    return config

cfg = read_config(os.path.join(SCRIPT_DIR, 'config.sh'))

JENKINS_URL = cfg.get('JENKINS_URL', 'http://jenkins.example.com').rstrip('/')
JENKINS_USER = cfg.get('JENKINS_USER', '')
JENKINS_TOKEN = cfg.get('JENKINS_TOKEN', '')
DINGTALK_WEBHOOK = cfg.get('DINGTALK_WEBHOOK_URL', '')
DINGTALK_SECRET = cfg.get('DINGTALK_SECRET', '')
DINGTALK_AT_MOBILES = [re.sub(r'^\+86-', '', m.strip()) for m in cfg.get('DINGTALK_AT_MOBILES', '').split(',') if m.strip()]
DINGTALK_AT_USERIDS = [u.strip() for u in cfg.get('DINGTALK_AT_USERID', '').split(',') if u.strip()]
DINGTALK_RC_NOTIFY_MOBILE = re.sub(r'^\+86-', '', cfg.get('DINGTALK_RC_NOTIFY_MOBILE', '').strip()) if cfg.get('DINGTALK_RC_NOTIFY_MOBILE', '') else ''
NEXUS_USER = cfg.get('NEXUS_USER', '')
NEXUS_PASS = cfg.get('NEXUS_PASS', '')
if not JENKINS_USER or not JENKINS_TOKEN:
    print(f"  {WARN} Jenkins 认证未配置，请在 config.sh 中设置 JENKINS_USER 和 JENKINS_TOKEN")
DOWNLOAD_BASE = os.path.expanduser('~/Desktop/APP-Download')

# Cookie 会话（Jenkins Crumb 需要保持 session）
_cookie_jar = cookiejar.CookieJar()
_opener = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(_cookie_jar))
urllib.request.install_opener(_opener)


# =========================================
# HTTP 请求
# =========================================
def http_request(method, url, auth=None, data=None, headers=None, timeout=30, retries=2):
    if headers is None:
        headers = {}
    if auth:
        b64 = base64.b64encode(f"{auth[0]}:{auth[1]}".encode()).decode()
        headers['Authorization'] = f"Basic {b64}"
    if data is not None and isinstance(data, dict):
        data = urllib.parse.urlencode(data).encode()
    req = urllib.request.Request(url, data=data, headers=headers, method=method)
    last_error = None
    for attempt in range(1 + retries):
        try:
            resp = urllib.request.urlopen(req, timeout=timeout)
            return resp.status, resp.read().decode('utf-8', errors='replace')
        except urllib.error.HTTPError as e:
            return e.code, e.read().decode('utf-8', errors='replace')
        except urllib.error.URLError as e:
            last_error = e
            if attempt < retries:
                time.sleep(2 ** attempt)
            continue
    return 0, str(last_error)


def get_crumb():
    if not JENKINS_USER or not JENKINS_TOKEN:
        print(f"  {CROSS} Jenkins 认证未配置")
        return None
    url = f"{JENKINS_URL}/crumbIssuer/api/json"
    code, body = http_request('GET', url, auth=(JENKINS_USER, JENKINS_TOKEN))
    if code == 200:
        try:
            return json.loads(body)['crumb']
        except (json.JSONDecodeError, KeyError):
            print(f"  {WARN}  解析 Crumb 失败: {body[:200]}")
            return None
    if code == 404:
        return ''
    print(f"  {WARN}  获取 Crumb 失败: HTTP {code}")
    return None


# =========================================
# Jenkins 信息获取
# =========================================
def get_job_info(job, branch=None):
    if branch:
        url = f"{JENKINS_URL}/job/{urllib.parse.quote(job, safe='')}/job/{urllib.parse.quote(branch, safe='')}/api/json"
    else:
        url = f"{JENKINS_URL}/job/{urllib.parse.quote(job, safe='')}/api/json"
    code, body = http_request('GET', url, auth=(JENKINS_USER, JENKINS_TOKEN))
    if code == 200:
        try:
            return json.loads(body)
        except json.JSONDecodeError:
            return None
    return None


def get_build_info(job, branch, build_num):
    url = f"{JENKINS_URL}/job/{urllib.parse.quote(job, safe='')}/job/{urllib.parse.quote(branch, safe='')}/{build_num}/api/json"
    code, body = http_request('GET', url, auth=(JENKINS_USER, JENKINS_TOKEN))
    if code == 200:
        try:
            return json.loads(body)
        except json.JSONDecodeError:
            return None
    return None


def get_build_info_single(job, build_num):
    url = f"{JENKINS_URL}/job/{urllib.parse.quote(job, safe='')}/{build_num}/api/json"
    code, body = http_request('GET', url, auth=(JENKINS_USER, JENKINS_TOKEN))
    if code == 200:
        try:
            return json.loads(body)
        except json.JSONDecodeError:
            return None
    return None


# =========================================
# 触发构建
# =========================================
def trigger_build(job, branch, params=None):
    """通用构建触发，params 为 dict（如 {'channel':'Official','tag':'beta'}）"""
    crumb = get_crumb()
    if crumb is None:
        print(f"  {CROSS} 无法获取 Crumb")
        return False
    headers = {}
    if crumb:
        headers['Jenkins-Crumb'] = crumb

    query = urllib.parse.urlencode(params) if params else ''
    params_display = ', '.join(f"{k}={v}" for k, v in (params or {}).items()) or '(无)'

    # 多分支 URL
    multi_url = f"{JENKINS_URL}/job/{urllib.parse.quote(job, safe='')}/job/{urllib.parse.quote(branch, safe='')}/buildWithParameters"
    clean_multi_url = multi_url
    if query:
        multi_url += f"?{query}"

    print(f"    构建参数: {params_display}")
    code, body = http_request('POST', multi_url, auth=(JENKINS_USER, JENKINS_TOKEN), headers=headers)
    if code in (201, 200, 303):
        print(f"  {TICK} 构建已触发 (多分支模式, HTTP {code})")
        print(f"  {CLIP} 构建地址: {JENKINS_URL}/job/{urllib.parse.quote(job, safe='')}/job/{urllib.parse.quote(branch, safe='')}/")
        return True

    if code == 500 and params:
        print(f"  HTTP 500，尝试不带参数重试...")
        code, body = http_request('POST', clean_multi_url, auth=(JENKINS_USER, JENKINS_TOKEN), headers=headers)
        if code in (201, 200, 303):
            print(f"  {TICK} 构建已触发 (多分支模式, 无参数, HTTP {code})")
            print(f"  {CLIP} 构建地址: {JENKINS_URL}/job/{urllib.parse.quote(job, safe='')}/job/{urllib.parse.quote(branch, safe='')}/")
            return True

    # 单 Job URL 回退
    single_url = f"{JENKINS_URL}/job/{urllib.parse.quote(job, safe='')}/buildWithParameters"
    clean_single_url = single_url
    if query:
        single_url += f"?{query}"

    print(f"  {WARN}  多分支路径失败 (HTTP {code})，尝试普通模式...")
    code, body = http_request('POST', single_url, auth=(JENKINS_USER, JENKINS_TOKEN), headers=headers)
    if code in (201, 200, 303):
        print(f"  {TICK} 构建已触发 (普通模式, HTTP {code})")
        print(f"  {CLIP} 构建地址: {JENKINS_URL}/job/{urllib.parse.quote(job, safe='')}/")
        return True

    if code == 500 and params:
        code, body = http_request('POST', clean_single_url, auth=(JENKINS_USER, JENKINS_TOKEN), headers=headers)
        if code in (201, 200, 303):
            print(f"  {TICK} 构建已触发 (普通模式, 无参数, HTTP {code})")
            print(f"  {CLIP} 构建地址: {JENKINS_URL}/job/{urllib.parse.quote(job, safe='')}/")
            return True

    print(f"  {CROSS} 触发失败: HTTP {code}")
    if body:
        print(f"    响应: {body[:300]}")
    return False


def get_branches(job):
    """获取多分支流水线的分支列表"""
    url = f"{JENKINS_URL}/job/{urllib.parse.quote(job, safe='')}/api/json?tree=jobs[name]"
    code, body = http_request('GET', url, auth=(JENKINS_USER, JENKINS_TOKEN))
    if code == 200:
        try:
            data = json.loads(body)
            jobs = data.get('jobs', [])
            branches = [j['name'] for j in jobs if j.get('name')]
            return branches if branches else None
        except (json.JSONDecodeError, KeyError):
            return None
    return None


def get_build_params(job, branch, build_num):
    """从 Jenkins 获取构建参数，返回 dict（如 {'channel':'Official','tag':'RC'}）"""
    url = f"{JENKINS_URL}/job/{urllib.parse.quote(job, safe='')}/job/{urllib.parse.quote(branch, safe='')}/{build_num}/api/json?tree=actions[parameters[name,value]]"
    code, body = http_request('GET', url, auth=(JENKINS_USER, JENKINS_TOKEN))
    if code != 200:
        # 尝试单 job 模式
        url = f"{JENKINS_URL}/job/{urllib.parse.quote(job, safe='')}/{build_num}/api/json?tree=actions[parameters[name,value]]"
        code, body = http_request('GET', url, auth=(JENKINS_USER, JENKINS_TOKEN))
    if code == 200:
        try:
            data = json.loads(body)
            for action in data.get('actions', []):
                params = action.get('parameters')
                if params:
                    return {p['name']: p['value'] for p in params if 'name' in p and 'value' in p}
        except (json.JSONDecodeError, KeyError):
            return None
    return None


def stop_build(job, branch, build_num, is_multibranch=True):
    """终止 Jenkins 构建"""
    if is_multibranch:
        url = f"{JENKINS_URL}/job/{urllib.parse.quote(job, safe='')}/job/{urllib.parse.quote(branch, safe='')}/{build_num}/stop"
    else:
        url = f"{JENKINS_URL}/job/{urllib.parse.quote(job, safe='')}/{build_num}/stop"
    crumb = get_crumb()
    code, body = http_request('POST', url, auth=(JENKINS_USER, JENKINS_TOKEN),
                               headers={'Jenkins-Crumb': crumb} if crumb else {})
    if code in (200, 201, 302, 303):
        print(f"  {TICK} 已终止构建 #{build_num}")
        return True
    print(f"  {WARN}  终止失败: HTTP {code}")
    return False


def prompt_branch(job, display_name):
    """交互式选择分支：从 Jenkins 拉取分支列表供选择，失败则手动输入"""
    branches = get_branches(job) if job else None
    if branches:
        print(f"\n请选择 {display_name} 的分支:")
        for i, b in enumerate(branches):
            print(f"  {i + 1}) {b}")
        try:
            raw = input(f"请输入 (1-{len(branches)}, 或直接输入分支名): ").strip()
        except (EOFError, OSError):
            raw = ""
        if raw:
            try:
                idx = int(raw) - 1
                if 0 <= idx < len(branches):
                    return branches[idx]
            except ValueError:
                return raw
    try:
        branch = input(f"\n请输入分支名 (如 master, dev): ").strip()
    except (EOFError, OSError):
        branch = ""
    if branch:
        return branch
    print("分支名不能为空")
    sys.exit(1)


# =========================================
# 钉钉通知
# =========================================
def dingtalk_sign():
    if not DINGTALK_SECRET:
        return DINGTALK_WEBHOOK
    timestamp = int(time.time() * 1000)
    string_to_sign = f'{timestamp}\n{DINGTALK_SECRET}'
    sign = base64.b64encode(
        hmac.new(DINGTALK_SECRET.encode(), string_to_sign.encode(), hashlib.sha256).digest()
    ).decode()
    return f'{DINGTALK_WEBHOOK}&timestamp={timestamp}&sign={urllib.parse.quote(sign)}'


def dingtalk_send_markdown(title, text, at_mobiles=None, at_userids=None, at_all=False):
    if not DINGTALK_WEBHOOK:
        print(f"  {WARN}  未配置钉钉 Webhook，跳过通知")
        return
    url = dingtalk_sign()
    payload = {"msgtype": "markdown", "markdown": {"title": title, "text": text}}
    if at_all:
        payload["at"] = {"isAtAll": True}
    else:
        at_info = {}
        if at_userids:
            at_info["atUserIds"] = at_userids
        if at_mobiles:
            at_info["atMobiles"] = at_mobiles
        if at_info:
            at_info["isAtAll"] = False
            payload["at"] = at_info
    data = json.dumps(payload, ensure_ascii=False).encode('utf-8')
    req = urllib.request.Request(url, data=data, headers={'Content-Type': 'application/json'})
    try:
        resp = urllib.request.urlopen(req, timeout=10)
        result = json.loads(resp.read())
        if result.get('errcode') == 0:
            print(f"  {TICK} 钉钉通知已发送")
        else:
            print(f"  {WARN}  钉钉返回: {result}")
    except Exception as e:
        print(f"  {WARN}  钉钉发送失败: {e}")


# =========================================
# 下载
# =========================================
def download_file(download_url, save_dir):
    """使用 Nexus 凭证下载文件（自动重试 2 次）"""
    if not download_url:
        return None
    os.makedirs(save_dir, exist_ok=True)
    filename = os.path.basename(urllib.parse.urlparse(download_url).path)
    save_path = os.path.join(save_dir, filename)
    print(f"  下载到: {save_path}")
    b64 = base64.b64encode(f"{NEXUS_USER}:{NEXUS_PASS}".encode()).decode()
    headers = {'Authorization': f"Basic {b64}"}
    req = urllib.request.Request(download_url, headers=headers)
    last_error = None
    for attempt in range(3):
        try:
            resp = urllib.request.urlopen(req, timeout=300)
            with open(save_path, 'wb') as f:
                while True:
                    chunk = resp.read(8192)
                    if not chunk:
                        break
                    f.write(chunk)
            print(f"  {TICK} 下载完成: {save_path}")
            return save_path
        except Exception as e:
            last_error = e
            if attempt < 2:
                print(f"  {WARN}  下载重试 ({attempt + 1}/2)...")
                time.sleep(3)
            continue
    print(f"  {CROSS} 下载失败: {last_error}")
    return None


# =========================================
# 变更记录
# =========================================
def get_changelog(job, branch, build_num):
    url = f"{JENKINS_URL}/job/{urllib.parse.quote(job, safe='')}/job/{urllib.parse.quote(branch, safe='')}/{build_num}/api/json?tree=changeSet[items[msg]]"
    code, body = http_request('GET', url, auth=(JENKINS_USER, JENKINS_TOKEN))
    if code == 200:
        try:
            data = json.loads(body)
            items = data.get('changeSet', {}).get('items', [])
            msgs = [i['msg'].strip() for i in items if i.get('msg')]
            if msgs:
                return msgs
        except (json.JSONDecodeError, KeyError):
            pass
    return None


# =========================================
# 失败原因分析
# =========================================
def parse_failure_reason(console_text):
    if not console_text:
        return None, None
    reason = None
    traceback_m = re.search(r'(Traceback[\s\S]{0,500}(?:Error|Exception)[^\n]*\n(?:.*(?:File|line)[^\n]*\n?){0,3})', console_text)
    if traceback_m:
        reason = traceback_m.group(1).strip()[:200]
    if not reason:
        # 优先匹配具体/有意义的错误（从下往上，但具体错误优先于通用退出码）
        specific_patterns = [
            r'(Gradle build daemon disappeared[^\n]*)',
            r'(daemon has disappeared)',
            r'(Java heap space|OutOfMemoryError|GC overhead limit exceeded)',
            r'(Could not resolve all files|Could not resolve dependencies)',
            r'(FAILURE: Build failed with an exception)',
            r'(What went wrong:\s*[^\n]+)',
            r'(Compilation\s*(failed|error)[^\n]*)',
            r'(Test\s*(failed|FAILED))',
            r'(Timed out|timeout\s*expired)',
        ]
        lines = console_text.splitlines()
        # 先找具体错误
        for pattern in specific_patterns:
            for i in range(len(lines) - 1, -1, -1):
                m = re.search(pattern, lines[i], re.IGNORECASE)
                if m:
                    reason = m.group(1).strip()[:200]
                    break
            if reason:
                break
    if not reason:
        generic_patterns = [
            r'(FAILED:\s*[^\n]+)', r'(Could not resolve[^\n]+)', r'(Read timed out)',
            r'(Remote host terminated the handshake)', r'(error:\s*[^\n]+)', r'(Error:\s*[^\n]+)',
            r'(ERROR:\s*[^\n]+)', r'(exit code \d+)', r'(script returned exit code \d+)',
        ]
        for i in range(len(lines) - 1, -1, -1):
            line = lines[i]
            for pattern in generic_patterns:
                m = re.search(pattern, line, re.IGNORECASE)
                if m:
                    reason = m.group(1).strip()[:200]
                    break
            if reason:
                break
    if not reason:
        tail_lines = [l.strip() for l in lines[-5:] if l.strip()]
        if tail_lines:
            reason = tail_lines[-1][:200]
    if not reason:
        return None, None
    suggestion = _analyze_fail_suggestion(reason, console_text)
    return reason, suggestion


def _analyze_fail_suggestion(reason, console_text):
    text = reason + '\n' + (console_text or '')[-3000:]
    if re.search(r'Gradle build daemon disappeared|daemon has disappeared|build daemon', text):
        return ("1. Jenkins 服务器内存不足，Gradle daemon 被系统杀掉（OOM）\n"
                "2. 重试构建通常可恢复\n"
                "3. 如频繁出现，需联系运维增加 Jenkins 服务器内存或调整 Gradle JVM 参数")
    if re.search(r'Read timed out|Could not resolve|Remote host terminated', text):
        return ("1. Jenkins 服务器网络受限，无法访问外部仓库\n"
                "2. 依赖仓库地址失效或已迁移\n"
                "3. 联系运维检查服务器 HTTPS 代理配置")
    if re.search(r'Compilation\s*error|compile.*error|unexpected token|symbol not found', text, re.IGNORECASE):
        return "代码编译错误，请检查最近提交的代码是否有语法问题"
    if re.search(r'Failed to connect to.*git|Could not read from remote|Authentication failed', text, re.IGNORECASE):
        return "Git 拉取代码失败，检查仓库地址和权限"
    if re.search(r'Test\s*failed|test.*FAILED|TESTS FAILED', text, re.IGNORECASE):
        return "单元测试未通过，请检查测试报告"
    if re.search(r'Lint|lint found|lint.*error', text, re.IGNORECASE):
        return "代码 Lint 检查未通过，请修复代码规范问题"
    if re.search(r'Timeout|timed out|timeout', text, re.IGNORECASE):
        return "构建超时，可能是资源不足或依赖下载过慢"
    return None


# =========================================
# 控制台输出获取
# =========================================
def get_console_tail(job, branch, build_num, tail_bytes=200*1024, is_multibranch=True):
    """获取构建控制台末尾内容"""
    if is_multibranch:
        console_url = f"{JENKINS_URL}/job/{urllib.parse.quote(job, safe='')}/job/{urllib.parse.quote(branch, safe='')}/{build_num}/consoleText"
    else:
        console_url = f"{JENKINS_URL}/job/{urllib.parse.quote(job, safe='')}/{build_num}/consoleText"
    start_byte = 0
    try:
        head_req = urllib.request.Request(console_url, method='HEAD')
        b64 = base64.b64encode(f"{JENKINS_USER}:{JENKINS_TOKEN}".encode()).decode()
        head_req.add_header('Authorization', f"Basic {b64}")
        head_resp = urllib.request.urlopen(head_req, timeout=10)
        total_size = int(head_resp.headers.get('Content-Length', 0))
        if total_size > tail_bytes:
            start_byte = total_size - tail_bytes
    except Exception:
        pass
    code, body = http_request('GET', console_url + (f"?start={start_byte}" if start_byte > 0 else ''),
                               auth=(JENKINS_USER, JENKINS_TOKEN))
    return body if code == 200 else None


# =========================================
# 下载链接提取
# =========================================
def extract_download_url(console_text, extensions=('.apk', '.zip', '.rpk')):
    """从控制台输出提取 Nexus 下载链接，支持多种扩展名"""
    if not console_text:
        return None, None
    for line in console_text.splitlines():
        line = line.strip()
        for ext in extensions:
            if 'nexus.example.com' in line and ext in line:
                urls = re.findall(rf'https?://nexus\.example\.com[^\s\'\"<>`]+{re.escape(ext)}', line)
                if urls:
                    return urls[0], os.path.basename(urllib.parse.urlparse(urls[0]).path)
                urls = re.findall(rf'https?://[^\s\'\"<>`]+\.{ext[1:]}', line)
                for u in urls:
                    if 'nexus' in u:
                        return u, os.path.basename(urllib.parse.urlparse(u).path)
        if 'Uploading' in line:
            for ext in extensions:
                if ext in line:
                    urls = re.findall(rf'https?://[^\s\'\"<>`]+{re.escape(ext)}', line)
                    for u in urls:
                        if 'nexus' in u:
                            return u, os.path.basename(urllib.parse.urlparse(u).path)
    return None, None


# =========================================
# 格式化构建耗时
# =========================================
def format_duration(info):
    if not info:
        return ""
    duration_ms = info.get('duration', 0) or 0
    if not duration_ms:
        return ""
    total_sec = duration_ms // 1000
    return f"{total_sec // 60}分{total_sec % 60}秒" if total_sec >= 60 else f"{total_sec}秒"


# =========================================
# 构建轮询（通用流程）
# =========================================
def poll_build(job, branch, build_num, is_multibranch=True, interval=10, max_attempts=180):
    """轮询等待构建完成，返回 (build_result, info)"""
    poll_func = get_build_info if is_multibranch else get_build_info_single
    result = None
    info = None
    detected = False
    start_ts = 0

    for attempt in range(1, max_attempts + 1):
        time.sleep(interval)
        info = poll_func(job, branch, build_num) if is_multibranch else poll_func(job, build_num)

        if info is None:
            if not detected and attempt % 12 == 0:
                print(f"  {HOURGLASS} 等待开始... ({attempt * interval // 60}分钟)")
            continue

        if not detected:
            detected = True
            start_ts = info.get('timestamp', 0) or 0

        building = info.get('building', True)
        res = info.get('result')

        if not building and res:
            result = res
            break

        if attempt % 12 == 0:
            elapsed = ((time.time() * 1000 - start_ts) / 60000) if start_ts else 0
            print(f"  {HOURGLASS} #{build_num} ({elapsed:.0f}分钟)...")

    if result is None:
        print(f"\n  {WARN} 等待超时（{max_attempts * interval // 60} 分钟）")
        info = poll_func(job, branch, build_num) if is_multibranch else poll_func(job, build_num)
        if info:
            result = info.get('result', 'UNKNOWN')

    print(f"  {TICK} #{build_num} {result}")
    return result, info
