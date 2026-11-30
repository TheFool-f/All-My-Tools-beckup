from docx2pdf import convert
import os

###############################
'''
你真有耐心，
这个也要翻看一下吗？
doge

'''
###############################
docx_file = r"D:\找工作！！！！！！！！！！！！！！！！！\Python.docx"
# 获取当前工作目录
current_dir = os.getcwd()
print(f"当前工作目录：{current_dir}")
# 拼接输出pdf完整路径
base_name = os.path.splitext(os.path.basename(docx_file))[0]
output_pdf = os.path.join(current_dir+r"\word-to-pdf\output", f"{base_name}.pdf")

convert(docx_file, output_pdf)
print(f"转换完成，文件输出：{output_pdf}")
