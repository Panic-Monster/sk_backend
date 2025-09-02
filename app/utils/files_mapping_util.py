from pathlib import Path

def attach_display_names(file_infos: list[dict], metadata: dict | None):
    """
    给 file_infos[i] 增加 '__display_filename' 字段，优先使用 metadata.filesInfo[].originalName
    映射关系：storedName（UUID文件名） → originalName（原始文件名）
    """
    if not metadata:
        return file_infos

    infos = (metadata or {}).get("filesInfo") or []
    # 建立几类 key 的索引，尽量稳妥命中
    by_stored = {}
    for it in infos:
        stored = (it.get("storedName") or "").strip()
        orig   = (it.get("originalName") or "").strip()
        if stored and orig:
            by_stored[stored] = orig
            by_stored[Path(stored).name] = orig  # 以防传全路径

        url = (it.get("fileUrl") or "").strip()
        if url:
            by_stored[Path(url).name] = orig  # 以 URL basename 命中

    # 给每个文件加上 __display_filename（不改原 filename）
    for f in file_infos or []:
        raw = (f.get("filename") or "").strip()
        base = Path(raw).name
        disp = by_stored.get(raw) or by_stored.get(base) or raw
        f["__display_filename"] = disp

    return file_infos
