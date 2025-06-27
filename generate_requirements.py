import subprocess

filename = 'requirements.txt'

# 执行命令并捕获输出
result = subprocess.run(["conda", "list"], capture_output=True, text=True)
if result.returncode != 0:
    raise Exception("Command failed with return code:", result.returncode)

# result.stdout
# result.stderr

# 按行分割成列表
lines = result.stdout.strip().split('\n')

# 存储提取结果的列表
extracted_data = []
special_modules = ['pandas', 'requests']

# 遍历每一行并提取前两项
for line in lines:
    parts = line.split()  # 使用空格分割
    if parts[0] in special_modules:
        extracted_data.append((parts[0], parts[1]))
    elif len(parts) >= 4 and 'pypi' == parts[3]:  # 检查是否至少有两项
        extracted_data.append((parts[0], parts[1]))
        
with open(filename, "w") as f:
    for item in extracted_data:
        f.write(f"{item[0]}=={item[1]}\n")