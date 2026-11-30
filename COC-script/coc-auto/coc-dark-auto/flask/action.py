import os
import json
from tracemalloc import start
import position
import pyautogui
import time
root_dir = os.path.dirname(os.path.abspath(__file__))
data_file = os.path.join(root_dir, "data.json")

def click(position):
    for i in range(3):
        try:
            pyautogui.click(position)
            break
        except:
            print("click error")
            time.sleep(1)

def auto_attack():
    with open(data_file, "r", encoding="utf-8") as f:
        data = json.load(f)
        builder_troop_card_pos = data["builder_troop_card_pos"]
        data.pop("builder_troop_card_pos")
        data.pop("home_troop_card_pos") 
        project = data
        test1 = []
        test2 = []
        for item in project["test1"][position]:

            test1 = test1.append([item["x"], item["y"]])
        for item in project["test2"][position]:
            test2 = test2.append([item["x"], item["y"]])
        print("test1:",test1)
        print("test2:",test2)

        click(test1[0])

        click(test1[1])
        for i in range(4):
            if get_pixel(test1[2]) == project["test1"][position][2]["rgb"]:
                #滑动屏幕到角落
                startx= project["test2"][position][2]["x"]
                starty= project["test2"][position][2]["y"]
                endx= project["test2"][position][3]["x"]
                endy= project["test2"][position][3]["y"]
                pyautogui.moveTo((startx, starty))
                pyautogui.mouseDown()
                pyautogui.moveTo((endx, endy))
                pyautogui.mouseUp()
                time.sleep(1)
                break
            else:
                print("等待中")
                time.sleep(1)
