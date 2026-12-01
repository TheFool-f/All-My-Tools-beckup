import base64
import os
import subprocess

def convert_base64_to_wav(base64_file, output_wav):
    ffmpeg_path = r'D:\program\python file\text-to-voice\GSVI_v2\ffmpeg.exe'
    
    if not os.path.exists(ffmpeg_path):
        print(f"FFmpeg路径不存在: {ffmpeg_path}")
        return False
    
    if not os.path.exists(base64_file):
        print(f"base64文件不存在: {base64_file}")
        return False
    
    print(f"读取base64文件: {base64_file}")
    with open(base64_file, 'r', encoding='utf-8') as f:
        base64_data = f.read().strip()
    
    print(f"base64数据长度: {len(base64_data)} 字符")
    
    print("解码base64数据...")
    pcm_data = base64.b64decode(base64_data)
    print(f"解码后的PCM数据大小: {len(pcm_data)} 字节")
    
    temp_pcm = 'temp_audio.pcm'
    with open(temp_pcm, 'wb') as f:
        f.write(pcm_data)
    
    cmd = [
        ffmpeg_path,
        '-f', 's16le',
        '-ar', '16000',
        '-ac', '1',
        '-i', temp_pcm,
        '-c:a', 'pcm_s16le',
        output_wav
    ]
    
    print(f"转换为WAV文件: {output_wav}")
    
    try:
        result = subprocess.run(cmd, capture_output=False, check=True)
        print("转换成功！")
        return True
    except subprocess.CalledProcessError as e:
        print(f"转换失败，返回码: {e.returncode}")
        return False
    finally:
        if os.path.exists(temp_pcm):
            os.remove(temp_pcm)

if __name__ == "__main__":
    base64_file = r'd:\program\python file\little-script-tool\base64-audio\base64.txt'
    output_wav = r'd:\program\python file\little-script-tool\base64-audio\output.wav'
    
    convert_base64_to_wav(base64_file, output_wav)