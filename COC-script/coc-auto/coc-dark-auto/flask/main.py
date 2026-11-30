import os
from pdb import post_mortem
from pydoc import describe
import json
import flask


import position#(自定义库)get获取鼠标位置和像素颜色
import files#(自定义库)文件操作模块
import action#(自定义库)操作模块



############全局配置##############




###############################

builder_troop_card_pos = []
home_troop_card_pos = []
project={}

###########################
root_dir = os.path.dirname(os.path.abspath(__file__))
data_file = os.path.join(root_dir, "data.json")

# ============ 服务器启动 ============

app = flask.Flask(__name__)
@app.route("/")
def index():
    return flask.render_template("index.html")
@app.route("/load_data")
def load_data():
    #print("load_data:",files.load_data())
    return files.load_data()

@app.route("/get_position")
def get_position():
    return position.get()

@app.route("/set_builder_troop_card_pos", methods=["POST"])
def set_builder_troop_card_pos():
    data = flask.request.get_json()

    files.set_builder_troop_card_pos(data)
    return flask.jsonify({"ok": True})
@app.route("/set_home_troop_card_pos", methods=["POST"])
def set_home_troop_card_pos():
    data = flask.request.get_json()
    files.set_home_troop_card_pos(data)
    return flask.jsonify({"ok": True})

@app.route("/edit_project", methods=["POST"])
def edit_project():
    data = flask.request.get_json()
    print("="*20)
    print("api get :",data)
    print("="*20)
    files.edit_project(data)
    return flask.jsonify({"ok": True})


@app.route("/run_attack")
def run_attack():
    action.auto_attack()
    return flask.jsonify({"ok": True})
if __name__ == "__main__":
    app.run(host="127.0.0.1", port=5000, debug=True)
'''
# ============ 测试主函数 ============
project, builder_troop_card_pos, home_troop_card_pos = files.load_data()
print("raw_data:",project, builder_troop_card_pos, home_troop_card_pos)

for name in project.keys():
    positions = project[name]["position"]
    print("name:",name)
    print("positions:")
    for position in positions:
        print(position)
    print("="*20)


test3 = {
    "test3": {
        "position": [
            {
                "description":"attack",
                "x":100,
                "y":100,
                "rgb":[255,0,0]
            },
            {
                "description":"attack2",
                "x":200,
                "y":200,
                "rgb":[0,255,0]
            }
        ]
    }
}


#edit_project(test3)
#files.remove_project("test3")
#position = get_position.get()
#print(position)
'''