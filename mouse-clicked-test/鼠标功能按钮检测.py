import sys
from pynput import mouse

def on_click(x, y, button, pressed):
    """鼠标按键点击事件处理"""
    action = "按下" if pressed else "释放"
    
    # 识别不同的鼠标按键
    button_name = str(button)
    
    # 为罗技G502的特殊按键提供更友好的名称
    if button_name == "Button.left":
        button_name = "左键"
    elif button_name == "Button.right":
        button_name = "右键"
    elif button_name == "Button.middle":
        button_name = "中键(滚轮按下)"
    elif button_name == "Button.x1":
        button_name = "侧键前(Back)"
    elif button_name == "Button.x2":
        button_name = "侧键后(Forward)"
    elif button_name == "Button(6)":
        button_name = "侧键(基准灵敏度)"
    elif button_name == "Button(7)":
        button_name = "灵敏度调节+(DPI+)"
    elif button_name == "Button(8)":
        button_name = "灵敏度调节-(DPI-)"
    elif "Button" in button_name:
        # 捕获其他可能的按键
        button_name = f"特殊按键: {button_name}"
    
    print(f"鼠标{action}: {button_name} 位置: ({x}, {y})")

def on_scroll(x, y, dx, dy):
    """鼠标滚轮事件处理"""
    direction = ""
    if dy > 0:
        direction = "向上滚动"
    elif dy < 0:
        direction = "向下滚动"
    
    if dx != 0:
        # 左右滚动
        scroll_dir = "向右滚动" if dx > 0 else "向左滚动"
        print(f"鼠标{scroll_dir} 位置: ({x}, {y})")
    
    if dy != 0:
        print(f"鼠标{direction} 位置: ({x}, {y})")

def main():
    print("罗技G502鼠标按键检测程序")
    print("正在监听所有鼠标事件...")
    print("按下Ctrl+C退出程序")
    
    # 创建鼠标监听器
    with mouse.Listener(
            on_click=on_click,
            on_scroll=on_scroll) as listener:
        try:
            listener.join()
        except KeyboardInterrupt:
            print("\n程序已退出")
            sys.exit(0)

if __name__ == "__main__":
    main()
    