# -*- coding: utf-8 -*-
from typing import Any, Dict, Iterable, List, Tuple, Union
from copy import deepcopy
from app.config.select_config import SELECT_GROUPS

Option = Union[str, int, float, Dict[str, Any]]

def _norm_text(s: Any) -> str:
    t = str(s).strip()
    return "".join(t.split()).lower()

def _opt_to_dict(key: str, opt: Option) -> Dict[str, Any]:
    return dict(opt) if isinstance(opt, dict) else {key: opt}

def _normalize_options(key: str, options: Iterable[Option]) -> List[Dict[str, Any]]:
    out, seen = [], set()
    for opt in options:
        if opt is None:
            continue
        d = _opt_to_dict(key, opt)
        d = {k: v for k, v in d.items() if v is not None and (not isinstance(v, str) or v.strip())}
        sig = tuple(sorted(d.items(), key=lambda x: x[0]))
        if sig in seen:
            continue
        seen.add(sig)
        out.append(d)
    return out

def _find_key_variant(d: Dict[str, Any], target_key: str) -> str | None:
    """在 d 的键里寻找与 target_key 等价（忽略空白、全/半角冒号差异）的键名。"""
    def _canon(k: str) -> str:
        k = k.strip()
        k = k.replace("：", ":")
        return _norm_text(k)
    tk = _canon(target_key)
    for k in d.keys():
        if _canon(k) == tk or _canon(k.rstrip(":")) == tk.rstrip(":"):
            return k
    return None

def _exclude_selected(options: List[Dict[str, Any]], key: str, selected_value: Any) -> List[Dict[str, Any]]:
    if selected_value is None or selected_value == "":
        return options[:]  # 没选则不排
    sv = _norm_text(selected_value)
    out = []
    for od in options:
        ov = od.get(key, None)
        if ov is not None and _norm_text(ov) == sv:
            continue  # 排除“全部”已选
        out.append(od)
    return out

def _remap_key(od: Dict[str, Any], from_key: str, to_key: str) -> Dict[str, Any]:
    """把 od 中 from_key 重命名为 to_key（用于输出沿用 '全部' 里的实际列名，如带全角冒号）。"""
    if from_key == to_key:
        return od
    d = dict(od)
    if from_key in d:
        d[to_key] = d.pop(from_key)
    return d

def fill_options_from_config(all_data: Dict[str, Any], scheme_type: str = None, groups=SELECT_GROUPS, label_prefix: str = "选项",
                             cleanup_existing: bool = True) -> Dict[str, Any]:
    """
    【提取阶段用】不看“全部”选择；直接按配置第 i 个，铺到 选项i。
    多个组按索引对齐合并；谁短谁就少占位。
    """
    new_all = deepcopy(all_data)
    if cleanup_existing:
        for k in list(new_all.keys()):
            if isinstance(k, str) and k.startswith(label_prefix) and k[len(label_prefix):].isdigit():
                del new_all[k]

    # 根据scheme_type筛选配置组
    filtered_groups = groups.get(scheme_type, [])
    # 每组准备好标准化 options
    per_group_opts: List[Tuple[str, List[Dict[str, Any]], str]] = []
    max_len = 0
    current_all = new_all.get("全部", {})
    for g in filtered_groups:
        key = g["key"]
        opts = _normalize_options(key, g.get("options", []))
        # 输出键名尽量沿用“全部”里的变体（例如带全角冒号）
        out_key = _find_key_variant(current_all, key) or key
        per_group_opts.append((key, opts, out_key))
        if len(opts) > max_len:
            max_len = len(opts)

    for i in range(max_len):
        slot: Dict[str, Any] = {}
        for key, opts, out_key in per_group_opts:
            if i < len(opts):
                # 重命名主键到输出键
                d = _remap_key(opts[i], key, out_key)
                # 合并到同一个选项位
                for k, v in d.items():
                    if k not in slot:
                        slot[k] = v
                    else:
                        # 同名键冲突时，后者覆盖前者（可改为保留前者）
                        slot[k] = v
        if slot:
            new_all[f"{label_prefix}{i+1}"] = slot
    return new_all

def align_options_excluding_selected(all_data: Dict[str, Any], scheme_type: str = None, groups=SELECT_GROUPS, label_prefix: str = "选项",
                                     cleanup_existing: bool = True) -> Dict[str, Any]:
    """
    【推理阶段用】从“全部”读取已选，按组各自排除已选后，按索引对齐合并到 选项1/2/…。
    - 哪组剩两个，就在 选项1/2 占两个位；
    - 哪组只剩一个，就只在 选项1 占一位；选项2不再出现该字段；
    - 输出键名沿用“全部”的真实列名（兼容全角冒号等）。
    """
    new_all = deepcopy(all_data)
    if cleanup_existing:
        for k in list(new_all.keys()):
            if isinstance(k, str) and k.startswith(label_prefix) and k[len(label_prefix):].isdigit():
                del new_all[k]

    # 根据scheme_type筛选配置组
    filtered_groups = groups.get(scheme_type, [])

    current_all = new_all.get("全部", {})
    per_group_left: List[Tuple[str, List[Dict[str, Any]], str]] = []
    max_len = 0

    for g in filtered_groups:
        key = g["key"]
        opts = _normalize_options(key, g.get("options", []))
        out_key = _find_key_variant(current_all, key) or key
        selected_value = current_all.get(out_key, current_all.get(key, None))
        left = _exclude_selected(opts, key, selected_value)  # 排除“全部”里已选
        per_group_left.append((key, left, out_key))
        if len(left) > max_len:
            max_len = len(left)

    for i in range(max_len):
        slot: Dict[str, Any] = {}
        for key, left, out_key in per_group_left:
            if i < len(left):
                d = _remap_key(left[i], key, out_key)
                for k, v in d.items():
                    if k not in slot:
                        slot[k] = v
                    else:
                        slot[k] = v
        if slot:
            new_all[f"{label_prefix}{i+1}"] = slot

    return new_all
