#!/usr/bin/env python3
# ==========================================
# xray-api.py
# MODULE: PYTHON API BACKEND (MULTI-NODE SUPPORT)
# ==========================================

from flask import Flask, request, jsonify, has_request_context
import json, os, re, subprocess, uuid, datetime, base64, random, string
import urllib.request

app = Flask(__name__)

API_KEY_FILE = '/usr/local/etc/xray/api_key.conf'
API_AUTH_FILE = '/usr/local/etc/xray/api_auth.conf'
XRAY_CONF = '/usr/local/etc/xray/config.json'
EXP_FILE = '/usr/local/etc/xray/expiry.txt'
LIMIT_FILE = '/usr/local/etc/xray/limit.txt'
LOCKED_FILE = '/usr/local/etc/xray/locked.json'
ENV_FILE = '/usr/local/etc/srpcom/env.conf'
BOT_CONF = '/usr/local/etc/xray/bot_setting.conf'
LICENSE_FILE = '/usr/local/etc/srpcom/license.info'

SSH_EXP = '/usr/local/etc/srpcom/ssh_expiry.txt'
SSH_LIMIT = '/usr/local/etc/srpcom/ssh_limit.txt'
L2TP_EXP = '/usr/local/etc/srpcom/l2tp_expiry.txt'
CHAP_SECRETS = '/etc/ppp/chap-secrets'

def get_env(key):
    try:
        with open(ENV_FILE, 'r') as f:
            for line in f:
                if line.startswith(f"{key}="):
                    return line.split('=', 1)[1].strip().strip('"').strip("'")
    except: return "UNKNOWN"
    return "UNKNOWN"

DOMAIN = get_env("DOMAIN")
IP_ADD = get_env("IP_ADD")

def get_ssh_port():
    try:
        with open('/etc/ssh/sshd_config', 'r') as f:
            for line in f:
                m = re.match(r'^\s*Port\s+(\d+)', line, re.IGNORECASE)
                if m:
                    return m.group(1)
    except Exception:
        pass
    return "18782"

def get_cf_env():
    cf_dom = get_env("CF_DOMAIN")
    cf_bug = get_env("CF_BUG")
    if cf_dom == "UNKNOWN" or not cf_dom:
        cf_dom = ""
    if cf_bug == "UNKNOWN" or not cf_bug:
        cf_bug = "static.wetvinfo.com"
    return cf_dom, cf_bug

def get_cf_quota_gb():
    raw = get_env("CF_QUOTA_GB")
    try:
        val = int(raw)
        return max(0, val)
    except:
        return 100

def format_cf_xray_block(protocol, user, uid, is_tg=False, include_ws=True):
    cf_domain, cf_bug = get_cf_env()
    if not cf_domain:
        return ""
    links = []
    if include_ws:
        if protocol == 'vmess':
            d_ws = {"v":"2","ps":f"{user}_cf_ws","add":cf_domain,"port":"443","id":uid,"aid":"0","net":"ws","type":"none","host":cf_domain,"path":"/vmessws","tls":"tls","sni":cf_domain}
            b_ws = {"v":"2","ps":f"{user}_cf_bug","add":cf_bug,"port":"443","id":uid,"aid":"0","net":"ws","type":"none","host":cf_domain,"path":"/vmessws","tls":"tls","sni":cf_domain}
            l_ws_d = "vmess://" + base64.b64encode(json.dumps(d_ws, separators=(',', ':')).encode()).decode()
            l_ws_b = "vmess://" + base64.b64encode(json.dumps(b_ws, separators=(',', ':')).encode()).decode()
        elif protocol == 'vless':
            l_ws_d = f"vless://{uid}@{cf_domain}:443?path=/vlessws&security=tls&encryption=none&host={cf_domain}&type=ws&sni={cf_domain}#{user}_cf_ws"
            l_ws_b = f"vless://{uid}@{cf_bug}:443?path=/vlessws&security=tls&encryption=none&host={cf_domain}&type=ws&sni={cf_domain}#{user}_cf_bug"
        else:
            l_ws_d = f"trojan://{uid}@{cf_domain}:443?path=/trojanws&security=tls&host={cf_domain}&type=ws&sni={cf_domain}#{user}_cf_ws"
            l_ws_b = f"trojan://{uid}@{cf_bug}:443?path=/trojanws&security=tls&host={cf_domain}&type=ws&sni={cf_domain}#{user}_cf_bug"
        links.append(("LINK WS CF", l_ws_d))
        links.append(("LINK WS CF BUG", l_ws_b))

    if protocol == 'vmess':
        d_gr = {"v":"2","ps":f"{user}_cf_grpc","add":cf_domain,"port":"443","id":uid,"aid":"0","net":"grpc","type":"none","host":cf_domain,"path":"vmessgrpc","tls":"tls","sni":cf_domain}
        b_gr = {"v":"2","ps":f"{user}_cf_grpc_bug","add":cf_bug,"port":"443","id":uid,"aid":"0","net":"grpc","type":"none","host":cf_domain,"path":"vmessgrpc","tls":"tls","sni":cf_domain}
        l_gr_d = "vmess://" + base64.b64encode(json.dumps(d_gr, separators=(',', ':')).encode()).decode()
        l_gr_b = "vmess://" + base64.b64encode(json.dumps(b_gr, separators=(',', ':')).encode()).decode()
    elif protocol == 'vless':
        l_gr_d = f"vless://{uid}@{cf_domain}:443?mode=gun&security=tls&encryption=none&host={cf_domain}&type=grpc&serviceName=vlessgrpc&sni={cf_domain}#{user}_cf_grpc"
        l_gr_b = f"vless://{uid}@{cf_bug}:443?mode=gun&security=tls&encryption=none&host={cf_domain}&type=grpc&serviceName=vlessgrpc&sni={cf_domain}#{user}_cf_grpc_bug"
    else:
        l_gr_d = f"trojan://{uid}@{cf_domain}:443?mode=gun&security=tls&host={cf_domain}&type=grpc&serviceName=trojangrpc&sni={cf_domain}#{user}_cf_grpc"
        l_gr_b = f"trojan://{uid}@{cf_bug}:443?mode=gun&security=tls&host={cf_domain}&type=grpc&serviceName=trojangrpc&sni={cf_domain}#{user}_cf_grpc_bug"
    links.append(("LINK GRPC CF", l_gr_d))
    links.append(("LINK GRPC CF BUG", l_gr_b))

    if is_tg:
        body = "\n".join([f"{lbl} : `{val}`" for lbl, val in links])
        return f"\n━━━━━━━━━━━━━━━━━━━━\n☁️ CLOUDFRONT : `{cf_domain}`\n🐞 Bug CF : `{cf_bug}`\n{body}"
    else:
        body = "\n".join([f"{lbl} : {val}" for lbl, val in links])
        return f"\n━━━━━━━━━━━━━━━━━━━━\nCLOUDFRONT : {cf_domain} (Bug: {cf_bug})\n{body}"

def format_cf_ssh_block(is_tg=False):
    cf_domain, cf_bug = get_cf_env()
    if not cf_domain:
        return ""
    payload = f"GET /sshws HTTP/1.1[crlf]Host: {cf_domain}[crlf]Upgrade: websocket[crlf]Connection: Upgrade[crlf]User-Agent: [ua][crlf][crlf]"
    if is_tg:
        return f"\n━━━━━━━━━━━━━━━━━━━━\n☁️ Domain CloudFront: `{cf_domain}` (Bug: `{cf_bug}`)\nPayload SSH WS CF: `{payload}`"
    return f"\n━━━━━━━━━━━━━━━━━━━━\nDomain CloudFront: {cf_domain} (Bug: {cf_bug})\nPayload SSH WS CF: {payload}"

def get_api_key():
    try:
        with open(API_KEY_FILE, 'r') as f: return f.read().strip()
    except: return "DEFAULT_KEY"

def is_license_active():
    try:
        if os.path.exists(LICENSE_FILE):
            with open(LICENSE_FILE, 'r') as f:
                content = f.read()
                if 'STATUS="EXPIRED"' in content:
                    return False
    except:
        pass
    return True

# ==========================================
# GERBANG KEAMANAN UTAMA (GLOBAL AUTH)
# ==========================================
@app.before_request
def enforce_security():
    if request.method == 'OPTIONS':
        return '', 204
        
    if not request.path.startswith('/srpcom/'):
        return
        
    auth_status = "OFF"
    try:
        if os.path.exists(API_AUTH_FILE):
            with open(API_AUTH_FILE, 'r') as f:
                auth_status = f.read().strip()
    except:
        pass
        
    if auth_status == "OFF":
        return jsonify({"stdout": "❌ AKSES DITOLAK: Fitur API Website sedang di-OFF-kan dari Terminal VPS. Akses Web Panel & Remote API diblokir."}), 403
        
    if request.headers.get('x-api-key') != get_api_key():
        return jsonify({"stdout": "❌ Unauthorized: API Key tidak valid atau kosong."}), 401
        
    if request.method in ['POST', 'DELETE']:
        mutating_paths = ['/add-', '/del-', '/renew-', '/trial-', '/lock-', '/change-uuid']
        if any(p in request.path for p in mutating_paths):
            if not is_license_active():
                return jsonify({"stdout": "❌ AKSES DITOLAK: Masa aktif Lisensi Autoscript untuk Node Server ini telah habis. Eksekusi dibatalkan."}), 403

def load_json(p):
    if not os.path.exists(p): return {}
    with open(p, 'r') as f: return json.load(f)

def save_json(p, d):
    with open(p, 'w') as f: json.dump(d, f, indent=2)

import threading

_xray_restart_timer = None
_l2tp_restart_timer = None
_restart_lock = threading.Lock()

def restart_xray():
    global _xray_restart_timer
    def run():
        subprocess.run(['systemctl', 'restart', 'xray'])
    # Delay restart slightly so the HTTP API response finishes returning before active VPN tunnels drop.
    with _restart_lock:
        if _xray_restart_timer is not None:
            _xray_restart_timer.cancel()
        _xray_restart_timer = threading.Timer(2.5, run)
        _xray_restart_timer.start()

def restart_l2tp():
    global _l2tp_restart_timer
    def run():
        subprocess.run(['systemctl', 'restart', 'ipsec', 'xl2tpd'])
    with _restart_lock:
        if _l2tp_restart_timer is not None:
            _l2tp_restart_timer.cancel()
        _l2tp_restart_timer = threading.Timer(2.5, run)
        _l2tp_restart_timer.start()

def sync_to_db():
    def run():
        try: subprocess.run(['/usr/local/bin/srpcom/db_helper.sh', 'db_import_from_txt'], capture_output=True)
        except: pass
    threading.Thread(target=run).start()

def export_db_to_txt():
    def run():
        subprocess.run(['/usr/local/bin/srpcom/db_helper.sh', 'db_export_to_txt'])
    threading.Thread(target=run).start()

@app.after_request
def after_request_callback(response):
    response.headers.add('Access-Control-Allow-Origin', '*')
    response.headers.add('Access-Control-Allow-Headers', 'Content-Type,x-api-key')
    response.headers.add('Access-Control-Allow-Methods', 'GET,POST,PUT,DELETE,OPTIONS')
    if request.path.startswith('/srpcom/') and request.method == 'POST':
        sync_to_db()
    return response

def send_telegram(text):
    final_text = text
    if has_request_context():
        try:
            req_data = request.get_json(silent=True) or {}
            src = str(req_data.get('source') or '').replace('`', "'").strip()[:80]
            req_by = str(req_data.get('requested_by') or req_data.get('user_info') or req_data.get('customer') or '').replace('`', "'").strip()[:120]
            extra_lines = []
            if src:
                extra_lines.append(f"📡 Sumber : `{src}`")
            if req_by:
                extra_lines.append(f"👤 Pembuat : `{req_by}`")
            if extra_lines:
                final_text = f"{text}\n━━━━━━━━━━━━━━━━━━━━\n" + "\n".join(extra_lines)
        except Exception:
            pass

    def _send():
        try:
            bot_token, notif_chat_id, autosend = "", "", "OFF"
            
            if os.path.exists('/usr/local/etc/xray/bot_notif.conf'):
                with open('/usr/local/etc/xray/bot_notif.conf', 'r') as f:
                    for line in f:
                        line = line.strip()
                        if line.startswith('NOTIF_BOT_TOKEN='): bot_token = line.split('=', 1)[1].strip('"').strip("'")
                        elif line.startswith('NOTIF_CHAT_ID='): notif_chat_id = line.split('=', 1)[1].strip('"').strip("'")
            
            if os.path.exists(BOT_CONF):
                with open(BOT_CONF, 'r') as f:
                    for line in f:
                        line = line.strip()
                        if line.startswith('AUTOSEND_STATUS='): autosend = line.split('=', 1)[1].strip('"').strip("'")

            if autosend == "ON" and bot_token and notif_chat_id:
                url = f"https://api.telegram.org/bot{bot_token}/sendMessage"
                payload = {"chat_id": notif_chat_id, "text": final_text, "parse_mode": "Markdown"}
                req = urllib.request.Request(url, data=json.dumps(payload).encode('utf-8'), headers={'Content-Type': 'application/json'})
                try:
                    urllib.request.urlopen(req, timeout=5)
                except Exception:
                    # Fallback plain text jika parse_mode Markdown gagal
                    plain_payload = {"chat_id": notif_chat_id, "text": final_text.replace('`', '')}
                    req_fb = urllib.request.Request(url, data=json.dumps(plain_payload).encode('utf-8'), headers={'Content-Type': 'application/json'})
                    urllib.request.urlopen(req_fb, timeout=5)
        except: pass
    threading.Thread(target=_send, daemon=True).start()

def remove_from_txt(filepath, user):
    if not os.path.exists(filepath): return
    with open(filepath, "r") as f: lines = f.readlines()
    with open(filepath, "w") as f:
        for line in lines:
            if not line.startswith(user + " "): f.write(line)

# ==========================================
# REMOTE NODE FEATURES (MONITOR, LIST, BACKUP)
# ==========================================
@app.route('/srpcom/list-accounts/<protocol>', methods=['GET'])
def list_accounts(protocol):
    raw_results = []
    
    def parse_expiry(exp_str):
        if not exp_str or exp_str.lower() in ["lifetime", "no exp", "lifetime / no exp"]:
            return "Lifetime", "bg-blue-500/10 text-blue-400 border border-blue-500/20", "bg-blue-500 shadow-[0_0_8px_rgba(59,130,246,0.8)]"
            
        try:
            exp_dt = datetime.datetime.strptime(exp_str, "%Y-%m-%d %H:%M:%S")
        except:
            try:
                exp_dt = datetime.datetime.strptime(exp_str, "%Y-%m-%d")
                exp_dt = exp_dt.replace(hour=23, minute=59, second=59)
            except:
                return exp_str, "bg-slate-500/10 text-slate-400 border border-slate-500/20", "bg-slate-500"
                
        now = datetime.datetime.now()
        diff = exp_dt - now
        
        formatted_date = exp_dt.strftime("%Y-%m-%d %H:%M:%S")
        
        if diff.total_seconds() < 0:
            return f"{formatted_date} (Expired)", "bg-red-500/10 text-red-400 border border-red-500/20", "bg-red-500"
        elif diff.days < 3:
            hours = int(diff.total_seconds() / 3600)
            if hours < 24:
                return f"{formatted_date} ({hours} Jam lagi)", "bg-amber-500/10 text-amber-400 border border-amber-500/20 font-bold", "bg-amber-500 shadow-[0_0_8px_rgba(245,158,11,0.8)] animate-pulse"
            else:
                return f"{formatted_date} ({diff.days} Hari lagi)", "bg-amber-500/10 text-amber-400 border border-amber-500/20 font-bold", "bg-amber-500 shadow-[0_0_8px_rgba(245,158,11,0.8)] animate-pulse"
        else:
            return f"{formatted_date} ({diff.days} Hari)", "bg-emerald-500/10 text-emerald-400 border border-emerald-500/20", "bg-emerald-500 shadow-[0_0_8px_rgba(16,185,129,0.8)] animate-pulse"

    if protocol in ['vmess', 'vless', 'trojan']:
        cfg = load_json(XRAY_CONF)
        target_users = []
        for ib in cfg.get('inbounds', []):
            if ib.get('protocol') == protocol and ib.get('port', 0) < 10010:
                for c in ib['settings'].get('clients', []):
                    email = c.get('email')
                    if email and email not in target_users:
                        target_users.append(email)
        exp_data = {}
        if os.path.exists(EXP_FILE):
            with open(EXP_FILE, 'r') as f:
                for line in f:
                    p = line.strip().split()
                    if len(p) >= 3:
                        exp_data[p[0]] = f"{p[1]} {p[2]}"
                    elif len(p) == 2:
                        exp_data[p[0]] = p[1]
        for u in target_users:
            exp = exp_data.get(u, "Lifetime")
            raw_results.append((u, exp, protocol))

    elif protocol in ['vmesscf', 'vlesscf', 'trojancf']:
        base_prot = protocol.replace('cf', '')
        cfg = load_json(XRAY_CONF)
        target_users = []
        for ib in cfg.get('inbounds', []):
            if ib.get('protocol') == base_prot and ib.get('port', 0) >= 10010:
                for c in ib['settings'].get('clients', []):
                    email = c.get('email')
                    if email and email not in target_users:
                        target_users.append(email)
        exp_data = {}
        if os.path.exists(EXP_FILE):
            with open(EXP_FILE, 'r') as f:
                for line in f:
                    p = line.strip().split()
                    if len(p) >= 3:
                        exp_data[p[0]] = f"{p[1]} {p[2]}"
                    elif len(p) == 2:
                        exp_data[p[0]] = p[1]
        for u in target_users:
            exp = exp_data.get(u, "Lifetime")
            raw_results.append((u, exp, protocol))
            
    elif protocol == 'ssh' and os.path.exists(SSH_EXP):
        seen_ssh = set()
        with open(SSH_EXP, 'r') as f:
            for line in f:
                p = line.strip().split()
                if p and p[0] not in seen_ssh:
                    seen_ssh.add(p[0])
                    if len(p) >= 4:
                        raw_results.append((p[0], f"{p[2]} {p[3]}", "ssh"))
                    elif len(p) >= 3:
                        raw_results.append((p[0], p[2], "ssh"))
                    
    elif protocol == 'l2tp' and os.path.exists(L2TP_EXP):
        seen_l2tp = set()
        with open(L2TP_EXP, 'r') as f:
            for line in f:
                p = line.strip().split()
                if p and p[0] not in seen_l2tp:
                    seen_l2tp.add(p[0])
                    if len(p) >= 4:
                        raw_results.append((p[0], f"{p[2]} {p[3]}", "l2tp"))
                    elif len(p) >= 3:
                        raw_results.append((p[0], p[2], "l2tp"))

    if not raw_results:
        msg = f"❌ Belum ada akun aktif untuk protokol {protocol.upper()}."
        return jsonify({"stdout": f"<div class=\"font-sans p-4 bg-red-500/10 text-red-400 border border-red-500/20 rounded-xl mt-2\"><i class=\"fas fa-exclamation-circle mr-2\"></i>Belum ada akun aktif untuk protokol {protocol.upper()}.</div>", "stdout_tg": msg})
        
    cards_html = []
    tg_lines = []
    tg_lines.append(f"📋 *LIST ACCOUNT {protocol.upper()}*")
    tg_lines.append("━━━━━━━━━━━━━━━━━━━━")
    
    api_ep = protocol if protocol in ['vmesscf', 'vlesscf', 'trojancf'] else (protocol + 'ws' if protocol in ['vmess', 'vless', 'trojan'] else protocol)
    
    for u, exp_str, prot in sorted(raw_results, key=lambda x: x[0].lower()):
        exp_text, badge_class, bullet_class = parse_expiry(exp_str)
        item_html = (
            f'<div class="flex flex-col sm:flex-row sm:items-center justify-between p-3.5 bg-slate-800/40 hover:bg-slate-800/80 border border-slate-700/50 hover:border-blue-500/40 rounded-xl transition duration-200 gap-3">'
            f'  <div class="flex items-center gap-3">'
            f'    <div class="w-2.5 h-2.5 rounded-full {bullet_class}"></div>'
            f'    <span onclick="checkAccountDetail(\'{u}\', \'{prot}\')" class="text-sm font-semibold text-blue-400 hover:text-blue-300 underline cursor-pointer transition duration-150">{u}</span>'
            f'  </div>'
            f'  <div class="flex items-center justify-between sm:justify-end gap-3 w-full sm:w-auto">'
            f'    <span class="text-[11px] px-2.5 py-1 rounded-full {badge_class} font-mono">{exp_text}</span>'
            f'  </div>'
            f'</div>'
        )
        cards_html.append(item_html)
        
        # Add to Telegram list (using backticks so username is tap-to-copy)
        tg_lines.append(f"• `{u}` (Exp: {exp_text})")
        
    if protocol in ['vmess', 'vless', 'trojan', 'vmesscf', 'vlesscf', 'trojancf']:
        icon_class = "fa-bolt text-yellow-400 bg-yellow-500/10 border border-yellow-500/20"
    elif protocol == 'ssh':
        icon_class = "fa-shield-alt text-green-400 bg-green-500/10 border border-green-500/20"
    else:
        icon_class = "fa-network-wired text-purple-400 bg-purple-500/10 border border-purple-500/20"
        
    wrapper_html = (
        f'<div class="font-sans text-slate-200 w-full mt-2 select-text">'
        f'  <div class="flex items-center gap-3 mb-5 bg-gradient-to-r from-slate-800 to-slate-850 p-4 rounded-xl border border-slate-700 shadow-lg">'
        f'    <div class="w-10 h-10 rounded-xl {icon_class.split()[2]} flex items-center justify-center text-lg shrink-0">'
        f'      <i class="fas {icon_class.split()[0]} {icon_class.split()[1]}"></i>'
        f'    </div>'
        f'    <div>'
        f'      <h4 class="text-sm font-bold text-white uppercase tracking-wider">Daftar Akun {protocol.upper()}</h4>'
        f'      <p class="text-[11px] text-slate-400">Total: <span class="text-blue-400 font-bold font-mono">{len(raw_results)}</span> akun aktif di server</p>'
        f'    </div>'
        f'  </div>'
        f'  <div class="flex flex-col gap-2.5">'
        f'    {"".join(cards_html)}'
        f'  </div>'
        f'  <div class="mt-5 flex items-center gap-2 bg-blue-500/10 p-3 rounded-lg border border-blue-500/20 text-xs text-blue-300">'
        f'    <i class="fas fa-info-circle"></i>'
        f'    <span>Klik pada nama akun untuk menampilkan konfigurasi lengkap secara instan.</span>'
        f'  </div>'
        f'</div>'
    )
    
    stdout_tg = "\n".join(tg_lines)
    return jsonify({"stdout": wrapper_html, "stdout_tg": stdout_tg})

@app.route('/srpcom/monitor-xray', methods=['GET'])
def monitor_xray():
    try:
        ip_data = {}
        if os.path.exists('/var/log/xray/access.log'):
            try:
                import datetime
                threshold = (datetime.datetime.now() - datetime.timedelta(minutes=5)).strftime("%Y/%m/%d %H:%M:%S")
                out = subprocess.run(['tail', '-n', '50000', '/var/log/xray/access.log'], capture_output=True, text=True)
                for line in out.stdout.splitlines():
                    if 'accepted' in line and 'email:' in line:
                        parts = line.split()
                        if len(parts) < 3:
                            continue
                        log_time = f"{parts[0]} {parts[1].split('.')[0]}"
                        if log_time < threshold:
                            continue
                        user = ""
                        ip = ""
                        for idx, token in enumerate(parts):
                            if token == 'from' and idx + 1 < len(parts):
                                raw = parts[idx + 1].replace('tcp:', '').replace('udp:', '')
                                ip = raw.split(':')[0]
                            elif token == 'email:' and idx + 1 < len(parts):
                                user = parts[idx + 1]
                        if user and ip and ip != '127.0.0.1':
                            ip_parts = ip.split('.')
                            if len(ip_parts) == 4:
                                subnet = f"{ip_parts[0]}.{ip_parts[1]}.{ip_parts[2]}"
                                if user not in ip_data: ip_data[user] = set()
                                ip_data[user].add(subnet)
            except: pass

        stats = {}
        try:
            out = subprocess.run(['/usr/local/bin/xray', 'api', 'statsquery', '--server=127.0.0.1:10085'], capture_output=True, text=True)
            for item in json.loads(out.stdout).get('stat', []):
                np = item['name'].split('>>>')
                if len(np) >= 4 and np[0] == 'user':
                    user, t_type = np[1], np[3]
                    if user not in stats: stats[user] = {'downlink': 0, 'uplink': 0}
                    stats[user][t_type] = item.get('value', 0)
        except: pass

        limits = {}
        if os.path.exists(LIMIT_FILE):
            with open(LIMIT_FILE, 'r') as f:
                for line in f:
                    p = line.strip().split()
                    if len(p) >= 3: limits[p[0]] = {'ip': int(p[1]), 'quota': int(p[2])}

        locked_set = set()
        if os.path.exists(LOCKED_FILE):
            try:
                with open(LOCKED_FILE, 'r') as f:
                    locked_data = json.load(f)
                    locked_set = set(locked_data.keys())
            except: pass

        all_users = set(list(stats.keys()) + list(ip_data.keys()))
        all_users = {u for u in all_users if u not in locked_set}
        if not all_users: return jsonify({"stdout": "Belum ada data pemakaian Xray."})

        res = "📈 *XRAY MONITORING*\n━━━━━━━━━━━━━━━━━━━━\n"
        for u in sorted(all_users):
            active_ips = len(ip_data.get(u, set()))
            lim_ip = limits.get(u, {}).get('ip', 0)
            lim_ip_str = str(lim_ip) if lim_ip > 0 else 'Unli'
            
            tot_gb = ((stats.get(u, {}).get('downlink', 0) + stats.get(u, {}).get('uplink', 0)) / 1048576) / 1024
            lim_q = limits.get(u, {}).get('quota', 0)
            lim_q_str = f"{lim_q} GB" if lim_q > 0 else 'Unli'
            
            res += f"👤 *{u}*\n├ IP Aktif : {active_ips} / {lim_ip_str}\n└ Kuota : {tot_gb:.2f} GB / {lim_q_str}\n\n"
        return jsonify({"stdout": res})
    except Exception as e: return jsonify({"stdout": f"Error: {e}"})

@app.route('/srpcom/monitor-ssh', methods=['GET'])
def monitor_ssh():
    try:
        res = "💻 *SSH MONITORING*\n━━━━━━━━━━━━━━━━━━━━\n"
        out = subprocess.run('netstat -tnpa', shell=True, capture_output=True, text=True)
        active_users = []
        for line in out.stdout.splitlines():
            if 'ESTABLISHED' in line and ('dropbear' in line or 'sshd' in line):
                parts = line.split()
                if len(parts) >= 7:
                    pid = parts[6].split('/')[0]
                    ip = parts[4].split(':')[0]
                    try:
                        u_out = subprocess.run(['ps', '-o', 'user=', '-p', pid], capture_output=True, text=True)
                        user = u_out.stdout.strip()
                        if user and user != 'root': active_users.append(f"👤 `{user}` | 🌐 {ip}")
                    except: pass
        if not active_users: return jsonify({"stdout": res + "Belum ada user aktif."})
        return jsonify({"stdout": res + "\n".join(active_users)})
    except Exception as e: return jsonify({"stdout": f"Error: {e}"})

@app.route('/srpcom/log-<logtype>', methods=['GET'])
def read_logs(logtype):
    try:
        out = ""
        lines = "50"
        if logtype == 'xray-access':
            out = subprocess.run(['tail', '-n', lines, '/var/log/xray/access.log'], capture_output=True, text=True).stdout
        elif logtype == 'xray-error':
            out = subprocess.run(['tail', '-n', lines, '/var/log/xray/error.log'], capture_output=True, text=True).stdout
        elif logtype == 'l2tp':
            out = subprocess.run(['journalctl', '-u', 'xl2tpd', '-u', 'ipsec', '-n', lines, '--no-pager'], capture_output=True, text=True).stdout
        elif logtype == 'openvpn':
            out = subprocess.run(['journalctl', '-u', 'openvpn-server@server-udp', '-u', 'openvpn-server@server-tcp', '-n', lines, '--no-pager'], capture_output=True, text=True).stdout
        elif logtype == 'caddy':
            out = subprocess.run(['journalctl', '-u', 'caddy', '-n', lines, '--no-pager'], capture_output=True, text=True).stdout
        
        if not out.strip():
            out = "Tidak ada log / file kosong."
        
        return jsonify({"stdout": f"📄 LIVE LOG: {logtype.upper()}\n━━━━━━━━━━━━━━━━━━━━\n{out.strip()}"})
    except Exception as e:
        return jsonify({"stdout": f"Error: {e}"})

@app.route('/srpcom/locked-users', methods=['GET'])
def get_locked_users():
    try:
        import sqlite3
        conn = sqlite3.connect('/var/lib/srpcom/srpcom.db')
        conn.row_factory = sqlite3.Row
        cur = conn.cursor()
        
        # Xray Locked
        cur.execute("SELECT username, reason, locked_at FROM lock_history WHERE username IN (SELECT username FROM accounts WHERE status='LOCKED' AND protocol != 'ssh')")
        xray_rows = cur.fetchall()
        locked_xray = {r['username']: {'user': r['username'], 'reason': r['reason'], 'locked_at': r['locked_at']} for r in xray_rows}
        
        # SSH Locked
        cur.execute("SELECT username FROM accounts WHERE status='LOCKED' AND protocol = 'ssh'")
        ssh_rows = cur.fetchall()
        locked_ssh = [r['username'] for r in ssh_rows]
        
        conn.close()

        # Gabungkan dari LOCKED_FILE jika ada
        if os.path.exists(LOCKED_FILE):
            try:
                with open(LOCKED_FILE, 'r') as f:
                    lj = json.load(f)
                    for u, d in lj.items():
                        if u != 'dummy' and u not in locked_xray and isinstance(d, dict):
                            locked_xray[u] = {
                                'user': u,
                                'reason': d.get('reason', 'Manual Lock via Bot Admin'),
                                'locked_at': d.get('locked_at', '-')
                            }
            except: pass

        res = "🔒 *DAFTAR AKUN TERKUNCI (LOCKED)*\n━━━━━━━━━━━━━━━━━━━━\n"
        res += "*[ XRAY LOCKED ]*\n"
        if not locked_xray:
            res += "Tidak ada akun Xray ter-lock.\n"
        else:
            for u, d in locked_xray.items():
                res += f"👤 `{u}`\n├ Alasan: {d.get('reason', '-')}\n└ Waktu: {d.get('locked_at', '-')}\n"
        
        res += "\n*[ SSH LOCKED ]*\n"
        if not locked_ssh:
            res += "Tidak ada akun SSH ter-lock.\n"
        else:
            for u in locked_ssh:
                res += f"👤 `{u}` (Status: LOCKED)\n"

        return jsonify({"status": "success", "locked_xray": locked_xray, "locked_ssh": locked_ssh, "stdout": res})
    except Exception as e:
        return jsonify({"status": "error", "message": str(e), "stdout": f"Error: {e}"})

@app.route('/srpcom/unlock-user', methods=['POST'])
@app.route('/srpcom/unlock-xray', methods=['POST', 'GET'])
@app.route('/srpcom/unlock-ssh', methods=['POST', 'GET'])
def unlock_user_api():
    try:
        data = request.json or {}
        user = data.get('username') or data.get('user')
        if not user and request.args:
            user = request.args.get('username') or request.args.get('user')

        if not user:
            return jsonify({"status": "error", "message": "Username required"})

        client_data = None
        protocol = None

        # 1. Coba ambil dari SQLite Database
        conn = None
        cur = None
        if os.path.exists('/var/lib/srpcom/srpcom.db'):
            try:
                import sqlite3
                conn = sqlite3.connect('/var/lib/srpcom/srpcom.db')
                conn.row_factory = sqlite3.Row
                cur = conn.cursor()
                
                cur.execute("SELECT * FROM accounts WHERE username=?", (user,))
                row = cur.fetchone()
                if row:
                    protocol = row['protocol']
                    
                cur.execute("SELECT client_data FROM lock_history WHERE username=?", (user,))
                lh_row = cur.fetchone()
                if lh_row and lh_row['client_data']:
                    try:
                        client_data = json.loads(lh_row['client_data'])
                    except:
                        pass
            except:
                pass

        # 2. Fallback: Coba ambil dari LOCKED_FILE jika client_data belum ada
        if not client_data and os.path.exists(LOCKED_FILE):
            try:
                with open(LOCKED_FILE, 'r') as f:
                    locked_all = json.load(f)
                if user in locked_all and isinstance(locked_all[user], dict):
                    client_data = locked_all[user].get('client_data')
                    if not protocol:
                        protocol = locked_all[user].get('protocol')
            except:
                pass

        # 3. Deteksi protocol jika belum diketahui
        if not protocol:
            if client_data:
                protocol = 'trojan' if 'password' in client_data else 'vmess'
            else:
                chk = subprocess.run(['id', user], capture_output=True, text=True)
                if chk.returncode == 0:
                    protocol = 'ssh'

        unlocked = False
        msg = ""

        if protocol in ['vmess', 'vless', 'trojan']:
            if client_data:
                try:
                    with open(XRAY_CONF, 'r') as f:
                        config = json.load(f)

                    # Normalisasi format client agar sesuai dengan spesifikasi inbound protokol
                    clean_client = dict(client_data)
                    c_secret = clean_client.get('id') or clean_client.get('password')
                    if protocol in ['vmess', 'vless']:
                        clean_client.pop('password', None)
                        clean_client['id'] = c_secret
                        clean_client['email'] = user
                        if protocol == 'vmess':
                            clean_client.setdefault('alterId', 0)
                    elif protocol == 'trojan':
                        clean_client.pop('id', None)
                        clean_client.pop('alterId', None)
                        clean_client['password'] = c_secret
                        clean_client['email'] = user

                    for inb in config.get('inbounds', []):
                        if inb.get('protocol') == protocol:
                            existing_emails = [c.get('email') for c in inb.get('settings', {}).get('clients', [])]
                            if user not in existing_emails:
                                inb['settings']['clients'].append(clean_client)

                    with open(XRAY_CONF, 'w') as f:
                        json.dump(config, f, indent=2)
                    
                    if conn and cur:
                        try:
                            cur.execute("UPDATE accounts SET status='ACTIVE' WHERE username=?", (user,))
                            cur.execute("DELETE FROM lock_history WHERE username=?", (user,))
                            conn.commit()
                        except:
                            pass
                    
                    if os.path.exists(LOCKED_FILE):
                        try:
                            with open(LOCKED_FILE, 'r') as f:
                                lk = json.load(f)
                            if user in lk:
                                del lk[user]
                                save_json(LOCKED_FILE, lk)
                        except:
                            pass

                    restart_xray()
                    unlocked = True
                    msg = f"Akun Xray {user} berhasil di-unlock!"
                except Exception as ex:
                    msg = f"Gagal unlock Xray: {ex}"
            else:
                msg = f"Data client untuk Xray {user} tidak ditemukan dalam riwayat lock."
        elif protocol == 'ssh':
            try:
                subprocess.run(['usermod', '-U', user])
                if conn and cur:
                    try:
                        cur.execute("UPDATE accounts SET status='ACTIVE' WHERE username=?", (user,))
                        conn.commit()
                    except:
                        pass
                unlocked = True
                msg = f"Akun SSH {user} berhasil di-unlock!"
            except Exception as ex:
                msg = f"Gagal unlock SSH: {ex}"
        else:
            msg = f"User {user} tidak ditemukan dalam database atau riwayat lock."

        if conn:
            try: conn.close()
            except: pass

        export_db_to_txt()

        if unlocked:
            return jsonify({"status": "success", "message": msg, "stdout": f"✅ {msg}"})
        else:
            return jsonify({"status": "error", "message": msg or f"User {user} tidak dapat di-unlock."})
    except Exception as e:
        return jsonify({"status": "error", "message": str(e)})

@app.route('/srpcom/sys-resource', methods=['GET'])
def sys_resource():
    try:
        ram = subprocess.run(['free', '-h'], capture_output=True, text=True).stdout
        disk = subprocess.run(['df', '-h', '/'], capture_output=True, text=True).stdout
        cpu = subprocess.run(['top', '-bn1'], capture_output=True, text=True).stdout.split('\n')[:5]
        cpu_str = '\n'.join(cpu)
        res = f"💻 SYSTEM RESOURCES (CPU, RAM, DISK)\n━━━━━━━━━━━━━━━━━━━━\n{cpu_str}\n\n[RAM USAGE]\n{ram}\n[DISK USAGE]\n{disk}"
        
        # Calculate raw metrics
        import shutil
        import time
        
        # Disk usage
        disk_percent = 0
        try:
            total_d, used_d, free_d = shutil.disk_usage('/')
            disk_percent = round((used_d / total_d) * 100, 1) if total_d > 0 else 0
        except:
            pass
            
        # RAM usage using free -m and parsing the 'Mem:' line
        ram_percent = 0
        try:
            free_out = subprocess.run(['free', '-m'], capture_output=True, text=True).stdout
            lines_r = free_out.strip().split('\n')
            for l in lines_r:
                if 'Mem:' in l:
                    parts = l.split()
                    if len(parts) >= 3:
                        total_r = int(parts[1])
                        used_r = int(parts[2])
                        ram_percent = round((used_r / total_r) * 100, 1) if total_r > 0 else 0
                        break
        except:
            pass
            
        # CPU usage using /proc/stat with 0.1s delta
        cpu_percent = 0
        try:
            with open('/proc/stat', 'r') as f:
                line = f.readline()
            parts = list(map(int, line.split()[1:5]))
            total1 = sum(parts)
            idle1 = parts[3]
            time.sleep(0.1)
            with open('/proc/stat', 'r') as f:
                line = f.readline()
            parts = list(map(int, line.split()[1:5]))
            total2 = sum(parts)
            idle2 = parts[3]
            total_diff = total2 - total1
            idle_diff = idle2 - idle1
            if total_diff > 0:
                cpu_percent = round((total_diff - idle_diff) / total_diff * 100, 1)
        except:
            pass
            
        return jsonify({
            "stdout": res.strip(),
            "metrics": {
                "cpu": cpu_percent,
                "ram": ram_percent,
                "disk": disk_percent
            }
        })
    except Exception as e:
        return jsonify({"stdout": f"Error: {e}"})

@app.route('/srpcom/speedtest', methods=['GET'])
def run_speedtest():
    try:
        out = subprocess.run(['speedtest', '--accept-license', '--accept-gdpr'], capture_output=True, text=True, timeout=40).stdout
        res = f"🚀 SPEEDTEST SERVER\n━━━━━━━━━━━━━━━━━━━━\n{out.strip()}"
        return jsonify({"stdout": res})
    except subprocess.TimeoutExpired:
        return jsonify({"stdout": "❌ Speedtest Timeout (> 40s). Coba jalankan ulang atau via CLI."})
    except Exception as e:
        return jsonify({"stdout": f"❌ Error: Speedtest CLI mungkin belum terinstall.\n{e}"})

@app.route('/srpcom/bandwidth', methods=['GET'])
def run_bandwidth():
    try:
        check = subprocess.run(['which', 'vnstat'], capture_output=True, text=True)
        if not check.stdout.strip():
            return jsonify({"stdout": "❌ Error: vnStat belum terpasang di sistem. Jalankan 'apt install vnstat -y' terlebih dahulu."})
        out_summary = subprocess.run(['vnstat'], capture_output=True, text=True).stdout
        out_daily = subprocess.run(['vnstat', '-d'], capture_output=True, text=True).stdout
        
        res = f"📊 BANDWIDTH USAGE (VNSTAT)\n━━━━━━━━━━━━━━━━━━━━\n[ SUMMARY USAGE ]\n{out_summary.strip()}\n\n[ DAILY USAGE ]\n{out_daily.strip()}"
        return jsonify({"stdout": res})
    except Exception as e:
        return jsonify({"stdout": f"❌ Error saat menjalankan vnstat:\n{e}"})

@app.route('/srpcom/sys-backup', methods=['GET'])
def sys_backup():
    # Sync SQLite data ke txt files sebelum di-backup demi kompatibilitas
    subprocess.run(['/usr/local/bin/srpcom/db_helper.sh', 'db_export_to_txt'], capture_output=True)
    
    now_str = datetime.datetime.now().strftime("%Y%m%d_%H%M%S")
    backup_file = f"/tmp/srpcom-backup-{now_str}.tar.gz"
    files = [XRAY_CONF, EXP_FILE, LIMIT_FILE, L2TP_EXP, SSH_EXP, SSH_LIMIT, CHAP_SECRETS, '/var/lib/srpcom/srpcom.db']
    valid = [f for f in files if os.path.exists(f)]
    if valid:
        subprocess.run(['tar', '-czf', backup_file, '-C', '/'] + [f.lstrip('/') for f in valid])
        with open(backup_file, 'rb') as doc:
            encoded = base64.b64encode(doc.read()).decode('utf-8')
        os.remove(backup_file)
        return jsonify({"filename": f"srpcom-backup-{now_str}.tar.gz", "data": encoded})
    return jsonify({"stdout": "Tidak ada data untuk dibackup."})

# ==========================================
# XRAY ENDPOINTS
# ==========================================
def generate_account_detail(protocol, user, uid, exp_date_str, is_trial=False, limit_ip=0, limit_quota=0):
    trial_txt = " TRIAL" if is_trial else ""
    header_txt = "Pembuatan akun trial berhasil" if is_trial else "Pembuatan akun baru berhasil"
    
    lim_ip_str = f"{limit_ip} IP" if limit_ip > 0 else "Unlimited"
    lim_q_str = f"{limit_quota} GB" if limit_quota > 0 else "Unlimited"
    
    if protocol == 'vmess':
        tls_dict = {"v":"2","ps":user,"add":DOMAIN,"port":"443","id":uid,"aid":"0","net":"ws","type":"none","host":DOMAIN,"path":"/vmessws","tls":"tls","sni":DOMAIN}
        none_tls_dict = {"v":"2","ps":user,"add":DOMAIN,"port":"80","id":uid,"aid":"0","net":"ws","type":"none","host":DOMAIN,"path":"/vmessws","tls":"","sni":""}
        link_tls = "vmess://" + base64.b64encode(json.dumps(tls_dict, separators=(',', ':')).encode('utf-8')).decode('utf-8')
        link_none = "vmess://" + base64.b64encode(json.dumps(none_tls_dict, separators=(',', ':')).encode('utf-8')).decode('utf-8')
    elif protocol == 'vless':
        link_tls = f"vless://{uid}@{DOMAIN}:443?path=/vlessws&security=tls&encryption=none&host={DOMAIN}&type=ws&sni={DOMAIN}#{user}"
        link_none = f"vless://{uid}@{DOMAIN}:80?path=/vlessws&security=none&encryption=none&host={DOMAIN}&type=ws#{user}"
    elif protocol == 'trojan':
        link_tls = f"trojan://{uid}@{DOMAIN}:443?path=/trojanws&security=tls&host={DOMAIN}&type=ws&sni={DOMAIN}#{user}"
        link_none = f"trojan://{uid}@{DOMAIN}:80?path=/trojanws&security=none&host={DOMAIN}&type=ws#{user}"

    msg_cli = (
        f"{header_txt}\n\n━━━━━━━━━━━━━━━━━━━━\n❖ XRAY/{protocol.upper()} WS{trial_txt} ❖\n━━━━━━━━━━━━━━━━━━━━\n"
        f"Remarks : {user}\nIP Address : {IP_ADD}\nDomain : {DOMAIN}\n"
        f"Port TLS : 443\nPort NONE-TLS : 80\n{'Password' if protocol == 'trojan' else 'ID'} : {uid}\n"
        f"Network : Websocket\nWebsocket Path : /{protocol}ws\n━━━━━━━━━━━━━━━━━━━━\n"
        f"Limit IP : {lim_ip_str}\nLimit Kuota : {lim_q_str}\n━━━━━━━━━━━━━━━━━━━━\n"
        f"LINK WS TLS : {link_tls}\n━━━━━━━━━━━━━━━━━━━━\n"
        f"LINK WS NONE-TLS : {link_none}\n"
        f"━━━━━━━━━━━━━━━━━━━━\nExpired On : {exp_date_str} WIB"
    )

    msg_tg = (
        f"{header_txt}\n\n━━━━━━━━━━━━━━━━━━━━\n❖ XRAY/{protocol.upper()} WS{trial_txt} ❖\n━━━━━━━━━━━━━━━━━━━━\n"
        f"Remarks : `{user}`\nIP Address : {IP_ADD}\nDomain : {DOMAIN}\n"
        f"Port TLS : 443\nPort NONE-TLS : 80\n{'Password' if protocol == 'trojan' else 'ID'} : `{uid}`\n"
        f"Network : Websocket\nWebsocket Path : /{protocol}ws\n━━━━━━━━━━━━━━━━━━━━\n"
        f"Limit IP : {lim_ip_str}\nLimit Kuota : {lim_q_str}\n━━━━━━━━━━━━━━━━━━━━\n"
        f"LINK WS TLS : `{link_tls}`\n━━━━━━━━━━━━━━━━━━━━\n"
        f"LINK WS NONE-TLS : `{link_none}`\n"
        f"━━━━━━━━━━━━━━━━━━━━\nExpired On : {exp_date_str} WIB"
    )
    return msg_cli, msg_tg

@app.route('/srpcom/add-<protocol>ws', methods=['POST'])
def add_user(protocol):
    data = request.json or {}
    user, exp = data.get('user'), int(data.get('exp', 30))
    limit_ip, limit_quota = int(data.get('limit_ip', 0)), int(data.get('limit_quota', 0))
    if not user: return jsonify({"stdout": "Error: User required"}), 400
    
    original_user = user
    counter = 2
    def is_xray_user(u):
        cfg = load_json(XRAY_CONF)
        for ib in cfg.get('inbounds', []):
            for c in ib.get('settings', {}).get('clients', []):
                if c.get('email') == u: return True
        return False
    
    while is_xray_user(user):
        user = f"{original_user}{counter}"
        counter += 1
        
    uid = str(uuid.uuid4())
    dt = datetime.datetime.now() + datetime.timedelta(days=exp)
    cfg = load_json(XRAY_CONF)
    for ib in cfg.get('inbounds', []):
        if ib.get('protocol') == protocol and ib.get('port', 0) < 10010:
            cls = ib['settings']['clients']
            if protocol == 'trojan': cls.append({'password': uid, 'email': user})
            else:
                c = {'id': uid, 'email': user}
                if protocol == 'vmess': c['alterId'] = 0
                cls.append(c)
    save_json(XRAY_CONF, cfg)
    dt_str = dt.strftime('%Y-%m-%d %H:%M:%S')
    with open(EXP_FILE, 'a') as f: f.write(f"{user} {dt_str}\n")
    with open(LIMIT_FILE, 'a') as f: f.write(f"{user} {limit_ip} {limit_quota}\n")
    restart_xray()
    
    msg_cli, msg_tg = generate_account_detail(protocol, user, uid, dt_str, False, limit_ip, limit_quota)
    send_telegram(msg_tg)
    return jsonify({"stdout": msg_cli, "stdout_tg": msg_tg})

@app.route('/srpcom/trial-<protocol>ws', methods=['POST'])
def trial_user(protocol):
    data = request.json or {}
    exp_min = 60 
    limit_ip = int(data.get('limit_ip', 1))
    
    rand_char = random.choice(string.ascii_lowercase)
    user = f"trialsrp-{datetime.datetime.now().strftime('%H%M%S')}{rand_char}"
    
    uid = str(uuid.uuid4())
    dt = datetime.datetime.now() + datetime.timedelta(minutes=exp_min)
    cfg = load_json(XRAY_CONF)
    for ib in cfg.get('inbounds', []):
        if ib.get('protocol') == protocol and ib.get('port', 0) < 10010:
            cls = ib['settings']['clients']
            if protocol == 'trojan': cls.append({'password': uid, 'email': user})
            else:
                c = {'id': uid, 'email': user}
                if protocol == 'vmess': c['alterId'] = 0
                cls.append(c)
    save_json(XRAY_CONF, cfg)
    dt_str = dt.strftime('%Y-%m-%d %H:%M:%S')
    with open(EXP_FILE, 'a') as f: f.write(f"{user} {dt_str}\n")
    with open(LIMIT_FILE, 'a') as f: f.write(f"{user} {limit_ip} 1\n")
    restart_xray()
    
    msg_cli, msg_tg = generate_account_detail(protocol, user, uid, dt_str, True, limit_ip, 1)
    send_telegram(msg_tg)
    return jsonify({"stdout": msg_cli, "stdout_tg": msg_tg})

@app.route('/srpcom/detail-<protocol>ws', methods=['GET', 'POST'])
def detail_user(protocol):
    user = (request.json or {}).get('user') or request.args.get('user')
    cfg = load_json(XRAY_CONF)
    uid = None
    is_cf = False
    
    # Try exact match first
    for ib in sorted(cfg.get('inbounds', []), key=lambda x: x.get('port', 0)):
        if ib.get('protocol') == protocol:
            for c in ib['settings']['clients']:
                if c.get('email') == user:
                    uid = c.get('id') if protocol != 'trojan' else c.get('password')
                    is_cf = ib.get('port', 0) >= 10010
                    break
        if uid:
            break
                    
    # Flexible matching for Telegram command with replaced special characters
    if not uid and user:
        for ib in sorted(cfg.get('inbounds', []), key=lambda x: x.get('port', 0)):
            if ib.get('protocol') == protocol:
                for c in ib['settings']['clients']:
                    email = c.get('email')
                    if email and email.replace('-', '_').replace('.', '_').replace(' ', '_') == user.replace('-', '_').replace('.', '_').replace(' ', '_'):
                        user = email
                        uid = c.get('id') if protocol != 'trojan' else c.get('password')
                        is_cf = ib.get('port', 0) >= 10010
                        break
                if uid:
                    break
                    
    if uid:
        exp_date_str, limit_ip, limit_q = "Lifetime", 0, 0
        if os.path.exists(EXP_FILE):
            with open(EXP_FILE, 'r') as f:
                for line in f:
                    if line.startswith(user + ' '): exp_date_str = line.strip().split(' ', 1)[1]; break
        if os.path.exists(LIMIT_FILE):
            with open(LIMIT_FILE, 'r') as f:
                for line in f:
                    if line.startswith(user + ' '):
                        p = line.strip().split()
                        if len(p) >= 3: limit_ip, limit_q = int(p[1]), int(p[2]); break
                        
        msg_cli, msg_tg = generate_account_detail_cf(protocol, user, uid, exp_date_str, False, limit_ip, limit_q) if is_cf else generate_account_detail(protocol, user, uid, exp_date_str, False, limit_ip, limit_q)
        
        # Hapus Header Pembuatan agar tidak membingungkan di Menu Detail
        msg_cli = msg_cli.replace("Pembuatan akun baru berhasil\n\n", "")
        msg_tg = msg_tg.replace("Pembuatan akun baru berhasil\n\n", "")
        
        return jsonify({"stdout": msg_cli, "stdout_tg": msg_tg})
    return jsonify({"stdout": f"Error: User {user} tidak ditemukan!"})

@app.route('/srpcom/detail-by-uuid', methods=['GET', 'POST'])
def detail_by_uuid():
    data = request.json or {}
    target_uuid = data.get('uuid') or request.args.get('uuid')
    if not target_uuid:
        return jsonify({"stdout": "Error: uuid required"}), 400
    
    cfg = load_json(XRAY_CONF)
    found_user = None
    found_protocol = None
    found_is_cf = False
    
    for ib in cfg.get('inbounds', []):
        proto = ib.get('protocol')
        if proto in ['vmess', 'vless']:
            for c in ib.get('settings', {}).get('clients', []):
                if c.get('id') == target_uuid:
                    found_user = c.get('email')
                    found_protocol = proto
                    found_is_cf = ib.get('port', 0) >= 10010
                    break
        elif proto == 'trojan':
            for c in ib.get('settings', {}).get('clients', []):
                if c.get('password') == target_uuid:
                    found_user = c.get('email')
                    found_protocol = proto
                    found_is_cf = ib.get('port', 0) >= 10010
                    break
        if found_user:
            break
            
    if found_user:
        exp_date_str, limit_ip, limit_q = "Lifetime", 0, 0
        if os.path.exists(EXP_FILE):
            with open(EXP_FILE, 'r') as f:
                for line in f:
                    if line.startswith(found_user + ' '):
                        exp_date_str = line.strip().split(' ', 1)[1]
                        break
        if os.path.exists(LIMIT_FILE):
            with open(LIMIT_FILE, 'r') as f:
                for line in f:
                    if line.startswith(found_user + ' '):
                        p = line.strip().split()
                        if len(p) >= 3:
                            limit_ip, limit_q = int(p[1]), int(p[2])
                        break
                        
        msg_cli, msg_tg = generate_account_detail_cf(found_protocol, found_user, target_uuid, exp_date_str, False, limit_ip, limit_q) if found_is_cf else generate_account_detail(found_protocol, found_user, target_uuid, exp_date_str, False, limit_ip, limit_q)
        msg_cli = msg_cli.replace("Pembuatan akun baru berhasil\n\n", "")
        msg_tg = msg_tg.replace("Pembuatan akun baru berhasil\n\n", "")
        return jsonify({"success": True, "user": found_user, "protocol": found_protocol, "stdout": msg_cli, "stdout_tg": msg_tg})
        
    return jsonify({"success": False, "stdout": "Error: UUID/Password tidak terdaftar!"})


@app.route('/srpcom/del-<protocol>ws', methods=['DELETE', 'POST'])
def del_user(protocol):
    user = (request.json or {}).get('user')
    if not user: return jsonify({"stdout": "Error: User required"}), 400
    cfg = load_json(XRAY_CONF)
    found = False
    for ib in cfg.get('inbounds', []):
        if ib.get('protocol') == protocol:
            cls = ib['settings'].get('clients', [])
            ib['settings']['clients'] = [c for c in cls if c.get('email') != user]
            if len(cls) != len(ib['settings']['clients']): found = True
    if found:
        save_json(XRAY_CONF, cfg)
        remove_from_txt(EXP_FILE, user)
        remove_from_txt(LIMIT_FILE, user)
        restart_xray()
        return jsonify({"stdout": f"✅ Akun Xray '{user}' berhasil dihapus!"})
    return jsonify({"stdout": f"❌ Gagal: Akun '{user}' tidak ditemukan."})

@app.route('/srpcom/renew-<protocol>ws', methods=['POST'])
def renew_user(protocol):
    user, exp = (request.json or {}).get('user'), int((request.json or {}).get('exp', 30))
    if not user: return jsonify({"stdout": "Error: User required"}), 400
    dt_str = "Error"
    found = False
    if os.path.exists(EXP_FILE):
        with open(EXP_FILE, "r") as f: lines = f.readlines()
        with open(EXP_FILE, "w") as f:
            for line in lines:
                if line.startswith(user + " "):
                    try:
                        curr_dt_str = line.strip().split(' ', 1)[1]
                        curr_dt = datetime.datetime.strptime(curr_dt_str, '%Y-%m-%d %H:%M:%S')
                        now = datetime.datetime.now()
                        if curr_dt > now:
                            dt = curr_dt + datetime.timedelta(days=exp)
                        else:
                            dt = now + datetime.timedelta(days=exp)
                    except:
                        dt = datetime.datetime.now() + datetime.timedelta(days=exp)
                    
                    dt_str = dt.strftime('%Y-%m-%d %H:%M:%S')
                    f.write(f"{user} {dt_str}\n")
                    found = True
                else: f.write(line)
    if found:
        # PUSH NOTIFIKASI TELEGRAM SAAT RENEW
        msg_tg = (
            f"🕑 Akun Diperpanjang\n\n"
            f"💻 Server: {DOMAIN}\n"
            f"Type : {protocol.upper()} WS\n"
            f"🔑 Akun: `{user}`\n"
            f"⏳ Durasi: +{exp} hari\n"
            f"📅 Expired Baru: {dt_str} WIB"
        )
        send_telegram(msg_tg)
        
        return jsonify({"stdout": f"✅ Akun '{user}' berhasil diperpanjang!\nExpired baru: {dt_str} WIB", "stdout_tg": msg_tg})
    return jsonify({"stdout": f"❌ Gagal: Akun '{user}' tidak ditemukan di sistem Xray."})


def generate_account_detail_grpc(protocol, user, uid, exp_date_str, is_trial=False, limit_ip=0, limit_quota=0):
    trial_txt = " TRIAL" if is_trial else ""
    header_txt = "Pembuatan akun trial berhasil" if is_trial else "Pembuatan akun baru berhasil"
    
    lim_ip_str = f"{limit_ip} IP" if limit_ip > 0 else "Unlimited"
    lim_q_str = f"{limit_quota} GB" if limit_quota > 0 else "Unlimited"
    
    if protocol == 'vmess':
        tls_dict = {"v":"2","ps":user,"add":DOMAIN,"port":"443","id":uid,"aid":"0","net":"grpc","type":"none","host":DOMAIN,"path":"vmessgrpc","tls":"tls","sni":DOMAIN}
        none_tls_dict = {"v":"2","ps":user,"add":DOMAIN,"port":"80","id":uid,"aid":"0","net":"grpc","type":"none","host":DOMAIN,"path":"vmessgrpc","tls":"","sni":""}
        link_tls = "vmess://" + base64.b64encode(json.dumps(tls_dict, separators=(',', ':')).encode('utf-8')).decode('utf-8')
        link_none = "vmess://" + base64.b64encode(json.dumps(none_tls_dict, separators=(',', ':')).encode('utf-8')).decode('utf-8')
    elif protocol == 'vless':
        link_tls = f"vless://{uid}@{DOMAIN}:443?mode=gun&security=tls&encryption=none&host={DOMAIN}&type=grpc&serviceName=vlessgrpc&sni={DOMAIN}#{user}"
        link_none = f"vless://{uid}@{DOMAIN}:80?mode=gun&security=none&encryption=none&host={DOMAIN}&type=grpc&serviceName=vlessgrpc#{user}"
    elif protocol == 'trojan':
        link_tls = f"trojan://{uid}@{DOMAIN}:443?mode=gun&security=tls&host={DOMAIN}&type=grpc&serviceName=trojangrpc&sni={DOMAIN}#{user}"
        link_none = f"trojan://{uid}@{DOMAIN}:80?mode=gun&security=none&type=grpc&serviceName=trojangrpc#{user}"

    msg_cli = (
        f"{header_txt}\n\n━━━━━━━━━━━━━━━━━━━━\n❖ XRAY/{protocol.upper()} GRPC{trial_txt} ❖\n━━━━━━━━━━━━━━━━━━━━\n"
        f"Remarks : {user}\nIP Address : {IP_ADD}\nDomain : {DOMAIN}\n"
        f"Port TLS : 443\nPort NONE-TLS : 80\n{'Password' if protocol == 'trojan' else 'ID'} : {uid}\n"
        f"Network : gRPC\nService Name : {protocol}grpc\n━━━━━━━━━━━━━━━━━━━━\n"
        f"Limit IP : {lim_ip_str}\nLimit Kuota : {lim_q_str}\n━━━━━━━━━━━━━━━━━━━━\n"
        f"LINK GRPC TLS : {link_tls}\n━━━━━━━━━━━━━━━━━━━━\n"
        f"LINK GRPC NONE-TLS : {link_none}\n"
        f"━━━━━━━━━━━━━━━━━━━━\nExpired On : {exp_date_str} WIB"
    )

    msg_tg = (
        f"{header_txt}\n\n━━━━━━━━━━━━━━━━━━━━\n❖ XRAY/{protocol.upper()} GRPC{trial_txt} ❖\n━━━━━━━━━━━━━━━━━━━━\n"
        f"Remarks : `{user}`\nIP Address : {IP_ADD}\nDomain : {DOMAIN}\n"
        f"Port TLS : 443\nPort NONE-TLS : 80\n{'Password' if protocol == 'trojan' else 'ID'} : `{uid}`\n"
        f"Network : gRPC\nService Name : {protocol}grpc\n━━━━━━━━━━━━━━━━━━━━\n"
        f"Limit IP : {lim_ip_str}\nLimit Kuota : {lim_q_str}\n━━━━━━━━━━━━━━━━━━━━\n"
        f"LINK GRPC TLS : `{link_tls}`\n━━━━━━━━━━━━━━━━━━━━\n"
        f"LINK GRPC NONE-TLS : `{link_none}`\n"
        f"━━━━━━━━━━━━━━━━━━━━\nExpired On : {exp_date_str} WIB"
    )
    return msg_cli, msg_tg


@app.route('/srpcom/add-<protocol>grpc', methods=['POST'])
def add_user_grpc(protocol):
    data = request.json or {}
    user, exp = data.get('user'), int(data.get('exp', 30))
    limit_ip, limit_quota = int(data.get('limit_ip', 0)), int(data.get('limit_quota', 0))
    if not user: return jsonify({"stdout": "Error: User required"}), 400
    
    original_user = user
    counter = 2
    def is_xray_user(u):
        cfg = load_json(XRAY_CONF)
        for ib in cfg.get('inbounds', []):
            for c in ib.get('settings', {}).get('clients', []):
                if c.get('email') == u: return True
        return False
    
    while is_xray_user(user):
        user = f"{original_user}{counter}"
        counter += 1
        
    uid = str(uuid.uuid4())
    dt = datetime.datetime.now() + datetime.timedelta(days=exp)
    cfg = load_json(XRAY_CONF)
    for ib in cfg.get('inbounds', []):
        if ib.get('protocol') == protocol and ib.get('port', 0) < 10010:
            cls = ib['settings']['clients']
            if protocol == 'trojan': cls.append({'password': uid, 'email': user})
            else:
                c = {'id': uid, 'email': user}
                if protocol == 'vmess': c['alterId'] = 0
                cls.append(c)
    save_json(XRAY_CONF, cfg)
    dt_str = dt.strftime('%Y-%m-%d %H:%M:%S')
    with open(EXP_FILE, 'a') as f: f.write(f"{user} {dt_str}\n")
    with open(LIMIT_FILE, 'a') as f: f.write(f"{user} {limit_ip} {limit_quota}\n")
    restart_xray()
    
    msg_cli, msg_tg = generate_account_detail_grpc(protocol, user, uid, dt_str, False, limit_ip, limit_quota)
    send_telegram(msg_tg)
    return jsonify({"stdout": msg_cli, "stdout_tg": msg_tg})


@app.route('/srpcom/trial-<protocol>grpc', methods=['POST'])
def trial_user_grpc(protocol):
    data = request.json or {}
    exp_min = 60 
    limit_ip = int(data.get('limit_ip', 1))
    
    rand_char = random.choice(string.ascii_lowercase)
    user = f"trialsrp-{datetime.datetime.now().strftime('%H%M%S')}{rand_char}"
    
    uid = str(uuid.uuid4())
    dt = datetime.datetime.now() + datetime.timedelta(minutes=exp_min)
    cfg = load_json(XRAY_CONF)
    for ib in cfg.get('inbounds', []):
        if ib.get('protocol') == protocol and ib.get('port', 0) < 10010:
            cls = ib['settings']['clients']
            if protocol == 'trojan': cls.append({'password': uid, 'email': user})
            else:
                c = {'id': uid, 'email': user}
                if protocol == 'vmess': c['alterId'] = 0
                cls.append(c)
    save_json(XRAY_CONF, cfg)
    dt_str = dt.strftime('%Y-%m-%d %H:%M:%S')
    with open(EXP_FILE, 'a') as f: f.write(f"{user} {dt_str}\n")
    with open(LIMIT_FILE, 'a') as f: f.write(f"{user} {limit_ip} 1\n")
    restart_xray()
    
    msg_cli, msg_tg = generate_account_detail_grpc(protocol, user, uid, dt_str, True, limit_ip, 1)
    send_telegram(msg_tg)
    return jsonify({"stdout": msg_cli, "stdout_tg": msg_tg})


@app.route('/srpcom/detail-<protocol>grpc', methods=['GET', 'POST'])
def detail_user_grpc(protocol):
    user = (request.json or {}).get('user') or request.args.get('user')
    cfg = load_json(XRAY_CONF)
    uid = None
    is_cf = False
    
    # Try exact match first
    for ib in sorted(cfg.get('inbounds', []), key=lambda x: x.get('port', 0)):
        if ib.get('protocol') == protocol:
            for c in ib['settings']['clients']:
                if c.get('email') == user:
                    uid = c.get('id') if protocol != 'trojan' else c.get('password')
                    is_cf = ib.get('port', 0) >= 10010
                    break
        if uid:
            break
                    
    # Flexible matching for Telegram command with replaced special characters
    if not uid and user:
        for ib in sorted(cfg.get('inbounds', []), key=lambda x: x.get('port', 0)):
            if ib.get('protocol') == protocol:
                for c in ib['settings']['clients']:
                    email = c.get('email')
                    if email and email.replace('-', '_').replace('.', '_').replace(' ', '_') == user.replace('-', '_').replace('.', '_').replace(' ', '_'):
                        user = email
                        uid = c.get('id') if protocol != 'trojan' else c.get('password')
                        is_cf = ib.get('port', 0) >= 10010
                        break
                if uid:
                    break
                    
    if uid:
        exp_date_str, limit_ip, limit_q = "Lifetime", 0, 0
        if os.path.exists(EXP_FILE):
            with open(EXP_FILE, 'r') as f:
                for line in f:
                    if line.startswith(user + ' '): exp_date_str = line.strip().split(' ', 1)[1]; break
        if os.path.exists(LIMIT_FILE):
            with open(LIMIT_FILE, 'r') as f:
                for line in f:
                    if line.startswith(user + ' '):
                        p = line.strip().split()
                        if len(p) >= 3: limit_ip, limit_q = int(p[1]), int(p[2]); break
                        
        msg_cli, msg_tg = generate_account_detail_cf(protocol, user, uid, exp_date_str, False, limit_ip, limit_q) if is_cf else generate_account_detail_grpc(protocol, user, uid, exp_date_str, False, limit_ip, limit_q)
        
        # Hapus Header Pembuatan agar tidak membingungkan di Menu Detail
        msg_cli = msg_cli.replace("Pembuatan akun baru berhasil\n\n", "")
        msg_tg = msg_tg.replace("Pembuatan akun baru berhasil\n\n", "")
        
        return jsonify({"stdout": msg_cli, "stdout_tg": msg_tg})
    return jsonify({"stdout": f"Error: User {user} tidak ditemukan!"})


@app.route('/srpcom/del-<protocol>grpc', methods=['DELETE', 'POST'])
def del_user_grpc(protocol):
    user = (request.json or {}).get('user')
    if not user: return jsonify({"stdout": "Error: User required"}), 400
    cfg = load_json(XRAY_CONF)
    found = False
    for ib in cfg.get('inbounds', []):
        if ib.get('protocol') == protocol:
            cls = ib['settings'].get('clients', [])
            ib['settings']['clients'] = [c for c in cls if c.get('email') != user]
            if len(cls) != len(ib['settings']['clients']): found = True
    if found:
        save_json(XRAY_CONF, cfg)
        remove_from_txt(EXP_FILE, user)
        remove_from_txt(LIMIT_FILE, user)
        restart_xray()
        return jsonify({"stdout": f"✅ Akun Xray '{user}' berhasil dihapus!"})
    return jsonify({"stdout": f"❌ Gagal: Akun '{user}' tidak ditemukan."})


@app.route('/srpcom/renew-<protocol>grpc', methods=['POST'])
def renew_user_grpc(protocol):
    user, exp = (request.json or {}).get('user'), int((request.json or {}).get('exp', 30))
    if not user: return jsonify({"stdout": "Error: User required"}), 400
    dt_str = "Error"
    found = False
    if os.path.exists(EXP_FILE):
        with open(EXP_FILE, "r") as f: lines = f.readlines()
        with open(EXP_FILE, "w") as f:
            for line in lines:
                if line.startswith(user + " "):
                    try:
                        curr_dt_str = line.strip().split(' ', 1)[1]
                        curr_dt = datetime.datetime.strptime(curr_dt_str, '%Y-%m-%d %H:%M:%S')
                        now = datetime.datetime.now()
                        if curr_dt > now:
                            dt = curr_dt + datetime.timedelta(days=exp)
                        else:
                            dt = now + datetime.timedelta(days=exp)
                    except:
                        dt = datetime.datetime.now() + datetime.timedelta(days=exp)
                    
                    dt_str = dt.strftime('%Y-%m-%d %H:%M:%S')
                    f.write(f"{user} {dt_str}\n")
                    found = True
                else: f.write(line)
    if found:
        # PUSH NOTIFIKASI TELEGRAM SAAT RENEW
        msg_tg = (
            f"🕑 Akun Diperpanjang\n\n"
            f"💻 Server: {DOMAIN}\n"
            f"Type : {protocol.upper()} GRPC\n"
            f"🔑 Akun: `{user}`\n"
            f"⏳ Durasi: +{exp} hari\n"
            f"📅 Expired Baru: {dt_str} WIB"
        )
        send_telegram(msg_tg)
        
        return jsonify({"stdout": f"✅ Akun '{user}' berhasil diperpanjang!\nExpired baru: {dt_str} WIB", "stdout_tg": msg_tg})
    return jsonify({"stdout": f"❌ Gagal: Akun '{user}' tidak ditemukan di sistem Xray."})





# ==========================================
# ISOLATED CLOUDFRONT XRAY ENDPOINTS (/cf-*)
# ==========================================
def generate_account_detail_cf(protocol, user, uid, exp_date_str, is_trial=False, limit_ip=0, limit_quota=0):
    trial_txt = " TRIAL" if is_trial else ""
    header_txt = "Pembuatan akun trial CloudFront berhasil" if is_trial else "Pembuatan akun CloudFront baru berhasil"
    lim_ip_str = f"{limit_ip} IP" if limit_ip > 0 else "Unlimited"
    lim_q_str = f"{limit_quota} GB" if limit_quota > 0 else "Unlimited"

    cf_domain, cf_bug = get_cf_env()
    if not cf_domain:
        cf_domain = DOMAIN

    ws_path = f"/cf-{protocol}"
    grpc_svc = f"cf-{protocol}grpc"

    if protocol == 'vmess':
        ws_d = {"v": "2", "ps": f"{user}_cf_ws", "add": cf_domain, "port": "443", "id": uid, "aid": "0", "net": "ws", "type": "none", "host": cf_domain, "path": ws_path, "tls": "tls", "sni": cf_domain}
        ws_b = {"v": "2", "ps": f"{user}_cf_bug", "add": cf_bug, "port": "443", "id": uid, "aid": "0", "net": "ws", "type": "none", "host": cf_domain, "path": ws_path, "tls": "tls", "sni": cf_domain}
        gr_d = {"v": "2", "ps": f"{user}_cf_grpc", "add": cf_domain, "port": "443", "id": uid, "aid": "0", "net": "grpc", "type": "none", "host": cf_domain, "path": grpc_svc, "tls": "tls", "sni": cf_domain}
        gr_b = {"v": "2", "ps": f"{user}_cf_grpc_bug", "add": cf_bug, "port": "443", "id": uid, "aid": "0", "net": "grpc", "type": "none", "host": cf_domain, "path": grpc_svc, "tls": "tls", "sni": cf_domain}
        l_ws_d = "vmess://" + base64.b64encode(json.dumps(ws_d, separators=(',', ':')).encode('utf-8')).decode('utf-8')
        l_ws_b = "vmess://" + base64.b64encode(json.dumps(ws_b, separators=(',', ':')).encode('utf-8')).decode('utf-8')
        l_gr_d = "vmess://" + base64.b64encode(json.dumps(gr_d, separators=(',', ':')).encode('utf-8')).decode('utf-8')
        l_gr_b = "vmess://" + base64.b64encode(json.dumps(gr_b, separators=(',', ':')).encode('utf-8')).decode('utf-8')
    elif protocol == 'vless':
        l_ws_d = f"vless://{uid}@{cf_domain}:443?path={ws_path}&security=tls&encryption=none&host={cf_domain}&type=ws&sni={cf_domain}#{user}_cf_ws"
        l_ws_b = f"vless://{uid}@{cf_bug}:443?path={ws_path}&security=tls&encryption=none&host={cf_domain}&type=ws&sni={cf_domain}#{user}_cf_bug"
        l_gr_d = f"vless://{uid}@{cf_domain}:443?mode=gun&security=tls&encryption=none&host={cf_domain}&type=grpc&serviceName={grpc_svc}&sni={cf_domain}#{user}_cf_grpc"
        l_gr_b = f"vless://{uid}@{cf_bug}:443?mode=gun&security=tls&encryption=none&host={cf_domain}&type=grpc&serviceName={grpc_svc}&sni={cf_domain}#{user}_cf_grpc_bug"
    else:
        l_ws_d = f"trojan://{uid}@{cf_domain}:443?path={ws_path}&security=tls&host={cf_domain}&type=ws&sni={cf_domain}#{user}_cf_ws"
        l_ws_b = f"trojan://{uid}@{cf_bug}:443?path={ws_path}&security=tls&host={cf_domain}&type=ws&sni={cf_domain}#{user}_cf_bug"
        l_gr_d = f"trojan://{uid}@{cf_domain}:443?mode=gun&security=tls&host={cf_domain}&type=grpc&serviceName={grpc_svc}&sni={cf_domain}#{user}_cf_grpc"
        l_gr_b = f"trojan://{uid}@{cf_bug}:443?mode=gun&security=tls&host={cf_domain}&type=grpc&serviceName={grpc_svc}&sni={cf_domain}#{user}_cf_grpc_bug"

    cred_label = 'Password' if protocol == 'trojan' else 'ID'
    msg_cli = (
        f"{header_txt}\n\n━━━━━━━━━━━━━━━━━━━━\n❖ XRAY/{protocol.upper()} CLOUDFRONT{trial_txt} ❖\n━━━━━━━━━━━━━━━━━━━━\n"
        f"Remarks : {user}\nOrigin : {DOMAIN} ({IP_ADD})\nCF Domain : {cf_domain}\nBug Host : {cf_bug}\n"
        f"Port TLS : 443\n{cred_label} : {uid}\n"
        f"WS Path : {ws_path}\ngRPC Service : {grpc_svc}\n━━━━━━━━━━━━━━━━━━━━\n"
        f"Limit IP : {lim_ip_str}\nLimit Kuota : {lim_q_str}\n━━━━━━━━━━━━━━━━━━━━\n"
        f"LINK WS CF (Direct) : {l_ws_d}\n━━━━━━━━━━━━━━━━━━━━\n"
        f"LINK WS CF (Bug) : {l_ws_b}\n━━━━━━━━━━━━━━━━━━━━\n"
        f"LINK GRPC CF (Direct) : {l_gr_d}\n━━━━━━━━━━━━━━━━━━━━\n"
        f"LINK GRPC CF (Bug) : {l_gr_b}\n"
        f"━━━━━━━━━━━━━━━━━━━━\nExpired On : {exp_date_str} WIB"
    )
    msg_tg = (
        f"{header_txt}\n\n━━━━━━━━━━━━━━━━━━━━\n❖ XRAY/{protocol.upper()} CLOUDFRONT{trial_txt} ❖\n━━━━━━━━━━━━━━━━━━━━\n"
        f"Remarks : `{user}`\nOrigin : `{DOMAIN}` (`{IP_ADD}`)\nCF Domain : `{cf_domain}`\nBug Host : `{cf_bug}`\n"
        f"Port TLS : 443\n{cred_label} : `{uid}`\n"
        f"WS Path : `{ws_path}`\ngRPC Service : `{grpc_svc}`\n━━━━━━━━━━━━━━━━━━━━\n"
        f"Limit IP : {lim_ip_str}\nLimit Kuota : {lim_q_str}\n━━━━━━━━━━━━━━━━━━━━\n"
        f"LINK WS CF (Direct) : `{l_ws_d}`\n━━━━━━━━━━━━━━━━━━━━\n"
        f"LINK WS CF (Bug) : `{l_ws_b}`\n━━━━━━━━━━━━━━━━━━━━\n"
        f"LINK GRPC CF (Direct) : `{l_gr_d}`\n━━━━━━━━━━━━━━━━━━━━\n"
        f"LINK GRPC CF (Bug) : `{l_gr_b}`\n"
        f"━━━━━━━━━━━━━━━━━━━━\nExpired On : {exp_date_str} WIB"
    )
    return msg_cli, msg_tg


@app.route('/srpcom/add-<protocol>cf', methods=['POST'])
def add_user_cf(protocol):
    if protocol not in ['vmess', 'vless', 'trojan']:
        return jsonify({"stdout": "Error: Invalid protocol"}), 400
    data = request.json or {}
    user, exp = data.get('user'), int(data.get('exp', 30))
    limit_ip = int(data.get('limit_ip', 0))
    limit_quota = get_cf_quota_gb()  # Fixed quota CF enforced from env.conf
    if not user:
        return jsonify({"stdout": "Error: User required"}), 400

    original_user = user
    counter = 2
    def is_xray_user(u):
        cfg = load_json(XRAY_CONF)
        for ib in cfg.get('inbounds', []):
            for c in ib.get('settings', {}).get('clients', []):
                if c.get('email') == u:
                    return True
        return False

    while is_xray_user(user):
        user = f"{original_user}{counter}"
        counter += 1

    uid = str(uuid.uuid4())
    dt = datetime.datetime.now() + datetime.timedelta(days=exp)
    cfg = load_json(XRAY_CONF)
    inserted = False
    for ib in cfg.get('inbounds', []):
        if ib.get('protocol') == protocol and ib.get('port', 0) >= 10010:
            cls = ib['settings']['clients']
            if protocol == 'trojan':
                cls.append({'password': uid, 'email': user})
            else:
                c = {'id': uid, 'email': user}
                if protocol == 'vmess':
                    c['alterId'] = 0
                cls.append(c)
            inserted = True
    if not inserted:
        return jsonify({"stdout": "Error: Isolated CloudFront inbound not found in config.json!"}), 500

    save_json(XRAY_CONF, cfg)
    dt_str = dt.strftime('%Y-%m-%d %H:%M:%S')
    with open(EXP_FILE, 'a') as f:
        f.write(f"{user} {dt_str}\n")
    with open(LIMIT_FILE, 'a') as f:
        f.write(f"{user} {limit_ip} {limit_quota}\n")
    restart_xray()

    msg_cli, msg_tg = generate_account_detail_cf(protocol, user, uid, dt_str, False, limit_ip, limit_quota)
    send_telegram(msg_tg)
    return jsonify({"stdout": msg_cli, "stdout_tg": msg_tg})


@app.route('/srpcom/trial-<protocol>cf', methods=['POST'])
def trial_user_cf(protocol):
    if protocol not in ['vmess', 'vless', 'trojan']:
        return jsonify({"stdout": "Error: Invalid protocol"}), 400
    data = request.json or {}
    exp_min = 60
    limit_ip = int(data.get('limit_ip', 1))

    rand_char = random.choice(string.ascii_lowercase)
    user = f"trialcf-{datetime.datetime.now().strftime('%H%M%S')}{rand_char}"

    uid = str(uuid.uuid4())
    dt = datetime.datetime.now() + datetime.timedelta(minutes=exp_min)
    cfg = load_json(XRAY_CONF)
    inserted = False
    for ib in cfg.get('inbounds', []):
        if ib.get('protocol') == protocol and ib.get('port', 0) >= 10010:
            cls = ib['settings']['clients']
            if protocol == 'trojan':
                cls.append({'password': uid, 'email': user})
            else:
                c = {'id': uid, 'email': user}
                if protocol == 'vmess':
                    c['alterId'] = 0
                cls.append(c)
            inserted = True
    if not inserted:
        return jsonify({"stdout": "Error: Isolated CloudFront inbound not found in config.json!"}), 500

    save_json(XRAY_CONF, cfg)
    dt_str = dt.strftime('%Y-%m-%d %H:%M:%S')
    with open(EXP_FILE, 'a') as f:
        f.write(f"{user} {dt_str}\n")
    with open(LIMIT_FILE, 'a') as f:
        f.write(f"{user} {limit_ip} 1\n")
    restart_xray()

    msg_cli, msg_tg = generate_account_detail_cf(protocol, user, uid, dt_str, True, limit_ip, 1)
    send_telegram(msg_tg)
    return jsonify({"stdout": msg_cli, "stdout_tg": msg_tg})


@app.route('/srpcom/detail-<protocol>cf', methods=['GET', 'POST'])
@app.route('/srpcom/detail-<protocol>cf/<path:username>', methods=['GET'])
def detail_user_cf(protocol, username=None):
    if protocol not in ['vmess', 'vless', 'trojan']:
        return jsonify({"stdout": "Error: Invalid protocol"}), 400
    user = username or (request.json or {}).get('user') or request.args.get('user')
    cfg = load_json(XRAY_CONF)
    uid = None

    for ib in cfg.get('inbounds', []):
        if ib.get('protocol') == protocol and ib.get('port', 0) >= 10010:
            for c in ib['settings']['clients']:
                if c.get('email') == user:
                    uid = c.get('id') if protocol != 'trojan' else c.get('password')
                    break
        if uid:
            break

    if not uid and user:
        for ib in cfg.get('inbounds', []):
            if ib.get('protocol') == protocol and ib.get('port', 0) >= 10010:
                for c in ib['settings']['clients']:
                    email = c.get('email')
                    if email and email.replace('-', '_').replace('.', '_').replace(' ', '_') == user.replace('-', '_').replace('.', '_').replace(' ', '_'):
                        user = email
                        uid = c.get('id') if protocol != 'trojan' else c.get('password')
                        break
                if uid:
                    break

    if uid:
        exp_date_str, limit_ip, limit_q = "Lifetime", 0, 0
        if os.path.exists(EXP_FILE):
            with open(EXP_FILE, 'r') as f:
                for line in f:
                    if line.startswith(user + ' '):
                        exp_date_str = line.strip().split(' ', 1)[1]
                        break
        if os.path.exists(LIMIT_FILE):
            with open(LIMIT_FILE, 'r') as f:
                for line in f:
                    if line.startswith(user + ' '):
                        p = line.strip().split()
                        if len(p) >= 3:
                            limit_ip, limit_q = int(p[1]), int(p[2])
                        break

        msg_cli, msg_tg = generate_account_detail_cf(protocol, user, uid, exp_date_str, False, limit_ip, limit_q)
        msg_cli = msg_cli.replace("Pembuatan akun CloudFront baru berhasil\n\n", "")
        msg_tg = msg_tg.replace("Pembuatan akun CloudFront baru berhasil\n\n", "")
        return jsonify({"stdout": msg_cli, "stdout_tg": msg_tg})
    return jsonify({"stdout": f"Error: User CloudFront `{user}` tidak ditemukan!"})


@app.route('/srpcom/del-<protocol>cf', methods=['DELETE', 'POST'])
def del_user_cf(protocol):
    if protocol not in ['vmess', 'vless', 'trojan']:
        return jsonify({"stdout": "Error: Invalid protocol"}), 400
    user = (request.json or {}).get('user')
    if not user:
        return jsonify({"stdout": "Error: User required"}), 400
    cfg = load_json(XRAY_CONF)
    found = False
    for ib in cfg.get('inbounds', []):
        if ib.get('protocol') == protocol and ib.get('port', 0) >= 10010:
            cls = ib['settings'].get('clients', [])
            ib['settings']['clients'] = [c for c in cls if c.get('email') != user]
            if len(cls) != len(ib['settings']['clients']):
                found = True
    if found:
        save_json(XRAY_CONF, cfg)
        remove_from_txt(EXP_FILE, user)
        remove_from_txt(LIMIT_FILE, user)
        restart_xray()
        return jsonify({"stdout": f"✅ Akun CloudFront '{user}' berhasil dihapus!"})
    return jsonify({"stdout": f"❌ Gagal: Akun CloudFront '{user}' tidak ditemukan."})


@app.route('/srpcom/renew-<protocol>cf', methods=['POST'])
def renew_user_cf(protocol):
    if protocol not in ['vmess', 'vless', 'trojan']:
        return jsonify({"stdout": "Error: Invalid protocol"}), 400
    user, exp = (request.json or {}).get('user'), int((request.json or {}).get('exp', 30))
    if not user:
        return jsonify({"stdout": "Error: User required"}), 400

    cfg = load_json(XRAY_CONF)
    in_cf = any(
        ib.get('protocol') == protocol and ib.get('port', 0) >= 10010 and any(c.get('email') == user for c in ib.get('settings', {}).get('clients', []))
        for ib in cfg.get('inbounds', [])
    )
    if not in_cf:
        return jsonify({"stdout": f"❌ Gagal: Akun CloudFront '{user}' tidak ditemukan."})

    dt_str = "Error"
    found = False
    if os.path.exists(EXP_FILE):
        with open(EXP_FILE, "r") as f:
            lines = f.readlines()
        with open(EXP_FILE, "w") as f:
            for line in lines:
                if line.startswith(user + " "):
                    try:
                        curr_dt_str = line.strip().split(' ', 1)[1]
                        curr_dt = datetime.datetime.strptime(curr_dt_str, '%Y-%m-%d %H:%M:%S')
                        now = datetime.datetime.now()
                        dt = (curr_dt if curr_dt > now else now) + datetime.timedelta(days=exp)
                    except:
                        dt = datetime.datetime.now() + datetime.timedelta(days=exp)
                    dt_str = dt.strftime('%Y-%m-%d %H:%M:%S')
                    f.write(f"{user} {dt_str}\n")
                    found = True
                else:
                    f.write(line)
    if found:
        msg_tg = (
            f"🕑 Akun CloudFront Diperpanjang\n\n"
            f"💻 Server: {DOMAIN}\n"
            f"Type : {protocol.upper()} CLOUDFRONT\n"
            f"🔑 Akun: `{user}`\n"
            f"⏳ Durasi: +{exp} hari\n"
            f"📅 Expired Baru: {dt_str} WIB"
        )
        send_telegram(msg_tg)
        return jsonify({"stdout": f"✅ Akun CloudFront '{user}' berhasil diperpanjang!\nExpired baru: {dt_str} WIB", "stdout_tg": msg_tg})
    return jsonify({"stdout": f"❌ Gagal: Data expired akun CloudFront '{user}' tidak ditemukan."})


# ==========================================
# SSH ENDPOINTS
# ==========================================
@app.route('/srpcom/add-ssh', methods=['POST'])
def add_ssh():
    data = request.json or {}
    user, password, exp = data.get('user'), data.get('password', '123'), int(data.get('exp', 30))
    limit_ip = int(data.get('limit_ip', 0))
    if not user: return jsonify({"stdout": "Error: User required"}), 400
    
    original_user = user
    counter = 2
    while subprocess.run(['id', user], capture_output=True).returncode == 0:
        user = f"{original_user}{counter}"
        counter += 1
    
    dt = datetime.datetime.now() + datetime.timedelta(days=exp)
    exp_date, exp_time = dt.strftime('%Y-%m-%d'), dt.strftime('%H:%M:%S')
    
    subprocess.run(['useradd', '-e', exp_date, '-s', '/bin/false', '-M', user])
    subprocess.run(f"echo '{user}:{password}' | chpasswd", shell=True)
    
    with open(SSH_EXP, 'a') as f: f.write(f"{user} {password} {exp_date} {exp_time}\n")
    with open(SSH_LIMIT, 'a') as f: f.write(f"{user} {limit_ip}\n")
    
    lim_str = f"{limit_ip} IP" if limit_ip > 0 else "Not Active (Unli)"
    ssh_port = get_ssh_port()
    
    msg_cli = (
        f"Pembuatan akun baru berhasil\n\n━━━━━━━━━━━━━━━━━━━━\nINFORMASI PREMIUM\nSSH & OVPN ACCOUNT\n━━━━━━━━━━━━━━━━━━━━\n"
        f"IP-Address: {IP_ADD}\nHostname: {DOMAIN}\nUsername: {user}\nPassword: {password}\nLimit IP: {lim_str}\n━━━━━━━━━━━━━━━━━━━━\n"
        f"Port OpenSSH: {ssh_port}\nPort Dropbear: 109, 143\nPort SSH WS HTTPS (TLS): 443\nPort SSH WS HTTP (NTLS): 80\nPort BadVPN/UDPGW: 7100, 7200, 7300\n━━━━━━━━━━━━━━━━━━━━\n"
        f"OPENVPN TCP (1194): http://{DOMAIN}/ovpn/tcp.ovpn\nOPENVPN UDP (2200): http://{DOMAIN}/ovpn/udp.ovpn\n━━━━━━━━━━━━━━━━━━━━\n"
        f"Payload SSH WS: GET /sshws HTTP/1.1[crlf]Host: {DOMAIN}[crlf]Upgrade: websocket[crlf]Connection: Upgrade[crlf]User-Agent: [ua][crlf][crlf]\n━━━━━━━━━━━━━━━━━━━━\n"
        f"Payload WS ENHANCED: GET /sshws HTTP/1.1[crlf]Host: ISI_BUG_DISINI[crlf]Upgrade: websocket[crlf]Connection: Upgrade[crlf]User-Agent: [ua][crlf][crlf]\n━━━━━━━━━━━━━━━━━━━━\n"
        f"Expired on: {exp_date} {exp_time} WIB ({exp} Hari)" + format_cf_ssh_block(False)
    )
    
    msg_tg = (
        f"Pembuatan akun baru berhasil\n\n━━━━━━━━━━━━━━━━━━━━\nINFORMASI PREMIUM\nSSH & OVPN ACCOUNT\n━━━━━━━━━━━━━━━━━━━━\n"
        f"IP-Address: {IP_ADD}\nHostname: {DOMAIN}\nUsername: `{user}`\nPassword: `{password}`\nLimit IP: {lim_str}\n━━━━━━━━━━━━━━━━━━━━\n"
        f"Port OpenSSH: {ssh_port}\nPort Dropbear: 109, 143\nPort SSH WS HTTPS (TLS): 443\nPort SSH WS HTTP (NTLS): 80\nPort BadVPN/UDPGW: 7100, 7200, 7300\n━━━━━━━━━━━━━━━━━━━━\n"
        f"OPENVPN TCP (1194): `http://{DOMAIN}/ovpn/tcp.ovpn`\nOPENVPN UDP (2200): `http://{DOMAIN}/ovpn/udp.ovpn`\n━━━━━━━━━━━━━━━━━━━━\n"
        f"Payload SSH WS: `GET /sshws HTTP/1.1[crlf]Host: {DOMAIN}[crlf]Upgrade: websocket[crlf]Connection: Upgrade[crlf]User-Agent: [ua][crlf][crlf]`\n━━━━━━━━━━━━━━━━━━━━\n"
        f"Payload WS ENHANCED: `GET /sshws HTTP/1.1[crlf]Host: ISI_BUG_DISINI[crlf]Upgrade: websocket[crlf]Connection: Upgrade[crlf]User-Agent: [ua][crlf][crlf]`\n━━━━━━━━━━━━━━━━━━━━\n"
        f"Expired on: {exp_date} {exp_time} WIB ({exp} Hari)" + format_cf_ssh_block(True)
    )
    send_telegram(msg_tg)
    return jsonify({"stdout": msg_cli, "stdout_tg": msg_tg})

@app.route('/srpcom/del-ssh', methods=['DELETE', 'POST'])
def del_ssh():
    user = (request.json or {}).get('user')
    if not user: return jsonify({"stdout": "Error: User required"}), 400
    subprocess.run(['userdel', '-f', user])
    remove_from_txt(SSH_EXP, user)
    remove_from_txt(SSH_LIMIT, user)
    return jsonify({"stdout": f"✅ Akun SSH '{user}' berhasil dihapus!"})

@app.route('/srpcom/renew-ssh', methods=['POST'])
def renew_ssh():
    user, exp = (request.json or {}).get('user'), int((request.json or {}).get('exp', 30))
    if not user: return jsonify({"stdout": "Error: User required"}), 400
    
    found, dt_str = False, ""
    if os.path.exists(SSH_EXP):
        with open(SSH_EXP, "r") as f: lines = f.readlines()
        with open(SSH_EXP, "w") as f:
            for line in lines:
                if line.startswith(user + " "):
                    parts = line.strip().split()
                    pw = parts[1] if len(parts) > 1 else "123"
                    now = datetime.datetime.now()
                    try:
                        curr_dt = datetime.datetime.strptime(f"{parts[2]} {parts[3]}", '%Y-%m-%d %H:%M:%S')
                        if curr_dt > now:
                            dt = curr_dt + datetime.timedelta(days=exp)
                        else:
                            dt = now + datetime.timedelta(days=exp)
                    except:
                        dt = now + datetime.timedelta(days=exp)
                        
                    exp_date, exp_time = dt.strftime('%Y-%m-%d'), dt.strftime('%H:%M:%S')
                    f.write(f"{user} {pw} {exp_date} {exp_time}\n")
                    subprocess.run(['chage', '-E', exp_date, user])
                    dt_str = f"{exp_date} {exp_time}"
                    found = True
                else: f.write(line)
    if found:
        msg_tg = (
            f"🕑 Akun Diperpanjang\n\n"
            f"💻 Server: {DOMAIN}\n"
            f"Type : SSH & OVPN\n"
            f"🔑 Akun: `{user}`\n"
            f"⏳ Durasi: +{exp} hari\n"
            f"📅 Expired Baru: {dt_str} WIB"
        )
        send_telegram(msg_tg)
        return jsonify({"stdout": f"✅ Akun SSH '{user}' diperpanjang!\nExpired baru: {dt_str} WIB", "stdout_tg": msg_tg})
    return jsonify({"stdout": f"❌ Gagal: Akun SSH '{user}' tidak ditemukan."})

@app.route('/srpcom/detail-ssh', methods=['GET', 'POST'])
def detail_ssh():
    user = (request.json or {}).get('user')
    
    # Flexible match for Telegram command containing underscores
    matched_user = None
    if os.path.exists(SSH_EXP) and user:
        with open(SSH_EXP, "r") as f:
            for line in f:
                parts = line.strip().split()
                if parts:
                    p_user = parts[0]
                    if p_user == user or p_user.replace('-', '_').replace('.', '_').replace(' ', '_') == user.replace('-', '_').replace('.', '_').replace(' ', '_'):
                        matched_user = p_user
                        break
        if matched_user:
            user = matched_user

    found = False
    msg_cli = f"❌ Akun SSH '{user}' tidak ditemukan."
    msg_tg = msg_cli
    
    if os.path.exists(SSH_EXP) and matched_user:
        with open(SSH_EXP, "r") as f:
            for line in f:
                if line.startswith(user + " "):
                    parts = line.strip().split()
                    pw, dt_str = parts[1], f"{parts[2]} {parts[3]}"
                    limit_ip = 0
                    if os.path.exists(SSH_LIMIT):
                        with open(SSH_LIMIT, "r") as fl:
                            for ll in fl:
                                if ll.startswith(user + " "): limit_ip = int(ll.strip().split()[1])
                    lim_str = f"{limit_ip} IP" if limit_ip > 0 else "Not Active (Unli)"
                    ssh_port = get_ssh_port()
                    
                    msg_cli = (
                        f"━━━━━━━━━━━━━━━━━━━━\nINFORMASI PREMIUM\nSSH & OVPN ACCOUNT\n━━━━━━━━━━━━━━━━━━━━\n"
                        f"IP-Address: {IP_ADD}\nHostname: {DOMAIN}\nUsername: {user}\nPassword: {pw}\nLimit IP: {lim_str}\n━━━━━━━━━━━━━━━━━━━━\n"
                        f"Port OpenSSH: {ssh_port}\nPort Dropbear: 109, 143\nPort SSH WS HTTPS (TLS): 443\nPort SSH WS HTTP (NTLS): 80\nPort BadVPN/UDPGW: 7100, 7200, 7300\n━━━━━━━━━━━━━━━━━━━━\n"
                        f"OPENVPN TCP (1194): http://{DOMAIN}/ovpn/tcp.ovpn\nOPENVPN UDP (2200): http://{DOMAIN}/ovpn/udp.ovpn\n━━━━━━━━━━━━━━━━━━━━\n"
                        f"Payload SSH WS: GET /sshws HTTP/1.1[crlf]Host: {DOMAIN}[crlf]Upgrade: websocket[crlf]Connection: Upgrade[crlf]User-Agent: [ua][crlf][crlf]\n━━━━━━━━━━━━━━━━━━━━\n"
                        f"Payload WS ENHANCED: GET /sshws HTTP/1.1[crlf]Host: ISI_BUG_DISINI[crlf]Upgrade: websocket[crlf]Connection: Upgrade[crlf]User-Agent: [ua][crlf][crlf]\n━━━━━━━━━━━━━━━━━━━━\n"
                        f"Expired on: {dt_str} WIB" + format_cf_ssh_block(False)
                    )
                    
                    msg_tg = (
                        f"━━━━━━━━━━━━━━━━━━━━\nINFORMASI PREMIUM\nSSH & OVPN ACCOUNT\n━━━━━━━━━━━━━━━━━━━━\n"
                        f"IP-Address: {IP_ADD}\nHostname: {DOMAIN}\nUsername: `{user}`\nPassword: `{pw}`\nLimit IP: {lim_str}\n━━━━━━━━━━━━━━━━━━━━\n"
                        f"Port OpenSSH: {ssh_port}\nPort Dropbear: 109, 143\nPort SSH WS HTTPS (TLS): 443\nPort SSH WS HTTP (NTLS): 80\nPort BadVPN/UDPGW: 7100, 7200, 7300\n━━━━━━━━━━━━━━━━━━━━\n"
                        f"OPENVPN TCP (1194): `http://{DOMAIN}/ovpn/tcp.ovpn`\nOPENVPN UDP (2200): `http://{DOMAIN}/ovpn/udp.ovpn`\n━━━━━━━━━━━━━━━━━━━━\n"
                        f"Payload SSH WS: `GET /sshws HTTP/1.1[crlf]Host: {DOMAIN}[crlf]Upgrade: websocket[crlf]Connection: Upgrade[crlf]User-Agent: [ua][crlf][crlf]`\n━━━━━━━━━━━━━━━━━━━━\n"
                        f"Payload WS ENHANCED: `GET /sshws HTTP/1.1[crlf]Host: ISI_BUG_DISINI[crlf]Upgrade: websocket[crlf]Connection: Upgrade[crlf]User-Agent: [ua][crlf][crlf]`\n━━━━━━━━━━━━━━━━━━━━\n"
                        f"Expired on: {dt_str} WIB" + format_cf_ssh_block(True)
                    )
                    found = True
                    break
    return jsonify({"stdout": msg_cli, "stdout_tg": msg_tg})

@app.route('/srpcom/trial-ssh', methods=['POST'])
def trial_ssh():
    data = request.json or {}
    exp_min = 60 
    limit_ip = int(data.get('limit_ip', 1))
    
    rand_char = random.choice(string.ascii_lowercase)
    user = f"trialsrp-{datetime.datetime.now().strftime('%H%M%S')}{rand_char}"
    password = "1"
    
    dt = datetime.datetime.now() + datetime.timedelta(minutes=exp_min)
    exp_date, exp_time = dt.strftime('%Y-%m-%d'), dt.strftime('%H:%M:%S')
    
    subprocess.run(['useradd', '-e', exp_date, '-s', '/bin/false', '-M', user])
    subprocess.run(f"echo '{user}:{password}' | chpasswd", shell=True)
    
    with open(SSH_EXP, 'a') as f: f.write(f"{user} {password} {exp_date} {exp_time}\n")
    with open(SSH_LIMIT, 'a') as f: f.write(f"{user} {limit_ip}\n")
    ssh_port = get_ssh_port()
    
    msg_cli = (
        f"Pembuatan akun trial berhasil\n\n━━━━━━━━━━━━━━━━━━━━\nINFORMASI TRIAL\nSSH & OVPN ACCOUNT\n━━━━━━━━━━━━━━━━━━━━\n"
        f"IP-Address: {IP_ADD}\nHostname: {DOMAIN}\nUsername: {user}\nPassword: {password}\nLimit IP: {limit_ip} IP\n━━━━━━━━━━━━━━━━━━━━\n"
        f"Port OpenSSH: {ssh_port}\nPort Dropbear: 109, 143\nPort SSH WS HTTPS (TLS): 443\nPort SSH WS HTTP (NTLS): 80\nPort BadVPN/UDPGW: 7100, 7200, 7300\n━━━━━━━━━━━━━━━━━━━━\n"
        f"OPENVPN TCP (1194): http://{DOMAIN}/ovpn/tcp.ovpn\nOPENVPN UDP (2200): http://{DOMAIN}/ovpn/udp.ovpn\n━━━━━━━━━━━━━━━━━━━━\n"
        f"Payload SSH WS: GET /sshws HTTP/1.1[crlf]Host: {DOMAIN}[crlf]Upgrade: websocket[crlf]Connection: Upgrade[crlf]User-Agent: [ua][crlf][crlf]\n━━━━━━━━━━━━━━━━━━━━\n"
        f"Payload WS ENHANCED: GET /sshws HTTP/1.1[crlf]Host: ISI_BUG_DISINI[crlf]Upgrade: websocket[crlf]Connection: Upgrade[crlf]User-Agent: [ua][crlf][crlf]\n━━━━━━━━━━━━━━━━━━━━\n"
        f"Expired on: {exp_date} {exp_time} WIB (60 Menit)" + format_cf_ssh_block(False)
    )
    
    msg_tg = (
        f"Pembuatan akun trial berhasil\n\n━━━━━━━━━━━━━━━━━━━━\nINFORMASI TRIAL\nSSH & OVPN ACCOUNT\n━━━━━━━━━━━━━━━━━━━━\n"
        f"IP-Address: {IP_ADD}\nHostname: {DOMAIN}\nUsername: `{user}`\nPassword: `{password}`\nLimit IP: {limit_ip} IP\n━━━━━━━━━━━━━━━━━━━━\n"
        f"Port OpenSSH: {ssh_port}\nPort Dropbear: 109, 143\nPort SSH WS HTTPS (TLS): 443\nPort SSH WS HTTP (NTLS): 80\nPort BadVPN/UDPGW: 7100, 7200, 7300\n━━━━━━━━━━━━━━━━━━━━\n"
        f"OPENVPN TCP (1194): `http://{DOMAIN}/ovpn/tcp.ovpn`\nOPENVPN UDP (2200): `http://{DOMAIN}/ovpn/udp.ovpn`\n━━━━━━━━━━━━━━━━━━━━\n"
        f"Payload SSH WS: `GET /sshws HTTP/1.1[crlf]Host: {DOMAIN}[crlf]Upgrade: websocket[crlf]Connection: Upgrade[crlf]User-Agent: [ua][crlf][crlf]`\n━━━━━━━━━━━━━━━━━━━━\n"
        f"Payload WS ENHANCED: `GET /sshws HTTP/1.1[crlf]Host: ISI_BUG_DISINI[crlf]Upgrade: websocket[crlf]Connection: Upgrade[crlf]User-Agent: [ua][crlf][crlf]`\n━━━━━━━━━━━━━━━━━━━━\n"
        f"Expired on: {exp_date} {exp_time} WIB (60 Menit)" + format_cf_ssh_block(True)
    )
    send_telegram(msg_tg)
    return jsonify({"stdout": msg_cli, "stdout_tg": msg_tg})

# ==========================================
# L2TP ENDPOINTS
# ==========================================
@app.route('/srpcom/add-l2tp', methods=['POST'])
def add_l2tp():
    data = request.json or {}
    user, password, exp = data.get('user'), data.get('password', '123'), int(data.get('exp', 30))
    if not user: return jsonify({"stdout": "Error: User required"}), 400
    
    original_user = user
    counter = 2
    def is_l2tp_user(u):
        if not os.path.exists(CHAP_SECRETS): return False
        with open(CHAP_SECRETS, 'r') as f:
            return f'"{u}" l2tpd' in f.read()
            
    while is_l2tp_user(user):
        user = f"{original_user}{counter}"
        counter += 1

    dt = datetime.datetime.now() + datetime.timedelta(days=exp)
    exp_date, exp_time = dt.strftime('%Y-%m-%d'), dt.strftime('%H:%M:%S')
    
    with open(CHAP_SECRETS, 'a') as f: f.write(f'"{user}" l2tpd "{password}" *\n')
    with open(L2TP_EXP, 'a') as f: f.write(f"{user} {password} {exp_date} {exp_time}\n")
    restart_l2tp()
    
    msg_cli = (
        f"Pembuatan akun baru berhasil\n\n━━━━━━━━━━━━━━━━━━━━\n❖ L2TP / IPsec VPN ❖\n━━━━━━━━━━━━━━━━━━━━\n"
        f"Remarks : {user}\nIP Address : {IP_ADD}\nDomain : {DOMAIN}\n"
        f"IPsec PSK : srpcom_vpn\nUsername : {user}\nPassword : {password}\n"
        f"━━━━━━━━━━━━━━━━━━━━\nEXPIRED ON : {exp_date} {exp_time} WIB"
    )
    msg_tg = (
        f"Pembuatan akun baru berhasil\n\n━━━━━━━━━━━━━━━━━━━━\n❖ L2TP / IPsec VPN ❖\n━━━━━━━━━━━━━━━━━━━━\n"
        f"Remarks : `{user}`\nIP Address : {IP_ADD}\nDomain : {DOMAIN}\n"
        f"IPsec PSK : `srpcom_vpn`\nUsername : `{user}`\nPassword : `{password}`\n"
        f"━━━━━━━━━━━━━━━━━━━━\nEXPIRED ON : {exp_date} {exp_time} WIB"
    )
    send_telegram(msg_tg)
    return jsonify({"stdout": msg_cli, "stdout_tg": msg_tg})

@app.route('/srpcom/del-l2tp', methods=['DELETE', 'POST'])
def del_l2tp():
    user = (request.json or {}).get('user')
    if not user: return jsonify({"stdout": "Error: User required"}), 400
    
    found = False
    if os.path.exists(CHAP_SECRETS):
        with open(CHAP_SECRETS, "r") as f: lines = f.readlines()
        with open(CHAP_SECRETS, "w") as f:
            for line in lines:
                if not line.startswith(f'"{user}" l2tpd'): f.write(line)
                else: found = True
    remove_from_txt(L2TP_EXP, user)
    if found:
        restart_l2tp()
        return jsonify({"stdout": f"✅ Akun L2TP '{user}' berhasil dihapus!"})
    return jsonify({"stdout": f"❌ Gagal: Akun L2TP '{user}' tidak ditemukan."})

@app.route('/srpcom/renew-l2tp', methods=['POST'])
def renew_l2tp():
    user, exp = (request.json or {}).get('user'), int((request.json or {}).get('exp', 30))
    if not user: return jsonify({"stdout": "Error: User required"}), 400
    
    found, dt_str = False, ""
    if os.path.exists(L2TP_EXP):
        with open(L2TP_EXP, "r") as f: lines = f.readlines()
        with open(L2TP_EXP, "w") as f:
            for line in lines:
                if line.startswith(user + " "):
                    parts = line.strip().split()
                    pw = parts[1] if len(parts) > 1 else "123"
                    now = datetime.datetime.now()
                    try:
                        curr_dt = datetime.datetime.strptime(f"{parts[2]} {parts[3]}", '%Y-%m-%d %H:%M:%S')
                        if curr_dt > now:
                            dt = curr_dt + datetime.timedelta(days=exp)
                        else:
                            dt = now + datetime.timedelta(days=exp)
                    except:
                        dt = now + datetime.timedelta(days=exp)
                        
                    exp_date, exp_time = dt.strftime('%Y-%m-%d'), dt.strftime('%H:%M:%S')
                    f.write(f"{user} {pw} {exp_date} {exp_time}\n")
                    dt_str = f"{exp_date} {exp_time}"
                    found = True
                else: f.write(line)
    if found:
        msg_tg = (
            f"🕑 Akun Diperpanjang\n\n"
            f"💻 Server: {DOMAIN}\n"
            f"Type : L2TP IPsec\n"
            f"🔑 Akun: `{user}`\n"
            f"⏳ Durasi: +{exp} hari\n"
            f"📅 Expired Baru: {dt_str} WIB"
        )
        send_telegram(msg_tg)
        return jsonify({"stdout": f"✅ Akun L2TP '{user}' diperpanjang!\nExpired baru: {dt_str} WIB", "stdout_tg": msg_tg})
    return jsonify({"stdout": f"❌ Gagal: Akun L2TP '{user}' tidak ditemukan."})

@app.route('/srpcom/detail-l2tp', methods=['GET', 'POST'])
def detail_l2tp():
    user = (request.json or {}).get('user')
    
    # Flexible match for Telegram command containing underscores
    matched_user = None
    if os.path.exists(L2TP_EXP) and user:
        with open(L2TP_EXP, "r") as f:
            for line in f:
                parts = line.strip().split()
                if parts:
                    p_user = parts[0]
                    if p_user == user or p_user.replace('-', '_').replace('.', '_').replace(' ', '_') == user.replace('-', '_').replace('.', '_').replace(' ', '_'):
                        matched_user = p_user
                        break
        if matched_user:
            user = matched_user

    found = False
    msg_cli = f"❌ Akun L2TP '{user}' tidak ditemukan."
    msg_tg = msg_cli
    
    if os.path.exists(L2TP_EXP) and matched_user:
        with open(L2TP_EXP, "r") as f:
            for line in f:
                if line.startswith(user + " "):
                    parts = line.strip().split()
                    pw, dt_str = parts[1], f"{parts[2]} {parts[3]}"
                    
                    msg_cli = (
                        f"━━━━━━━━━━━━━━━━━━━━\n❖ L2TP / IPsec VPN ❖\n━━━━━━━━━━━━━━━━━━━━\n"
                        f"Remarks : {user}\nIP Address : {IP_ADD}\nDomain : {DOMAIN}\n"
                        f"IPsec PSK : srpcom_vpn\nUsername : {user}\nPassword : {pw}\n"
                        f"━━━━━━━━━━━━━━━━━━━━\nEXPIRED ON : {dt_str} WIB"
                    )
                    msg_tg = (
                        f"━━━━━━━━━━━━━━━━━━━━\n❖ L2TP / IPsec VPN ❖\n━━━━━━━━━━━━━━━━━━━━\n"
                        f"Remarks : `{user}`\nIP Address : {IP_ADD}\nDomain : {DOMAIN}\n"
                        f"IPsec PSK : `srpcom_vpn`\nUsername : `{user}`\nPassword : `{pw}`\n"
                        f"━━━━━━━━━━━━━━━━━━━━\nEXPIRED ON : {dt_str} WIB"
                    )
                    found = True
                    break
    return jsonify({"stdout": msg_cli, "stdout_tg": msg_tg})

@app.route('/srpcom/trial-l2tp', methods=['POST'])
def trial_l2tp():
    return jsonify({"stdout": "L2TP Trial created (Demo via API)"})

# ==========================================
# LOCK & UTILITY ENDPOINTS
# ==========================================
@app.route('/srpcom/lock-ssh', methods=['POST'])
def lock_ssh():
    user = (request.json or {}).get('user') or (request.json or {}).get('username')
    if user:
        subprocess.run(['usermod', '-L', user])
        subprocess.run(['killall', '-u', user])
        if os.path.exists('/var/lib/srpcom/srpcom.db'):
            try:
                import sqlite3
                conn = sqlite3.connect('/var/lib/srpcom/srpcom.db')
                cur = conn.cursor()
                cur.execute("UPDATE accounts SET status='LOCKED' WHERE username=?", (user,))
                conn.commit()
                conn.close()
            except:
                pass
    return jsonify({"stdout": "Locked"})

@app.route('/srpcom/lock-xray', methods=['POST', 'GET'])
def lock_xray():
    user = (request.json or {}).get('user') if request.method == 'POST' else request.args.get('user')
    if not user and request.json: user = request.json.get('user')
    if not user and request.args: user = request.args.get('user')
    if not user:
        return jsonify({"stdout": "Error: user required"}), 400

    try:
        now_date = datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        lock_reason = "Manual Lock via Bot Admin"

        # 1. Cari data client di config.json Xray
        cfg = load_json(XRAY_CONF)
        client_obj = None
        target_protocol = None

        for ib in cfg.get('inbounds', []):
            proto = ib.get('protocol')
            if proto in ['vmess', 'vless', 'trojan']:
                for c in ib.get('settings', {}).get('clients', []):
                    if c.get('email') == user:
                        client_obj = c
                        target_protocol = proto
                        break
            if client_obj:
                break

        # 2. Simpan ke locked.json dengan client_data lengkap
        locked = {}
        if os.path.exists(LOCKED_FILE):
            with open(LOCKED_FILE, 'r') as f:
                try: locked = json.load(f)
                except: pass

        locked[user] = {
            "user": user,
            "protocol": target_protocol,
            "reason": lock_reason,
            "locked_at": now_date,
            "client_data": client_obj
        }
        save_json(LOCKED_FILE, locked)

        # 3. Update SQLite Database /var/lib/srpcom/srpcom.db jika ada
        if os.path.exists('/var/lib/srpcom/srpcom.db'):
            try:
                import sqlite3
                conn = sqlite3.connect('/var/lib/srpcom/srpcom.db')
                cur = conn.cursor()
                cur.execute("UPDATE accounts SET status='LOCKED' WHERE username=?", (user,))
                client_data_str = json.dumps(client_obj) if client_obj else ""
                cur.execute("INSERT OR REPLACE INTO lock_history (username, reason, locked_at, client_data) VALUES (?, ?, ?, ?)",
                            (user, lock_reason, now_date, client_data_str))
                conn.commit()
                conn.close()
            except:
                pass

        # 4. Lepas client dari inbounds config.json Xray & restart Xray seketika
        if client_obj:
            for ib in cfg.get('inbounds', []):
                if ib.get('protocol') in ['vmess', 'vless', 'trojan']:
                    ib['settings']['clients'] = [c for c in ib.get('settings', {}).get('clients', []) if c.get('email') != user]
            save_json(XRAY_CONF, cfg)
            restart_xray()

        return jsonify({"stdout": "Locked"})
    except Exception as e:
        return jsonify({"stdout": f"Error: {e}"})

@app.route('/srpcom/cek-xray', methods=['GET'])
def cek_xray():
    out = subprocess.run(['systemctl', 'is-active', 'xray'], capture_output=True, text=True).stdout.strip()
    return jsonify({"stdout": f"Xray status: {out}, Domain: {DOMAIN}"})

# ==========================================
# CHANGE UUID API (WITH AUTO TELEGRAM NOTIF)
# ==========================================
@app.route('/srpcom/change-uuid', methods=['POST'])
def change_uuid():
    data = request.json or {}
    old_uuid = data.get('uuidold')
    new_uuid = data.get('uuidnew')
    if not old_uuid or not new_uuid: return jsonify({"stdout": "Error: uuidold and uuidnew required"}), 400
    
    cfg = load_json(XRAY_CONF)
    found = False
    target_user = None
    target_protocol = None
    target_is_cf = False
    
    for ib in cfg.get('inbounds', []):
        if ib.get('protocol') in ['vmess', 'vless']:
            for c in ib['settings'].get('clients', []):
                if c.get('id') == old_uuid:
                    c['id'] = new_uuid
                    target_user = c.get('email')
                    target_protocol = ib.get('protocol')
                    if ib.get('port', 0) >= 10010:
                        target_is_cf = True
                    found = True
        elif ib.get('protocol') == 'trojan':
            for c in ib['settings'].get('clients', []):
                if c.get('password') == old_uuid:
                    c['password'] = new_uuid
                    target_user = c.get('email')
                    target_protocol = ib.get('protocol')
                    if ib.get('port', 0) >= 10010:
                        target_is_cf = True
                    found = True
                    
    if found:
        save_json(XRAY_CONF, cfg)
        restart_xray()
        
        exp_date_str = "Lifetime / No Exp"
        if os.path.exists(EXP_FILE):
            with open(EXP_FILE, 'r') as f:
                for line in f:
                    if line.startswith(target_user + ' '):
                        exp_date_str = line.strip().split(' ', 1)[1]
                        break
                        
        limit_ip, limit_quota = 0, 0
        if os.path.exists(LIMIT_FILE):
            with open(LIMIT_FILE, 'r') as f:
                for line in f:
                    if line.startswith(target_user + ' '):
                        p = line.strip().split()
                        if len(p) >= 3:
                            limit_ip, limit_quota = int(p[1]), int(p[2])
                        break
                        
        msg_cli, msg_tg = generate_account_detail_cf(target_protocol, target_user, new_uuid, exp_date_str, False, limit_ip, limit_quota) if target_is_cf else generate_account_detail(target_protocol, target_user, new_uuid, exp_date_str, False, limit_ip, limit_quota)
        
        # Ganti Judul
        msg_tg = msg_tg.replace("Pembuatan akun CloudFront baru berhasil", "Update UUID/Password CloudFront berhasil")
        msg_tg = msg_tg.replace("Pembuatan akun baru berhasil", "Update UUID/Password berhasil")
        msg_tg = msg_tg.replace(f"❖ XRAY/{target_protocol.upper()} CLOUDFRONT ❖", f"❖ XRAY/{target_protocol.upper()} CLOUDFRONT (UPDATE) ❖")
        msg_tg = msg_tg.replace(f"❖ XRAY/{target_protocol.upper()} WS ❖", f"❖ XRAY/{target_protocol.upper()} WS (UPDATE) ❖")
        
        send_telegram(msg_tg)
        
        return jsonify({
            "stdout": f"✅ UUID untuk akun '{target_user}' berhasil diganti menjadi {new_uuid}.",
            "stdout_tg": msg_tg
        })
        
    return jsonify({"stdout": f"❌ UUID lama '{old_uuid}' tidak ditemukan di sistem."})

@app.route('/srpcom/cf-quota', methods=['GET'])
def cf_get_quota():
    q = get_cf_quota_gb()
    q_str = f"{q} GB (Fixed)" if q > 0 else "Unlimited (0)"
    return jsonify({
        "quota_gb": q,
        "stdout": f"Fixed Kuota CloudFront saat ini: {q_str}",
        "stdout_tg": f"💾 *Fixed Kuota CloudFront:* `{q_str}`"
    })

@app.route('/srpcom/cf-set-quota', methods=['POST'])
def cf_set_quota():
    data = request.json or {}
    if 'quota_gb' not in data:
        return jsonify({"stdout": "Error: quota_gb required"}), 400
    try:
        quota_gb = int(data.get('quota_gb'))
    except:
        return jsonify({"stdout": "Error: quota_gb harus berupa angka bulat >= 0"}), 400
    if quota_gb < 0:
        return jsonify({"stdout": "Error: quota_gb harus >= 0"}), 400

    lines = []
    found = False
    if os.path.exists(ENV_FILE):
        with open(ENV_FILE, 'r') as f:
            for line in f:
                if line.startswith('CF_QUOTA_GB='):
                    lines.append(f'CF_QUOTA_GB="{quota_gb}"\n')
                    found = True
                else:
                    lines.append(line if line.endswith('\n') else line + '\n')
    if not found:
        lines.append(f'CF_QUOTA_GB="{quota_gb}"\n')
    with open(ENV_FILE, 'w') as f:
        f.writelines(lines)

    q_str = f"{quota_gb} GB (Fixed)" if quota_gb > 0 else "Unlimited (0)"
    return jsonify({
        "quota_gb": quota_gb,
        "stdout": f"✅ Fixed Kuota CloudFront berhasil diatur ke {q_str}.",
        "stdout_tg": f"✅ *Fixed Kuota CloudFront diperbarui:* `{q_str}`\nSemua akun CloudFront baru otomatis menggunakan kuota ini."
    })

@app.route('/srpcom/cf-info', methods=['GET'])
def cf_info():
    cf_domain, cf_bug = get_cf_env()
    cf_quota = get_cf_quota_gb()
    cf_quota_str = f"{cf_quota} GB (Fixed)" if cf_quota > 0 else "Unlimited"
    svc_status = {}
    for s in ('caddy', 'xray', 'ssh-ws'):
        try:
            r = subprocess.run(['systemctl', 'is-active', s], capture_output=True, text=True, timeout=3)
            svc_status[s] = r.stdout.strip() or 'inactive'
        except:
            svc_status[s] = 'unknown'

    txt_cli = (
        f"☁️ CLOUDFRONT ISOLATED INFO — {DOMAIN}\n"
        f"Origin Domain : {DOMAIN} ({IP_ADD})\n"
        f"CF Domain     : {cf_domain or 'Belum diset'}\n"
        f"Bug Default   : {cf_bug}\n"
        f"Fixed Kuota   : {cf_quota_str}\n"
        f"Services      : caddy={svc_status['caddy']}, xray={svc_status['xray']}, ssh-ws={svc_status['ssh-ws']}\n"
        f"CF Ports      : 10011-10016 (Terisolasi dari port Cloudflare 10001-10007)\n"
        f"CF WS Path    : /cf-vmess, /cf-vless, /cf-trojan (SSH WS: /sshws)\n"
        f"CF gRPC Svc   : cf-vmessgrpc, cf-vlessgrpc, cf-trojangrpc\n"
        f"Anti-Leak     : Path standar /vmessws, /vlessws, /trojanws memblokir CloudFront (403)"
    )
    txt_tg = (
        f"☁️ *CLOUDFRONT ISOLATED INFO (OPSI B)*\n"
        f"━━━━━━━━━━━━━━━━━━━━\n"
        f"💻 *Origin Server:* `{DOMAIN}` (`{IP_ADD}`)\n"
        f"🌐 *CloudFront Domain:* `{cf_domain or 'Belum diset'}`\n"
        f"🐞 *Bug Default:* `{cf_bug}`\n"
        f"💾 *Fixed Kuota CF:* `{cf_quota_str}`\n"
        f"⚙️ *Services:* Caddy `{svc_status['caddy']}` | Xray `{svc_status['xray']}` | SSH-WS `{svc_status['ssh-ws']}`\n"
        f"━━━━━━━━━━━━━━━━━━━━\n"
        f"📌 *Isolated CloudFront Path (Port 10011-10016):*\n"
        f"• WS CF: `/cf-vmess`, `/cf-vless`, `/cf-trojan`\n"
        f"• gRPC CF: `cf-vmessgrpc`, `cf-vlessgrpc`, `cf-trojangrpc`\n"
        f"• SSH WS: `/sshws`\n"
        f"🛡️ *Anti-Leak:* Header CloudFront (`X-Amz-Cf-Id`) di path standar diblokir HTTP `403`.\n\n"
        f"💡 _Gunakan menu *☁️ XRAY CLOUDFRONT* di bot untuk mengelola akun khusus CloudFront!_"
    )
    return jsonify({"stdout": txt_cli, "stdout_tg": txt_tg})

if __name__ == '__main__':
    app.run(host='127.0.0.1', port=5000)
