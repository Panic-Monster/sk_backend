import subprocess

def main():
    filename = 'requirements.txt'

    # 执行 conda list 命令
    result = subprocess.run(["conda", "list"], capture_output=True, text=True)
    if result.returncode != 0:
        raise Exception("Command failed with return code:", result.returncode)

    # 按行分割输出
    lines = result.stdout.strip().split('\n')

    # 提取有用信息
    extracted_data = []
    special_modules = ['pandas', 'requests']

    for line in lines:
        parts = line.split()
        if not parts or parts[0].startswith("#"):
            continue  # 跳过空行或注释行
        if parts[0] in special_modules:
            extracted_data.append((parts[0], parts[1]))
        elif len(parts) >= 4 and parts[3] == 'pypi':
            extracted_data.append((parts[0], parts[1]))

    # 写入 requirements.txt
    with open(filename, "w") as f:
        for name, version in extracted_data:
            f.write(f"{name}=={version}\n")

if __name__ == "__main__":
    main()
