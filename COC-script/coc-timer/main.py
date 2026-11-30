# -*- coding: utf-8 -*-
import os
import json
import time
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer

# ============ 平台开关 ============
# Windows 调试：False
# 安卓 QPython 正式运行：True
USE_ANDROID = True

if USE_ANDROID:
    import androidhelper
    droid = androidhelper.Android()

# ============ 路径配置 ============
BASE_DIR = os.path.dirname(os.path.abspath(__file__))
DATA_FILE = os.path.join(BASE_DIR, "data.json")
HTML_FILE = os.path.join(BASE_DIR, "index.html")
CLIP_FILE = os.path.join(BASE_DIR, "clipboard.txt")   # Windows 调试用：模拟剪贴板
CODE_FILE = os.path.join(BASE_DIR, "code.json")       # ID -> 中文名映射

PORT = 8899
POLL_INTERVAL = 5   # 剪贴板轮询间隔（秒）


# ============ 加载 ID -> 中文名 映射 ============
def load_code_map():
    with open(CODE_FILE, "r", encoding="utf-8") as f:
        return json.load(f)


# ============ 数据处理函数 ============
def process_data(raw_text):
    """
    输入：剪贴板原始 JSON 文本
    输出：{tag: [ {name, lvl, deadline}, ... ]}
          tag 为账号 ID，列表为该账号正在升级的条目。
    """
    code_map = load_code_map()

    try:
        raw = json.loads(raw_text)
    except Exception as e:
        print("JSON 解析失败：", e)
        return {}

    tag = raw.get("tag", "")
    timestamp = raw.get("timestamp", 0)
    upgrades = []

    for category, items in raw.items():
        if not isinstance(items, list):
            continue

        for item in items:
            if not isinstance(item, dict):
                continue
            if "timer" not in item:
                continue

            data_id = item.get("data")
            lvl = item.get("lvl")
            timer = item.get("timer")

            name = code_map.get(str(data_id), "未知(%s)" % data_id)

            deadline_str = time.strftime(
                "%Y-%m-%d %H:%M:%S",
                time.localtime(timestamp + timer)
            )

            upgrades.append({
                "name": name,
                "lvl": lvl,
                "deadline": deadline_str,
            })

    upgrades.sort(key=lambda x: x["deadline"])

    return {tag: upgrades}


# ============ 读写 data.json ============
def load_data():
    if not os.path.exists(DATA_FILE):
        return {}
    try:
        with open(DATA_FILE, "r", encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        return {}


def save_data(new_data):
    existing = load_data()
    if not isinstance(existing, dict):
        existing = {}

    existing.update(new_data)

    with open(DATA_FILE, "w", encoding="utf-8") as f:
        json.dump(existing, f, ensure_ascii=False, indent=4)


# ============ 读取剪贴板（跨平台） ============
def get_clipboard_text():
    if USE_ANDROID:
        return droid.getClipboard().result
    else:
        if not os.path.exists(CLIP_FILE):
            return None
        with open(CLIP_FILE, "r", encoding="utf-8") as f:
            return f.read()


# ============ 校验剪贴板数据是否合法 ============
def is_valid_raw(raw_text):
    try:
        obj = json.loads(raw_text)
    except Exception:
        return False, "不是合法 JSON"

    if not isinstance(obj, dict):
        return False, "不是 JSON 对象"

    if "tag" not in obj:
        return False, "缺少 tag 字段"

    if "timestamp" not in obj:
        return False, "缺少 timestamp 字段"

    return True, ""


# ============ 读取剪贴板 + 处理 + 保存 ============
def refresh_from_clipboard():
    clip = get_clipboard_text()
    if not clip:
        return False, "剪贴板为空或读取失败"

    ok, reason = is_valid_raw(clip)
    if not ok:
        return False, "剪贴板内容不是有效数据：" + reason

    processed = process_data(clip)
    if not processed:
        return False, "数据处理后为空"

    save_data(processed)
    return True, "已同步数据"


# ============ 后台轮询线程 ============
def clipboard_watcher():
    """每 POLL_INTERVAL 秒读一次剪贴板，内容变化且合法就同步。"""
    last_clip = None
    print("[监听] 剪贴板轮询已启动，间隔 %d 秒" % POLL_INTERVAL)

    while True:
        try:
            clip = get_clipboard_text()

            # 内容没变就跳过
            if clip and clip != last_clip:
                ok, reason = is_valid_raw(clip)
                if ok:
                    processed = process_data(clip)
                    if processed:
                        save_data(processed)
                        tag = list(processed.keys())[0]
                        n = len(processed[tag])
                        print("[监听] 同步成功：账号 %s，%d 条升级" % (tag, n))
                        last_clip = clip
                    else:
                        print("[监听] 数据里没有正在升级的条目，跳过")
                        last_clip = clip   # 也算读过了，避免重复打印
                else:
                    # 内容变了但不是合法数据，也记下来，避免每次刷屏
                    last_clip = clip
                    print("[监听] 剪贴板内容不是有效数据：%s" % reason)
            elif clip and clip == last_clip:
                pass   # 内容没变，静默
            # clip 为 None 或空：静默，不打印

        except Exception as e:
            print("[监听] 出错：", e)

        time.sleep(POLL_INTERVAL)


# ============ HTTP 服务器 ============
class Handler(BaseHTTPRequestHandler):

    def _send(self, code, content, content_type="text/plain; charset=utf-8"):
        body = content.encode("utf-8") if isinstance(content, str) else content
        self.send_response(code)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Access-Control-Allow-Origin", "*")
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        path = self.path.split("?")[0]

        if path == "/" or path == "/index.html":
            if os.path.exists(HTML_FILE):
                with open(HTML_FILE, "r", encoding="utf-8") as f:
                    self._send(200, f.read(), "text/html; charset=utf-8")
            else:
                self._send(404, "index.html not found")

        elif path == "/data":
            data = load_data()
            self._send(200, json.dumps(data, ensure_ascii=False),
                       "application/json; charset=utf-8")

        elif path == "/refresh":
            ok, msg = refresh_from_clipboard()
            self._send(200, json.dumps({"ok": ok, "msg": msg}, ensure_ascii=False),
                       "application/json; charset=utf-8")

        else:
            self._send(404, "Not Found")

    def log_message(self, fmt, *args):
        print("[HTTP] " + (fmt % args))


def run_server():
    server = HTTPServer(("0.0.0.0", PORT), Handler)
    print("服务器已启动：http://127.0.0.1:%d" % PORT)
    print("浏览器访问：http://localhost:%d" % PORT)
    server.serve_forever()


if __name__ == "__main__":
    # 启动后台轮询线程（守护线程，主程序退出时自动结束）
    watcher = threading.Thread(target=clipboard_watcher, daemon=True)
    watcher.start()

    run_server()