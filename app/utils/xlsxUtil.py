from openpyxl import load_workbook

# 读取xlsx
def read_xlsx(file_path, row_keys: list[str] | tuple[str] = [], col_keys: list[str] | tuple[str] = [], sheet_name='Sheet1'):
    """
    读取 Excel 文件，处理合并单元格，返回 List[dict]
    :param file_path: Excel 文件路径
    :param sheet_name: 指定 Sheet 名称（默认第一个 Sheet）
    :return: List[dict]（表头为 key，对应列为 value）
    """
    # 加载工作簿和 Sheet
    wb = load_workbook(file_path, data_only=True)
    ws = wb[sheet_name] if sheet_name else wb.active

    # 1. 获取所有合并单元格的映射关系
    merge_map = {}
    for merged_range in ws.merged_cells.ranges:
        top_left_cell = ws[merged_range.coord.split(':')[0]]  # 合并区域的左上角单元格
        # min_row, min_col, max_row, max_col = merged_range.bounds  # 合并区域边界
        min_col, min_row, max_col, max_row = merged_range.bounds  # 合并区域边界
        for row in range(min_row, max_row + 1):
            for col in range(min_col, max_col + 1):
                merge_map[(row, col)] = top_left_cell.value  # 记录每个位置应填充的值

    # 2. 读取表头（第一行）
    headers = []
    for cell in ws[1]:  # 假设表头在第一行
        header = str(cell.value).strip() if cell.value is not None else None
        headers.append(header)

    row_header = None
    # 3. 读取数据行（从第二行开始）
    data = []
    for row in ws.iter_rows(min_row=2):
        row_data = {}
        row_header = next(iter(row)).value
        if row_keys and row_header not in row_keys:
                continue
        for idx, cell in enumerate(row):
            if col_keys and headers[idx] not in col_keys:
                continue
            # 处理合并单元格：如果是合并区域，取左上角的值
            value = merge_map.get((cell.row, cell.column), cell.value)
            value = None if value is None else value if isinstance(value, int) or isinstance(value, float) else str(value).strip()
            # 值进行格式化
            row_data[headers[idx]] = value
        data.append(row_data)
    return data