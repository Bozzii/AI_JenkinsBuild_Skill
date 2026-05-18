#!/usr/bin/env python3
"""
发送阿里企业邮件

用法:
  python send_email.py --url <下载链接>                     从构建链接自动填充邮件
  python send_email.py "主题" "正文"                       直接指定
  echo "正文" | python send_email.py "主题"                从 stdin 读正文
"""
import os, sys, smtplib, imaplib, argparse, re, email as email_module
from email.mime.text import MIMEText
from email.header import Header

# stdout/stderr/stdin 强制 UTF-8（兼容 Git Bash 和管道输入）
for _stream in (sys.stdout, sys.stderr, sys.stdin):
    if hasattr(_stream, 'reconfigure'):
        _stream.reconfigure(encoding='utf-8')

def safe_input(prompt=''):
    """兼容 Windows 管道编码问题的输入"""
    try:
        s = input(prompt)
        # 移除代理项字符（Windows 管道编码错乱导致）
        return s.encode('utf-8', errors='replace').decode('utf-8')
    except (EOFError, OSError):
        return ''

SCRIPT_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CONFIG_FILE = os.path.join(SCRIPT_DIR, 'config.sh')

# Jenkins Job 名 → 中文项目名映射（用于从 URL 文件名反向查找，请根据实际项目修改）
JOB_KEYWORDS = {
    'ExampleA': '示例项目A',
    'ExampleB': '示例项目B',
    'ExampleMini': '示例小游戏',
}

def read_config():
    cfg = {}
    if not os.path.exists(CONFIG_FILE):
        return cfg
    with open(CONFIG_FILE, 'r', encoding='utf-8') as f:
        for line in f:
            line = line.strip()
            if '=' in line and not line.startswith('#'):
                k, v = line.split('=', 1)
                cfg[k.strip()] = v.strip('"').strip("'")
    return cfg

def parse_url(url):
    """从下载链接解析项目名、版本号、渠道、SPM，返回 (项目名, 版本号, 渠道, 渠道显示, 项目类型, spm)
    项目类型: 'android', 'lua' 或 'minigame'
    """
    path = url.rstrip('/').split('/')
    version = path[-2]
    filename = path[-1]
    # 提取 SPM（文件名格式: {项目}-{版本}-{SPM}-Build{build号}.{渠道}.apk）
    spm = ''
    spm_match = re.search(r'-(\d+\.\d+)-Build', filename)
    if spm_match:
        spm = spm_match.group(1)
    # 判断项目类型
    is_lua = 'lua' in filename.lower()
    is_minigame = '-mini' in filename.lower()
    # 渠道在 Build{N}.{Channel}.apk 或 filename 末尾
    channel_match = re.search(r'\.(\w+)\.apk$', filename)
    if channel_match:
        channel = channel_match.group(1)
    elif is_minigame:
        ch = re.search(r'Build\d+\.(\w+)\.zip$', filename)
        channel = ch.group(1) if ch else 'Official'
    else:
        channel = 'Official' if not is_lua else ''
    # 渠道显示名映射
    CHANNEL_DISPLAY = {
        'Official': '官网',
        'ChannelA': '示例渠道A',
        'ChannelB': '示例渠道B',
        'ChannelC': '示例渠道C',
        'example-channel-a': '示例渠道A',
        'example-channel-b': '示例渠道B',
        'example-channel-c': '示例渠道C',
        'example-channel-d': '示例渠道D',
        'example-channel-e': '示例渠道E',
        'example-channel-f': '示例渠道F',
        'example-channel-g': '示例渠道G',
        'example-channel-h': '示例渠道H',
        'example-channel-i': '示例渠道I',
        'example-channel-j': '示例渠道J',
        'example-channel-k': '示例渠道K',
        'example-channel-l': '示例渠道L',
    }
    channel_display = CHANNEL_DISPLAY.get(channel, channel)
    # 项目名
    project = '未知'
    for eng, cn in JOB_KEYWORDS.items():
        if filename.startswith(eng):
            project = cn
            break
    if is_minigame and project != '未知':
        project = f"{project}小游戏"
    proj_type = 'minigame' if is_minigame else ('lua' if is_lua else 'android')
    return project, version, channel, channel_display, proj_type, spm

def send_email(smtp_server, port, use_ssl, sender, password, to_list, cc_list, subject, body, body_type='plain'):
    if use_ssl:
        server = smtplib.SMTP_SSL(smtp_server, port)
    else:
        server = smtplib.SMTP(smtp_server, port)
        server.starttls()
    server.login(sender, password)
    msg = build_msg(sender, to_list, cc_list, subject, body, body_type)
    all_recipients = to_list + cc_list
    server.sendmail(sender, all_recipients, msg.as_string())
    server.quit()

def save_draft(sender, password, to_list, cc_list, subject, body, body_type='plain'):
    """保存邮件到草稿箱（IMAP）"""
    msg = build_msg(sender, to_list, cc_list, subject, body, body_type)
    server, draft_folder = _imap_login(sender, password)
    if not server:
        return None
    try:
        status, _ = server.append(draft_folder, None, None, msg.as_bytes())
        server.logout()
        if status == 'OK':
            return draft_folder
    except imaplib.IMAP4.error:
        pass
    server.logout()
    return None

def save_or_update_draft(sender, password, to_list, cc_list, subject, body, body_type, new_url, spm):
    """保存或更新草稿箱中的邮件。
    如果草稿箱已有同主题邮件（同项目+版本+渠道），追加新的 SPM 链接到资源地址中；
    否则创建新草稿。
    """
    # 1) 查找已有同主题草稿
    existing = _find_draft_by_subject(sender, password, subject)
    if existing:
        folder, body_html = existing
        # 检查新链接是否已存在且格式正确
        if spm and new_url in body_html:
            print(f"  [OK] 链接已存在，无需更新: (SPM:{spm})")
            return folder
        # 没有 SPM 时直接替换整个草稿（无需追加链接，也没有 SPM 区分多包）
        if not spm:
            _delete_all_drafts(sender, password, folder, subject)
            return save_draft(sender, password, to_list, cc_list, subject, body, body_type)
        # 有 SPM 时在测试通过前追加新链接
        spm_prefix = f'(SPM:{spm}):'
        spm_line = f'{spm_prefix}<a href="{new_url}">{new_url}</a><br>\n测试通过'
        new_body = body_html.replace('测试通过', spm_line, 1)
        # 删除旧草稿
        _delete_all_drafts(sender, password, folder, subject)
        # 保存新草稿
        msg = build_msg(sender, to_list, cc_list, subject, new_body, body_type)
        server2, draft_folder = _imap_login(sender, password)
        if not server2:
            return None
        try:
            status, _ = server2.append(draft_folder, None, None, msg.as_bytes())
            server2.logout()
            if status == 'OK':
                spm_msg = f" (SPM:{spm})" if spm else ""
                print(f"  [OK] 已追加链接到已有草稿:{spm_msg}")
                return draft_folder
        except imaplib.IMAP4.error:
            pass
        server2.logout()
        return None

    # 2) 没有同主题草稿，创建新草稿
    return save_draft(sender, password, to_list, cc_list, subject, body, body_type)


def _imap_login(sender, password):
    """登录 IMAP 并找到草稿箱，返回 (server, draft_folder) 或 (None, None)"""
    try:
        server = imaplib.IMAP4_SSL('imap.example.com', 993)
        server.login(sender, password)
    except imaplib.IMAP4.error:
        return None, None
    status, folders = server.list()
    draft_folder = None
    if status == 'OK':
        for line in folders:
            name = line.decode().split('"/"')[-1].strip().strip('"')
            if 'draft' in name.lower() or '草稿' in name:
                draft_folder = name
                break
    if not draft_folder:
        draft_folder = 'Drafts'
    return server, draft_folder


def _find_draft_by_subject(sender, password, subject):
    """在草稿箱中查找同主题邮件（全量拉取后遍历解码Subject过滤），返回 (folder, body_html) 或 None"""
    server, folder = _imap_login(sender, password)
    if not server:
        return None
    try:
        server.select(folder)
        status, data = server.search(None, 'ALL')
        if status != 'OK' or not data[0]:
            server.logout()
            return None
        uids = data[0].split()
        # 从后往前遍历（最新的优先）
        for uid in reversed(uids):
            status, hdr_data = server.fetch(uid, '(BODY.PEEK[HEADER.FIELDS (SUBJECT)])')
            if status != 'OK':
                continue
            raw_msg = email_module.message_from_bytes(hdr_data[0][1])
            raw_subject = raw_msg['Subject'] or ''
            # 解码 MIME 编码的 Subject
            decoded_parts = email_module.header.decode_header(raw_subject)
            decoded_subject = ''
            for part, charset in decoded_parts:
                if isinstance(part, bytes):
                    decoded_subject += part.decode(charset or 'utf-8', errors='replace')
                else:
                    decoded_subject += part
            if subject not in decoded_subject:
                continue
            # 找到匹配，获取完整内容
            status, msg_data = server.fetch(uid, '(BODY[])')
            if status != 'OK':
                continue
            raw_email = email_module.message_from_bytes(msg_data[0][1])
            body_html = ''
            if raw_email.is_multipart():
                for part in raw_email.walk():
                    if part.get_content_type() == 'text/html':
                        body_html = part.get_payload(decode=True).decode('utf-8', errors='replace')
                        break
            else:
                body_html = raw_email.get_payload(decode=True).decode('utf-8', errors='replace')
            server.logout()
            return folder, body_html
        server.logout()
        return None
    except Exception:
        server.logout()
        return None


def _delete_all_drafts(sender, password, folder, subject):
    """删除草稿箱中所有匹配主题的草稿"""
    server, _ = _imap_login(sender, password)
    if not server:
        return
    try:
        server.select(folder)
        status, data = server.search(None, 'ALL')
        if status == 'OK' and data[0]:
            for uid in data[0].split():
                status, hdr = server.fetch(uid, '(BODY.PEEK[HEADER.FIELDS (SUBJECT)])')
                if status != 'OK':
                    continue
                raw_msg = email_module.message_from_bytes(hdr[0][1])
                raw_subject = raw_msg['Subject'] or ''
                decoded_parts = email_module.header.decode_header(raw_subject)
                decoded_subject = ''
                for part, charset in decoded_parts:
                    if isinstance(part, bytes):
                        decoded_subject += part.decode(charset or 'utf-8', errors='replace')
                    else:
                        decoded_subject += part
                if subject in decoded_subject:
                    server.store(uid, '+FLAGS', '\\Deleted')
            server.expunge()
    except Exception:
        pass
    server.logout()


def build_msg(sender, to_list, cc_list, subject, body, body_type='plain'):
    msg = MIMEText(body, body_type, 'utf-8')
    msg['Subject'] = Header(subject, 'utf-8')
    msg['From'] = sender
    msg['To'] = ', '.join(to_list)
    if cc_list:
        msg['Cc'] = ', '.join(cc_list)
    return msg

def main():
    cfg = read_config()
    smtp_server = cfg.get('EMAIL_SMTP_SERVER', '')
    port = int(cfg.get('EMAIL_SMTP_PORT', 465))
    use_ssl = cfg.get('EMAIL_USE_SSL', 'true').lower() == 'true'
    sender = cfg.get('EMAIL_ADDRESS', '')
    password = cfg.get('EMAIL_PASSWORD', '')
    default_to = cfg.get('EMAIL_TO', '')
    default_cc = cfg.get('EMAIL_CC', '')

    if not smtp_server or not sender or not password:
        print("错误: 邮箱配置不完整，请在 config.sh 中配置:")
        print("  EMAIL_SMTP_SERVER, EMAIL_ADDRESS, EMAIL_PASSWORD")
        sys.exit(1)

    parser = argparse.ArgumentParser(description='发送阿里企业邮件')
    parser.add_argument('subject', nargs='?', help='邮件主题')
    parser.add_argument('body', nargs='?', help='邮件正文')
    parser.add_argument('recipients', nargs='?', help='收件人')
    parser.add_argument('--cc', help='抄送')
    parser.add_argument('--html', action='store_true', help='HTML 格式')
    parser.add_argument('--url', help='APK 下载链接，自动填充邮件')
    parser.add_argument('--draft', action='store_true', help='保存到草稿箱，不发送')
    parser.add_argument('--yes', action='store_true', help='跳过所有确认步骤')
    parser.add_argument('--type', choices=['android', 'minigame'], default='android', help='项目类型（默认 android）')
    parser.add_argument('--changes', help='变更内容，多行用 | 分隔（提供后跳过交互输入）')
    args = parser.parse_args()

    if args.url:
        # --url 模式：从链接解析信息，填充模板
        project, version, channel, channel_display, proj_type, spm = parse_url(args.url)
        # --type 参数可覆盖自动检测
        if args.type == 'minigame':
            proj_type = 'minigame'
        is_lua = proj_type == 'lua'
        is_minigame = proj_type == 'minigame'
        print(f"\n  项目: {project}")
        print(f"  版本: {version}")
        if spm:
            print(f"  SPM: {spm}")
        if not is_lua:
            print(f"  渠道: {channel}")
        print(f"  链接: {args.url}")
        correct = safe_input("\n信息正确? (Y/n): ").strip() if not args.yes else 'y'
        if correct and correct.lower() not in ('y', 'yes', ''):
            project = safe_input("项目名: ").strip() or project
            version = safe_input("版本号: ").strip() or version
            if not is_lua:
                channel = safe_input("渠道: ").strip() or channel

        if args.changes:
            changes = [c.strip() for c in args.changes.split('|') if c.strip()]
        else:
            print(f"{'更新内容' if is_lua else '变更内容'}（空行结束）:")
            changes = []
            while True:
                line = safe_input("  ").strip()
                if not line:
                    break
                changes.append(line)

        if is_lua:
            # Lua 项目模板
            subject = f"【APP测试】{project}{version}测试通过"
            if changes:
                changes_html = "<br>" + "<br>".join(
                    f"&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;{i+1}.{line}" for i, line in enumerate(changes)
                ) + "<br>"
            else:
                changes_html = "<br>"
            body = f"""各位好：<br>
&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;1.{project}<br>
&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;2.版本号：{version}<br>
&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;3.更新内容：{changes_html}
&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;4.地址：<a href="{args.url}">{args.url}</a><br>
&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;测试通过"""
            # 终端显示纯文本
            plain_body = f"各位好：\n     1.{project}\n     2.版本号：{version}\n     3.更新内容："
            for i, line in enumerate(changes):
                plain_body += f"\n                     {i+1}.{line}"
            plain_body += f"\n     4.地址：{args.url}\n     测试通过"
        elif is_minigame:
            # 小游戏项目模板
            subject = f"【Mini】{project}-{channel_display}渠道提审"
            if changes:
                changes_html = "<br>" + "<br>".join(
                    f"&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;{i+1}.{line}" for i, line in enumerate(changes)
                ) + "<br>"
            else:
                changes_html = "<br>"
            body = f"""各位好：<br>
&nbsp;1.{project}{channel_display}包<br>
&nbsp;2.版本号：{version}<br>
&nbsp;3.变更内容：{changes_html}
&nbsp;4.地址：<a href="{args.url}">{args.url}</a><br>
测试通过"""
            # 终端显示纯文本
            plain_body = f"各位好：\n 1.{project}{channel_display}包\n 2.版本号：{version}\n 3.变更内容："
            for i, line in enumerate(changes):
                plain_body += f"\n                       {i+1}.{line}"
            plain_body += f"\n 4.地址：{args.url}\n 测试通过"
        else:
            # Android 项目模板
            subject = f"【APP测试】{project}{channel_display}包{version}"

            # 资源地址（有 SPM 时加前缀）
            spm_prefix = f"(SPM:{spm}):" if spm else ""
            resource_html = f"{spm_prefix}<a href=\"{args.url}\">{args.url}</a><br>"
            resource_plain = f"{spm_prefix}{args.url}"

            if changes:
                changes_html = "<br>" + "<br>".join(
                    f"&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;{i+1}.{line}" for i, line in enumerate(changes)
                ) + "<br>"
            else:
                changes_html = "<br>"
            body = f"""各位好：<br>
&nbsp;1.{project}{channel_display}包<br>
&nbsp;2.版本号：{version}<br>
&nbsp;3.更新内容：{changes_html}
资源地址：{resource_html}测试通过"""
            # 终端显示纯文本
            plain_body = f"各位好：\n 1.{project}{channel_display}包\n 2.版本号：{version}\n 3.更新内容："
            for i, line in enumerate(changes):
                plain_body += f"\n                       {i+1}.{line}"
            plain_body += f"\n资源地址：{resource_plain}\n测试通过"

        recipients = default_to
        cc = default_cc
        print(f"\n{'=' * 45}")
        print(f"  标题: {subject}")
        print(f"  收件人: {recipients}")
        if cc:
            print(f"  抄送: {cc}")
        print(f"{'=' * 45}")
        for _line in plain_body.strip().split('\n'):
            print(f"  {_line}")
        print(f"{'=' * 45}")

        confirm = safe_input("\n发送? (Y/n): ").strip() if not args.yes else 'y'
        if confirm and confirm.lower() not in ('y', 'yes', ''):
            print("已取消")
            sys.exit(0)

        to_list = [r.strip() for r in recipients.split(',') if r.strip()]
        cc_list = [r.strip() for r in cc.split(',') if r.strip()] if cc else []
    else:
        subject = args.subject
        body = args.body
        recipients = args.recipients or default_to
        cc = args.cc or default_cc
        if not body:
            body = sys.stdin.read()
        if not body:
            print("错误: 未提供邮件正文")
            sys.exit(1)
        if not recipients:
            print("错误: 未指定收件人")
            sys.exit(1)
        to_list = [r.strip() for r in recipients.split(',') if r.strip()]
        cc_list = [r.strip() for r in cc.split(',') if r.strip()] if cc else []

    body_type = 'html' if (args.html or args.url) else 'plain'
    if args.draft:
        try:
            if args.url:
                folder = save_or_update_draft(sender, password, to_list, cc_list, subject, body, body_type, args.url, spm)
                if folder:
                    print(f"[OK] 草稿箱处理完成: {subject}")
                else:
                    print(f"[X] 保存到草稿箱失败，请检查 IMAP 配置")
                    sys.exit(1)
            else:
                folder = save_draft(sender, password, to_list, cc_list, subject, body, body_type)
                if folder:
                    print(f"[OK] 已保存到草稿箱: {subject}")
                else:
                    print(f"[X] 保存到草稿箱失败，请检查 IMAP 配置")
                    sys.exit(1)
        except Exception as e:
            print(f"[X] 保存失败: {e}")
            sys.exit(1)
    else:
        try:
            send_email(smtp_server, port, use_ssl, sender, password, to_list, cc_list, subject, body, body_type)
            print(f"[OK] 邮件已发送: {subject}")
        except Exception as e:
            print(f"[X] 发送失败: {e}")
            sys.exit(1)

if __name__ == '__main__':
    main()
