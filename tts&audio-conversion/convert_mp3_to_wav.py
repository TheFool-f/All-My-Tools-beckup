import os
import subprocess

def convert_mp3_to_wav(input_dir, output_dir):
    ffmpeg_path = r'D:\program\python file\text-to-voice\GSVI_v2\ffmpeg.exe'
    
    if not os.path.exists(ffmpeg_path):
        print(f"FFmpeg不存在: {ffmpeg_path}")
        return
    
    os.makedirs(output_dir, exist_ok=True)
    
    mp3_files = [f for f in os.listdir(input_dir) if f.endswith('.mp3')]
    
    if not mp3_files:
        print("没有找到MP3文件")
        return
    
    print(f"找到 {len(mp3_files)} 个MP3文件")
    
    for mp3_file in mp3_files:
        mp3_path = os.path.join(input_dir, mp3_file)
        wav_filename = os.path.splitext(mp3_file)[0] + '.wav'
        wav_path = os.path.join(output_dir, wav_filename)
        
        print(f"\n转换: {mp3_file} -> {wav_filename}")
        
        cmd = [
            ffmpeg_path,
            '-i', mp3_path,
            '-acodec', 'pcm_s16le',
            '-ar', '16000',
            '-ac', '1',
            wav_path
        ]
        
        try:
            result = subprocess.run(cmd, capture_output=True, check=True)
            print(f"   ✅ 成功")
        except subprocess.CalledProcessError as e:
            print(f"   ❌ 失败")
            if e.stderr:
                print(f"      错误信息: {e.stderr.decode('utf-8', errors='ignore')[:200]}")

if __name__ == "__main__":
    input_dir = r'd:\program\python file\output'
    output_dir = r'd:\program\python file\little-script-tool\base64-audio\wav\wav2'
    
    print("=" * 60)
    print("批量转换MP3到WAV")
    print(f"输入目录: {input_dir}")
    print(f"输出目录: {output_dir}")
    print("=" * 60)
    
    convert_mp3_to_wav(input_dir, output_dir)
    
    print("\n转换完成！")