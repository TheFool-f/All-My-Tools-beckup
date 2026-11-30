import tkinter as tk
from tkinter import ttk

# 示例数据
data = {
    "builder_troop_card_pos": [
        [100, 100],
        [200, 200]
    ],
    "home_troop_card_pos": [
        [300, 300],
        [400, 400]
    ],
    "test1": {
        "position": [
            {"description": "attack", "x": 100, "y": 100, "rgb": [255, 0, 0]},
            {"description": "attack2", "x": 200, "y": 200, "rgb": [0, 255, 0]}
        ]
    },
    "test2": {
        "position": [
            {"description": "attack", "x": 100, "y": 100, "rgb": [255, 0, 0]},
            {"description": "attack2", "x": 200, "y": 200, "rgb": [0, 255, 0]}
        ]
    }
}


class CocConfigViewer:
    def __init__(self, root):
        self.root = root
        self.root.title("COC配置预览")
        self.root.geometry("750x520")
        self.data = data

        # 滚动容器
        self.main_frame = ttk.Frame(root)
        self.main_frame.pack(fill="both", expand=True, padx=10, pady=10)

        self.canvas = tk.Canvas(self.main_frame)
        self.scrollbar = ttk.Scrollbar(self.main_frame, orient="vertical", command=self.canvas.yview)
        self.scroll_frame = ttk.Frame(self.canvas)

        self.scroll_frame.bind("<Configure>", self._on_frame_config)
        self.canvas.create_window((0, 0), window=self.scroll_frame, anchor="nw")
        self.canvas.configure(yscrollcommand=self.scrollbar.set)

        self.canvas.pack(side="left", fill="both", expand=True)
        self.scrollbar.pack(side="right", fill="y")

        # 初始渲染
        self.render()

    def _on_frame_config(self, event):
        self.canvas.configure(scrollregion=self.canvas.bbox("all"))

    def clear_all(self):
        # 清空滚动区域所有子组件
        for widget in self.scroll_frame.winfo_children():
            widget.destroy()

    def render(self):
        self.clear_all()
        # 全局配置
        ttk.Label(self.scroll_frame, text="===== 全局坐标配置 =====", font=("SimHei",12,"bold")).pack(anchor="w", pady=(0,5))
        ttk.Label(self.scroll_frame, text=f"builder_troop_card_pos: {self.data['builder_troop_card_pos']}").pack(anchor="w")
        ttk.Label(self.scroll_frame, text=f"home_troop_card_pos: {self.data['home_troop_card_pos']}").pack(anchor="w", pady=(0,10))

        # 动态遍历所有key，自动提取全部test开头项，数量不限 test1 test2 test3 testxxx
        for key, value in self.data.items():
            if not key.startswith("test"):
                continue
            # test标题
            ttk.Label(self.scroll_frame, text=f"----- {key} -----", font=("SimHei",11,"bold")).pack(anchor="w", pady=(8,3))
            # 遍历该test下所有position点位
            for point in value["position"]:
                line_frm = ttk.Frame(self.scroll_frame)
                line_frm.pack(anchor="w", pady=2)
                r,g,b = point["rgb"]
                color_hex = f"#{r:02x}{g:02x}{b:02x}"
                color_box = tk.Label(line_frm, bg=color_hex, width=3, height=1, relief="solid")
                color_box.pack(side="left", padx=(0,8))
                txt = f"desc:{point['description']} | x:{point['x']}, y:{point['y']} | rgb:{point['rgb']}"
                ttk.Label(line_frm, text=txt).pack(side="left")

    def update_data(self, new_data):
        """外部调用：传入新data，刷新界面"""
        self.data = new_data
        self.render()


if __name__ == "__main__":
    root = tk.Tk()
    app = CocConfigViewer(root)
    root.mainloop()
