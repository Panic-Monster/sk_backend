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




from openpyxl import load_workbook
from zipfile import ZipFile
from io import BytesIO
import re
import tempfile
import os

def _strip_data_validation_id(xlsx_path: str) -> str:
    """
    去除所有 sheet XML 中 dataValidation 的 id 属性，必要时可移除整段 dataValidations。
    返回一个临时净化后的 xlsx 文件路径。
    """
    with open(xlsx_path, 'rb') as f:
        raw = f.read()

    z_in = ZipFile(BytesIO(raw), 'r')
    buf_out = BytesIO()
    with ZipFile(buf_out, 'w') as z_out:
        for name in z_in.namelist():
            data = z_in.read(name)
            # 仅处理工作表 XML：xl/worksheets/sheet*.xml
            if name.startswith('xl/worksheets/') and name.endswith('.xml'):
                txt = data.decode('utf-8', errors='ignore')
                # 1) 先尝试去掉 dataValidation 标签上的 id 属性（尽量保留其它验证信息）
                #   匹配类似：<dataValidation ... id="xxx" ...>
                txt_new = re.sub(r'(<\s*dataValidation\b[^>]*?)\s+id="[^"]+"', r'\1', txt, flags=re.IGNORECASE)
                # 2) 如果仍有奇怪的 dataValidations 结构导致出错，可考虑暴力移除整个块（按需启用）
                #   txt_new = re.sub(r'<\s*dataValidations\b.*?</\s*dataValidations\s*>', '', txt_new, flags=re.IGNORECASE|re.DOTALL)
                data = txt_new.encode('utf-8')
            z_out.writestr(name, data)

    z_in.close()

    # 写入临时文件
    tmp = tempfile.NamedTemporaryFile(delete=False, suffix='.xlsx')
    tmp.write(buf_out.getvalue())
    tmp.close()
    return tmp.name

def read_xlsx_v8(file_path, row_keys: list[str] | tuple[str] = (), col_keys: list[str] | tuple[str] = (), sheet_name='Sheet1'):
    """
    读取 Excel 文件，处理合并单元格，返回 List[dict]
    - 自动修复 WPS/不规范 xlsx 残留的 dataValidation id 导致的 openpyxl 解析报错
    """
    def _load(path: str):
        # 读数据用 data_only=True；如果有外链，keep_links=False 可以少踩坑
        return load_workbook(path, data_only=True, keep_links=False)

    try:
        wb = _load(file_path)
    except TypeError as e:
        # 抓住 id 相关的 DataValidation 构造异常，做一次净化再读
        if "DataValidation.__init__" in str(e) and "id" in str(e):
            fixed = _strip_data_validation_id(file_path)
            try:
                wb = _load(fixed)
            finally:
                # 清理临时文件
                try:
                    os.remove(fixed)
                except Exception:
                    pass
        else:
            raise

    ws = wb[sheet_name] if sheet_name else wb.active

    # 1) 合并单元格映射（注意 bounds 顺序是：min_row, min_col, max_row, max_col）
    merge_map = {}
    for merged_range in ws.merged_cells.ranges:
        top_left_cell = ws[merged_range.coord.split(':')[0]]
        min_row, min_col, max_row, max_col = merged_range.bounds
        for r in range(min_row, max_row + 1):
            for c in range(min_col, max_col + 1):
                merge_map[(r, c)] = top_left_cell.value

    # 2) 表头（假设在第一行）
    headers = []
    for cell in ws[1]:
        headers.append(str(cell.value).strip() if cell.value is not None else None)

    # 3) 数据行
    data = []
    for row in ws.iter_rows(min_row=2):
        # 行头（第一列）用于 row_keys 过滤
        row_header = row[0].value if row else None
        if row_keys and row_header not in row_keys:
            continue

        row_data = {}
        for idx, cell in enumerate(row):
            # 列过滤
            if col_keys and headers[idx] not in col_keys:
                continue
            value = merge_map.get((cell.row, cell.column), cell.value)
            if value is None:
                norm = None
            elif isinstance(value, (int, float)):
                norm = value
            else:
                norm = str(value).strip()
            row_data[headers[idx]] = norm
        data.append(row_data)

    return data

