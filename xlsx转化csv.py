import pandas as pd
import os

# 设置原始 Excel 文件名
input_file = 'data.xlsx'  # 请确保您的 Excel 文件名叫这个，或者修改此处

try:
    print(f"正在读取 {input_file}，这可能需要几秒钟...")
    # 读取 Excel 文件中的所有工作表
    xls = pd.ExcelFile(input_file)

    # 获取文件名（不含扩展名），用于生成输出文件名
    base_name = os.path.splitext(input_file)[0]

    print(f"检测到 {len(xls.sheet_names)} 个工作表，开始转换...")

    for sheet_name in xls.sheet_names:
        # 读取单个工作表
        df = pd.read_excel(xls, sheet_name=sheet_name)

        # 构建新的 CSV 文件名，格式例如： "data - 北京.csv"
        # 这种格式符合之前计算器脚本的读取规则
        output_filename = f"{base_name} - {sheet_name}.csv"

        # 保存为 CSV，确保编码为 utf-8-sig (防止中文乱码)
        df.to_csv(output_filename, index=False, encoding='utf-8-sig')
        print(f"✅ 已保存: {output_filename}")

    print("\n🎉 所有工作表已转换完毕！现在可以运行计算器脚本了。")

except FileNotFoundError:
    print(f"❌ 错误: 找不到文件 '{input_file}'。请将您的 Excel 文件放入此目录并重命名。")
except Exception as e:
    print(f"❌ 发生错误: {e}")