## 获取鼠标位置和像素颜色
## get_position()
## return:  [x, y, [r, g, b]]



from pynput import mouse
import ctypes

user32 = ctypes.windll.user32
gdi32 = ctypes.windll.gdi32

def get_pixel(x, y):
    hdc = user32.GetDC(None)
    c = gdi32.GetPixel(hdc, x, y)
    user32.ReleaseDC(None, hdc)
    r = c & 0xFF
    g = (c >> 8) & 0xFF
    b = (c >> 16) & 0xFF
    return [r, g, b]

def get():
    """
    启动鼠标监听，等待鼠标左键按下，捕获一次坐标+像素RGB
    :return: tuple (x, y, [r, g, b])
    """
    result = None

    def on_click(x, y, button, pressed):
        nonlocal result
        if button == mouse.Button.left and pressed:
            rgb = get_pixel(x, y)
            result = [x, y, rgb]
            return False

    with mouse.Listener(on_click=on_click) as listener:
        listener.join()

    return result




