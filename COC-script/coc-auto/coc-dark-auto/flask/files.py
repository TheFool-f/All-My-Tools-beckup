# 文件操作模块
## 加载数据（工具函数）load_data()
## 保存数据（工具函数）save_data()
## 新建/更新项目（功能函数）edit_project(item)
## 删除项目（功能函数）remove_project(name)
## 设置建筑单位卡片位置（功能函数）set_builder_troop_card_pos(pos)
## 设置首页单位卡片位置（功能函数）set_home_troop_card_pos(pos)



import os
import json
###########################
root_dir = os.path.dirname(os.path.abspath(__file__))
data_file = os.path.join(root_dir, "data.json")


# 加载数据（工具函数）
def load_data():
    with open(data_file, "r", encoding="utf-8") as f:
        data = json.load(f)
        return data

#更新项目（功能函数）
def edit_project(item):
    with open(data_file, "r", encoding="utf-8") as f:
        data = json.load(f)
        set_builder_troop_card_pos = data["builder_troop_card_pos"]
        set_home_troop_card_pos = data["home_troop_card_pos"]
        data.pop("builder_troop_card_pos")
        data.pop("home_troop_card_pos") 
        project = data

        try:
            project.update(item)
            all_data = {
                "builder_troop_card_pos": set_builder_troop_card_pos,
                "home_troop_card_pos": set_home_troop_card_pos,
                **project
            }
            with open(data_file, "w", encoding="utf-8") as f:
                json.dump(all_data, f, ensure_ascii=False, indent=4)
            
        except:
            print("error:\n", item,"\n上文新数据更新缓存失败")
#新建项目（功能函数）
def add_project(item):

    try:
        description = input("请输入项目描述:")
        project.update(item)

    except:
        print("error:\n", item,"\n新建项目失败")
# 删除项目（功能函数）
def remove_project(name):

    if name not in project.keys():
        print("error:\n", name,"\n项目不存在")
        return
    try:
        project.pop(name)

    except:
        print("error:\n", name,"\n删除项目失败")

def set_builder_troop_card_pos(new_pos):
    with open(data_file, "r", encoding="utf-8") as f:
        data = json.load(f)
        builder_troop_card_pos = new_pos["builder_troop_card_pos"]
        home_troop_card_pos = data["home_troop_card_pos"]
        data.pop("builder_troop_card_pos")
        data.pop("home_troop_card_pos") 
        project = data
    with open(data_file, "w", encoding="utf-8") as f:
        all_data = {
            "builder_troop_card_pos": builder_troop_card_pos,
            "home_troop_card_pos": home_troop_card_pos,
            **project
        }
        json.dump(all_data, f, ensure_ascii=False, indent=4)
        
def set_home_troop_card_pos(new_pos):
    with open(data_file, "r", encoding="utf-8") as f:
        data = json.load(f)
        builder_troop_card_pos = data["builder_troop_card_pos"]
        home_troop_card_pos = new_pos["home_troop_card_pos"]
        data.pop("builder_troop_card_pos")
        data.pop("home_troop_card_pos") 
        project = data
    with open(data_file, "w", encoding="utf-8") as f:
        all_data = {
            "builder_troop_card_pos": builder_troop_card_pos,
            "home_troop_card_pos": home_troop_card_pos,
            **project
        }
        json.dump(all_data, f, ensure_ascii=False, indent=4)