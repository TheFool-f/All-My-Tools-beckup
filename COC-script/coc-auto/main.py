import os
import random
import threading
import time
import pyautogui
import pydirectinput
import keyboard

pydirectinput.PAUSE = 0.0
pyautogui.FAILSAFE = True
pyautogui.PAUSE = 0.0

# ======================================================================
# 配置区（按需改动）
'''
scrcpy --new-display --start-app=com.tencent.tmgp.supercell.clashofclans
'''
# ======================================================================
IMG_DIR = r"D:\program\python file\little-script-tool\coc-auto"

KEY_HOLD_MIN = 0.06
KEY_HOLD_MAX = 1
CLICK_HOLD_MIN = 0.05
CLICK_HOLD_MAX = 0.12

# 部落冲突坐标记录
TROOP1_POS = (470, 896)         # 选择一号兵力
DEPLOY_POS =(164, 534)       # 放置兵（长按）





DEPLOY_HOLD_SEC = 10.0          # 放兵长按秒数
RETRY_INTERVAL = 3.0            # 找图失败后重试间隔（秒）
STEP_DELAY = 1.5                # 步骤间过渡等待（秒）
CONFIDENCE = 0.85               # 找图置信度
END_GAME_WAIT_SEC = 10.0        # end-game.png 最多等待秒数（超时直接放兵）

COUNTDOWN_SEC = 5

is_running = threading.Event()
is_running.set()

actions_enabled = threading.Event()
actions_enabled.set()

_last_p_toggle_t = 0.0
_p_toggle_lock = threading.Lock()
_P_TOGGLE_DEBOUNCE = 0.3


# ======================================================================
# 基础功能函数
# ======================================================================
def _hold_and_release_key(key, hold_min, hold_max):
    """按下某键并保持一段时间后释放"""
    pydirectinput.keyDown(key)
    time.sleep(random.uniform(hold_min, hold_max))
    pydirectinput.keyUp(key)


def press_key_once(key):
    """单次按键"""
    _hold_and_release_key(key, KEY_HOLD_MIN, KEY_HOLD_MAX)


def click_left_once():
    """在当前鼠标位置点击左键"""
    pydirectinput.mouseDown(button='left')
    time.sleep(random.uniform(CLICK_HOLD_MIN, CLICK_HOLD_MAX))
    pydirectinput.mouseUp(button='left')


def click_fixed_position(x, y, move_duration=0.0, offset_px=8, button='left'):
    """点击屏幕固定坐标位置（带随机偏移，模拟人工点击）"""
    cx, cy = x, y
    if offset_px > 0:
        cx += random.randint(-offset_px, offset_px)
        cy += random.randint(-offset_px, offset_px)
    try:
        pydirectinput.moveTo(cx, cy, duration=move_duration)
        time.sleep(random.uniform(0.03, 0.08))
        pydirectinput.mouseDown(button=button)
        time.sleep(random.uniform(0.05, 0.12))
        pydirectinput.mouseUp(button=button)
    except Exception as e:
        print(f"[点击] ✗ 固定位置点击失败 ({cx},{cy})：{e}")
        return False
    print(f"[点击] ✓ 固定位置点击 ({cx},{cy}) → {button}")
    return True


def long_press_position(x, y, hold_sec=10.0, offset_px=8, button='left'):
    """长按指定坐标（用于持续放兵），分段睡眠保证 Ctrl+C 时能立即释放"""
    cx, cy = x, y
    if offset_px > 0:
        cx += random.randint(-offset_px, offset_px)
        cy += random.randint(-offset_px, offset_px)
    try:
        pydirectinput.moveTo(cx, cy, duration=0.0)
        time.sleep(random.uniform(0.03, 0.08))
        pydirectinput.mouseDown(button=button)
        print(f"[放兵] 长按 {hold_sec:.1f}s @ ({cx},{cy}) ...")
        elapsed = 0.0
        while elapsed < hold_sec and is_running.is_set():
            time.sleep(0.1)
            elapsed += 0.1
        pydirectinput.mouseUp(button=button)
    except Exception as e:
        try:
            pydirectinput.mouseUp(button=button)
        except Exception:
            pass
        print(f"[放兵] ✗ 长按失败 ({cx},{cy})：{e}")
        return False
    print(f"[放兵] ✓ 长按完成 @ ({cx},{cy})")
    return True


def locate_and_click(
    img_name,
    confidence=0.85,
    region=None,
    button='left',
    offset_px=8,
    move_duration=0.0,
    grayscale=True,
    timeout_sec=0,
    wait_every=0.5,
):
    """在屏幕上查找指定图片并点击其中心位置（timeout_sec=0 时只扫一次）"""
    if not img_name:
        print("[定位] 图片文件名为空，跳过")
        return False

    img_path = os.path.join(IMG_DIR, img_name) if not os.path.isabs(img_name) else img_name
    if not os.path.exists(img_path):
        print(f"[定位] ✗ 找不到图片文件：{img_path}")
        return False

    deadline = time.perf_counter() + max(timeout_sec, 0)
    attempt = 0
    while is_running.is_set():
        attempt += 1
        point = None
        try:
            kwargs = dict(confidence=confidence, grayscale=grayscale)
            if region is not None:
                kwargs['region'] = region
            point = pyautogui.locateCenterOnScreen(img_path, **kwargs)
        except pyautogui.ImageNotFoundException:
            point = None
        except Exception as e:
            if "confidence" in str(e).lower() and "opencv" not in str(e).lower():
                print(f"[定位] ⚠ confidence 参数需要 opencv-python：{e}")
            print(f"[定位] ⚠ 第 {attempt} 次查找异常：{e}")

        if point is not None:
            cx, cy = point.x, point.y
            if offset_px > 0:
                cx += random.randint(-offset_px, offset_px)
                cy += random.randint(-offset_px, offset_px)

            try:
                pydirectinput.moveTo(cx, cy, duration=move_duration)
                time.sleep(random.uniform(0.03, 0.08))
                pydirectinput.mouseDown(button=button)
                time.sleep(random.uniform(0.05, 0.12))
                pydirectinput.mouseUp(button=button)
            except Exception as e:
                print(f"[定位] ✗ 点击失败：{e}")
                return False

            print(f"[定位] ✓ 第 {attempt} 次找到 `{img_name}` @ ({cx},{cy}) → {button} 点击")
            return True

        if timeout_sec <= 0:
            break
        if time.perf_counter() >= deadline:
            break
        time.sleep(wait_every)

    if attempt > 1 or timeout_sec > 0:
        print(f"[定位] ✗ 尝试 {attempt} 次未找到 `{img_name}` (confidence={confidence})")
    return False


# ======================================================================
# 部落冲突挂机主流程
# ======================================================================
def on_press_p():
    """P 键回调：切换暂停/继续（带防抖，避免连按）"""
    global _last_p_toggle_t
    now = time.perf_counter()
    with _p_toggle_lock:
        if now - _last_p_toggle_t < _P_TOGGLE_DEBOUNCE:
            return
        _last_p_toggle_t = now
        if actions_enabled.is_set():
            actions_enabled.clear()
            print("\n[开关] 按 P → 已暂停  （完成当前步骤后停下，再按 P 继续）")
        else:
            actions_enabled.set()
            print("\n[开关] 按 P → 继续")


def _wait_if_paused():
    """若被 P 键暂停，则阻塞等待直到恢复（每 0.1s 检查，Ctrl+C 秒退）"""
    while is_running.is_set() and not actions_enabled.is_set():
        time.sleep(0.1)


def wait_and_click(img_name, step_name="", confidence=CONFIDENCE, interval=RETRY_INTERVAL):
    """持续找图并点击：未找到则每隔 interval 秒重试，直到成功或停止"""
    print(f"[流程] {step_name}：等待 `{img_name}` ...")
    while is_running.is_set():
        if locate_and_click(img_name, confidence=confidence, timeout_sec=0):
            return True
        print(f"[流程] {step_name}：未检测到 `{img_name}`，{interval:.0f}s 后重试 ...")
        # 分段睡眠，保证 Ctrl+C 秒退
        slept = 0.0
        while slept < interval and is_running.is_set():
            time.sleep(0.1)
            slept += 0.1
    return False


def wait_for_image(img_name, step_name="", confidence=CONFIDENCE, interval=RETRY_INTERVAL, timeout_sec=None):
    """只监测图片出现（不点击），找到即返回 True；timeout_sec 内未找到则超时返回 False"""
    print(f"[流程] {step_name}：监测 `{img_name}` ..."
          + (f" (最多等 {timeout_sec:.0f}s)" if timeout_sec is not None else ""))
    img_path = os.path.join(IMG_DIR, img_name) if not os.path.isabs(img_name) else img_name
    if not os.path.exists(img_path):
        print(f"[流程] ✗ 找不到监测图片：{img_path}")
        return False

    start = time.perf_counter()
    while is_running.is_set():
        found = False
        try:
            kwargs = dict(confidence=confidence, grayscale=True)
            loc = pyautogui.locateOnScreen(img_path, **kwargs)
            found = loc is not None
        except pyautogui.ImageNotFoundException:
            found = False
        except Exception as e:
            print(f"[流程] {step_name}：监测异常 `{img_name}`：{e}")
            found = False

        if found:
            print(f"[流程] {step_name}：检测到 `{img_name}`")
            return True

        if timeout_sec is not None and (time.perf_counter() - start) >= timeout_sec:
            print(f"[流程] {step_name}：超时 {timeout_sec:.0f}s 未检测到 `{img_name}`，跳过继续放兵")
            return False

        print(f"[流程] {step_name}：未检测到 `{img_name}`，{interval:.0f}s 后重试 ...")
        slept = 0.0
        while slept < interval and is_running.is_set():
            time.sleep(0.1)
            slept += 0.1
    return False


def bot_loop():
    """挂机主循环：进攻 → 搜索对手 → 进攻2 → 监测 end-game → 选兵 → 长按放兵 → 回营，循环"""
    round_num = 0
    while is_running.is_set():
        _wait_if_paused()
        round_num += 1
        print("\n" + "=" * 55)
        print(f"[流程] ===== 第 {round_num} 轮开始 =====")
        print("=" * 55)

        # 步骤1：点击 进攻.png
        _wait_if_paused()
        if not wait_and_click('attack.png', step_name="①进攻"):
            break
        time.sleep(STEP_DELAY)

        # 步骤2：直接点击 搜索对手按钮 (383, 756)
        _wait_if_paused()
        click_fixed_position(383, 756)
        time.sleep(STEP_DELAY)

        # 步骤3：点击 进攻2.png
        _wait_if_paused()
        if not wait_and_click('attack2.png', step_name="③进攻2"):
            break
        time.sleep(STEP_DELAY)

        # 步骤4：监测 end-game.png（只监测不点击，最多等10秒，超时则直接放兵）
        _wait_if_paused()
        wait_for_image('end-game.png', step_name="④监测结束战斗", timeout_sec=END_GAME_WAIT_SEC)
        time.sleep(STEP_DELAY)

        # 步骤5：选择一号兵力 (470, 896)
        _wait_if_paused()
        click_fixed_position(*TROOP1_POS)
        time.sleep(STEP_DELAY)

        # 步骤6：放置兵（长按10秒）
        _wait_if_paused()
        long_press_position(*DEPLOY_POS, hold_sec=DEPLOY_HOLD_SEC)
        time.sleep(STEP_DELAY)

        # 步骤7：等待 回营.png 并点击，之后回到步骤1
        _wait_if_paused()
        if not wait_and_click('return.png', step_name="⑦回营"):
            break
        time.sleep(STEP_DELAY)

    print("[流程] 挂机主循环已停止")


# ======================================================================
# main
# ======================================================================
def main():
    print("=" * 55)
    print("部落冲突挂机刷（进攻 → 搜索 → 放兵 → 回营 循环）")
    print("=" * 55)
    print(f"  流程：attack.png → 搜索对手(383,756) → attack2.png")
    print(f"        → 监测 end-game.png (最多{END_GAME_WAIT_SEC:.0f}s，超时直接放兵)")
    print(f"        → 选兵 {TROOP1_POS} → 长按放兵 {DEPLOY_POS} ({DEPLOY_HOLD_SEC:.0f}s)")
    print(f"        → return.png → 下一轮")
    print(f"  找图失败重试间隔：{RETRY_INTERVAL:.0f}s")
    print(f"  暂停/继续：按 P 键")
    print(f"  停止方式：Ctrl+C")
    print("-" * 55)

    # 注册 P 键暂停/继续
    try:
        keyboard.add_hotkey('p', on_press_p)
        print(f"[开关] 已绑定 P 键（按 P 暂停/继续）  当前: {'继续' if actions_enabled.is_set() else '暂停'}")
    except Exception as e:
        print(f"[开关] ✗ P 键绑定失败（可能需要管理员权限运行）：{e}")
    print("-" * 55)
    for i in range(COUNTDOWN_SEC, 0, -1):
        print(f"  {i} 秒后启动，请切到游戏窗口 ...")
        time.sleep(1)
    print("-" * 55)

    try:
        bot_loop()
    except KeyboardInterrupt:
        print("\n收到 Ctrl+C，正在停止 ...")
    finally:
        try:
            keyboard.remove_all_hotkeys()
        except Exception:
            pass
        is_running.clear()
        # 兜底释放鼠标，防止长按中途退出卡住按下状态
        try:
            pydirectinput.mouseUp(button='left')
        except Exception:
            pass
        print("程序已退出")


if __name__ == "__main__":
    main()
