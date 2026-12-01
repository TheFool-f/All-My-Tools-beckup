#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# @Author : iflytek

import requests
import json
import base64
import hashlib
import time
from urllib.parse import urlencode
import hmac
from datetime import datetime
from wsgiref.handlers import format_date_time
from time import mktime
import sys
import os
import settings

class TestTask():

    def __init__(self):
        self.host = HOST
        self.app_id = APP_ID
        self.api_key = API_KEY
        self.api_secret = API_SECRET

    # 生成鉴权的url
    def assemble_auth_url(self, path):
        params = self.assemble_auth_params(path)
        # 请求地址
        request_url = "http://" + self.host + path
        # 拼接请求地址和鉴权参数，生成带鉴权参数的url
        auth_url = request_url + "?" + urlencode(params)
        return auth_url

    # 生成鉴权的参数
    def assemble_auth_params(self, path):
        # 生成RFC1123格式的时间戳
        format_date = format_date_time(mktime(datetime.now().timetuple()))
        # 拼接字符串
        signature_origin = "host: " + self.host + "\n"
        signature_origin += "date: " + format_date + "\n"
        signature_origin += "POST " + path + " HTTP/1.1"
        # 进行hmac-sha256加密
        signature_sha = hmac.new(self.api_secret.encode('utf-8'), signature_origin.encode('utf-8'),
                                 digestmod=hashlib.sha256).digest()
        signature_sha = base64.b64encode(signature_sha).decode(encoding='utf-8')
        # 构建请求参数
        authorization_origin = 'api_key="%s", algorithm="%s", headers="%s", signature="%s"' % (
            self.api_key, "hmac-sha256", "host date request-line", signature_sha)
        # 将请求参数使用base64编码
        authorization = base64.b64encode(authorization_origin.encode('utf-8')).decode(encoding='utf-8')
        # 将请求的鉴权参数组合为字典
        params = {
            "host": self.host,
            "date": format_date,
            "authorization": authorization
        }
        return params

    # 创建任务
    def test_create(self, text):
        # 创建任务的路由
        create_path = "/v1/private/dts_create"
        # 拼接鉴权参数后生成的url
        auth_url = self.assemble_auth_url(create_path)
        # 合成文本
        encode_str = base64.encodebytes(text.encode("UTF8"))
        txt = encode_str.decode()
        # 请求头
        headers = {'Content-Type': 'application/json'}
        # 请求参数，字段具体含义见官网文档：https://aidocs.xfyun.cn/docs/dts/%E6%8E%A5%E5%8F%A3%E5%8D%8F%E8%AE%AEv3.html
        data = {
            "header": {
                "app_id": self.app_id,
                # "callback_url": "",
                # "request_id": ""
            },
            "parameter": {
                "dts": {
                    "vcn": "x4_xiaoguo",#请先在控制台开通明哥发音人权限
                    "language": "zh",
                    "speed": 50,
                    "volume": 50,
                    "pitch": 50,
                    "rhy": 1,
                    "bgs": 0,
                    "reg": 0,
                    "rdn": 0,
                    "scn": 0,
                    "audio": {
                        "encoding": "lame", # 下方下载的文件后缀需要保持一致
                        "sample_rate": 16000,
                        "channels": 1,
                        "bit_depth": 16,
                        "frame_size": 0
                    },
                    "pybuf": {
                        "encoding": "utf8",
                        "compress": "raw",
                        "format": "plain"
                    }
                }
            },
            "payload": {
                "text": {
                    "encoding": "utf8",
                    "compress": "raw",
                    "format": "plain",
                    "text": txt
                }
            },
        }
        try:
            print("创建任务请求参数:", json.dumps(data))
            res = requests.post(url=auth_url, headers=headers, data=json.dumps(data))
            res = json.loads(res.text)
            return res
        except Exception as e:
            print("创建任务接口调用异常，错误详情:%s" % e)
            sys.exit(1)

    # 查询任务
    def test_query(self, task_id):
        # 查询任务的路由
        query_path = "/v1/private/dts_query"
        # 拼接鉴权参数后生成的url
        auth_url = self.assemble_auth_url(query_path)
        # 请求头
        headers = {'Content-Type': 'application/json'}
        # 请求参数，字段具体含义见官网文档：https://aidocs.xfyun.cn/docs/dts/%E6%8E%A5%E5%8F%A3%E5%8D%8F%E8%AE%AEv3.html
        data = {
            "header": {
                "app_id": self.app_id,
                "task_id": task_id
            }
        }
        try:
            print("\n查询任务请求参数:",json.dumps(data))
            res = requests.post(url=auth_url, headers=headers, data=json.dumps(data))
            res = json.loads(res.text)
            return res
        except Exception as e:
            print("查询任务接口调用异常，错误详情:%s" % e)
            sys.exit(1)


# 创建任务
def do_create(text):
    # 调用创建任务接口
    test_task = TestTask()
    create_result = test_task.test_create(text)
    print("create_response:",json.dumps(create_result))
    # 创建任务接口返回状态码
    code = create_result.get('header', {}).get('code')
    # 状态码为0，创建任务成功，打印task_id, 用于后续查询任务
    if code == 0:
        task_id = create_result.get('header', {}).get('task_id')
        print("创建任务成功，task_id: %s" % task_id)
        return task_id
    # 状态码非0，创建任务失败, 相关错误码参考官网文档：https://aidocs.xfyun.cn/docs/dts/%E6%8E%A5%E5%8F%A3%E5%8D%8F%E8%AE%AEv3.html
    else:
        print("创建任务失败，返回状态码: %s" % code)

# 查询任务
def do_query(task_id):
    test_task = TestTask()
    # 这里循环调用查询结果，当task_status状态为'5'（即大文本合成任务完成）时停止循环，循环次数和sleep时间可酌情定义
    for i in range(9):
        # 等待1秒
        time.sleep(1)
        # 调用查询任务接口
        query_result = test_task.test_query(task_id)
        print("query_response:",json.dumps(query_result))
        # 查询任务接口返回状态码
        code = query_result.get('header', {}).get('code')
        # 状态码为0，查询任务成功
        if code == 0:
            # 任务状态码：1-任务创建成功 2-任务派发失败 4-结果处理中 5-结果处理完成
            task_status = query_result.get('header', {}).get('task_status')
            if task_status == '5':
                audio = query_result.get('payload', {}).get('audio').get('audio')
                # base64解码audio，打印下载链接
                decode_audio = base64.b64decode(audio)
                print("查询任务成功，音频下载链接: %s" % decode_audio.decode())
                return decode_audio
                break
            else:
                print("第%s次查询，处理未完成，任务状态码:%s" % (i + 1, task_status))
        else:
            print("查询任务失败，返回状态码: %s" % code)
            sys.exit(1)



if __name__ == "__main__":
    # 1、用户参数，相关参数注意修改
    HOST = settings.HOST
    APP_ID = settings.APP_ID
    API_KEY = settings.API_KEY
    API_SECRET = settings.API_SECRET

    # 2、文本列表
    TEXT_LIST = [
        "此为青花写意荷塘鱼纹罐，器型敞口鼓腹，线条圆润饱满，兼具实用与陈设价值。罐身以写意笔法绘荷叶、荷花、游鱼与水草，青花发色层次丰富，浓淡过渡自然，笔墨意趣盎然。游鱼姿态灵动，荷花荷叶舒展，寓意“连年有余、清雅高洁”。整体构图疏密有致，将国画意境与青花工艺完美结合，是传统青花中“文人写意、意境深远”风格的体现。",
        "此为青花花鸟纹盖罐，器型直口丰肩、鼓腹圈足，配带宝珠钮的盔形盖，端庄大气。罐身绘青花花鸟纹饰，以写意笔法绘牡丹、翠竹与禽鸟，构图饱满舒展，青花发色层次分明，浓淡过渡自然。纹饰寓意富贵吉祥，边饰与主纹呼应，整体风格规整雅致，体现了传统青花瓷器的装饰美学与吉祥文化内涵，兼具实用与陈设价值。",
        "此为青花折枝花果纹梅瓶，小口丰肩、瘦底圈足，器型挺拔隽秀，是传统瓷器经典器型。瓶身绘折枝石榴、牡丹等花果纹饰，布局疏朗有致，青花发色明快纯正，枝叶与果实刻画细腻。纹饰寓意多子多福、富贵吉祥，边饰与主纹层次分明，整体构图主次清晰，体现了青花瓷器的工整雅致风格，兼具实用与陈设价值。",
        "此为青花云龙纹梅瓶，小口丰肩、瘦底圈足，器型挺拔端庄。瓶腹绘青花云龙纹，龙纹矫健威猛，穿梭于祥云之间，鳞甲刻画细密清晰，尽显威严气势。青花发色浓艳明快，层次分明，边饰仰莲瓣纹与主纹呼应，整体构图饱满规整，体现了传统青花瓷器的雄浑大气风格，兼具实用与陈设价值。",
        "此为青花缠枝花卉纹罐，直口丰肩、鼓腹圈足，器型敦厚饱满。罐身绘青花缠枝莲纹，枝蔓缠绕流畅，花朵饱满舒展，寓意生生不息、富贵绵长。纹饰以青花料绘制，发色层次丰富，浓淡过渡自然，边饰与主纹呼应，整体构图饱满规整，体现了传统青花瓷器的雅致风格，兼具实用与陈设价值。",
        "此为青花人物纹赏瓶，撇口长颈、溜肩鼓腹，器型隽秀端庄。瓶身绘青花人物纹饰，以写意笔法刻画人物形象，笔墨意趣盎然，青花发色层次丰富，浓淡过渡自然。纹饰主题清晰，构图疏密有致，将传统人物故事与青花工艺结合，体现了传统青花瓷器的文人写意风格，兼具实用与陈设价值。",
        "此为青花竹石芭蕉纹玉壶春瓶，撇口细颈、垂腹圈足，器型线条柔美流畅，是传统瓷器经典器型。瓶身绘青花竹石芭蕉纹饰，以写实笔法绘芭蕉、翠竹、山石，构图疏朗雅致，青花发色层次分明，浓淡过渡自然。纹饰寓意清雅高洁，整体风格隽秀端庄，体现了传统青花瓷器的文人审美意趣，兼具实用与陈设价值。",
        "此为青花梅花纹赏瓶，撇口长颈、溜肩鼓腹，器型规整端庄。瓶身绘青花梅花纹饰，枝干苍劲，花朵饱满，以写意笔法表现梅花的清雅傲骨，青花发色层次丰富，浓淡过渡自然。整体构图疏密有致，将文人意趣与青花工艺结合，体现了传统青花瓷器的写意风格，兼具实用与陈设价值。",
        "此为青花凤纹缸，敞口鼓腹、圈足，器型敦厚饱满。缸身绘青花凤纹，凤鸟姿态灵动，穿梭于祥云之间，寓意吉祥富贵。纹饰以青花料绘制，发色层次丰富，浓淡过渡自然，边饰与主纹呼应，整体构图饱满规整，体现了传统青花瓷器的雄浑大气风格，兼具实用与陈设价值。",
        "此为青花折枝花果纹梅瓶，小口丰肩、瘦底圈足，器型挺拔隽秀。瓶身绘青花折枝桃纹，枝叶舒展，果实饱满，寓意多福多寿。纹饰布局疏朗有致，青花发色明快纯正，边饰仰莲瓣纹层次分明，整体构图主次清晰，体现了青花瓷器的工整雅致风格，兼具实用与陈设价值。",
    ]

    # 3、创建输出目录
    output_dir = "output"
    os.makedirs(output_dir, exist_ok=True)
    print(f"输出目录: {os.path.abspath(output_dir)}")
    
    # 4、批量处理文本
    success_count = 0
    fail_count = 0
    
    for index, text in enumerate(TEXT_LIST):
        print(f"\n{'='*60}")
        print(f"处理第 {index+1}/{len(TEXT_LIST)} 条文本")
        print(f"文本内容: {text[:30]}...")
        print('='*60)
        
        # 创建任务
        task_id = do_create(text)
        
        if not task_id:
            print(f"第 {index+1} 条文本创建任务失败")
            fail_count += 1
            continue
        
        # 查询任务
        query_result = do_query(task_id)
        
        if not query_result:
            print(f"第 {index+1} 条文本查询任务失败")
            fail_count += 1
            continue
        
        # 下载音频
        try:
            f = requests.get(query_result.decode())
            safe_text = text[:10].replace('/', '_').replace('\\', '_').replace(':', '_')
            timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
            filename = f"{index+1}_{safe_text}_{timestamp}.mp3"
            filepath = os.path.join(output_dir, filename)
            with open(filepath, "wb") as code:
                code.write(f.content)
            print(f"\n音频保存成功: {filepath}")
            success_count += 1
        except Exception as e:
            print(f"下载音频失败: {e}")
            fail_count += 1
        
        time.sleep(2)
    
    print(f"\n{'='*60}")
    print(f"处理完成！成功: {success_count}, 失败: {fail_count}")