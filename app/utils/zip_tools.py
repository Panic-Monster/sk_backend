# utils/zip_tools.py
import io, zipfile, mimetypes, os, uuid
from pathlib import Path
from typing import List
from werkzeug.datastructures import FileStorage


from owl_common.utils import FileUploadUtil


def handle_zip_upload(fs_zip: FileStorage, base_dir: str) -> List[dict]:
    MAX_FILES = 20
    MAX_TOTAL_UNZIPPED = 300 * 1024**2
    ALLOWED_EXTS = {"doc", "docx", "pdf", "xlsx", "xls", "pptx", "ppt"}

    fs_zip.stream.seek(0)
    zip_bytes = fs_zip.read()
    results: List[dict] = []

    with zipfile.ZipFile(io.BytesIO(zip_bytes)) as zf:
        infos = zf.infolist()
        if len(infos) > MAX_FILES:
            raise Exception(f"压缩包内文件数过多（上限 {MAX_FILES}）")
        total_unzipped = 0
        for zi in infos:
            if zi.is_dir() or zi.file_size == 0:
                continue
            total_unzipped += zi.file_size
            if total_unzipped > MAX_TOTAL_UNZIPPED:
                raise Exception("压缩包解压后的总体积超过限制")

            raw_name = (zi.filename or "").replace("\\", "/")
            safe_name = os.path.basename(raw_name).strip()
            if not safe_name:
                continue
            try:
                safe_name = safe_name.encode("cp437").decode("utf-8")
            except Exception:
                pass

            ext = Path(safe_name).suffix.lstrip(".").lower()
            if ext not in ALLOWED_EXTS:
                continue

            with zf.open(zi, "r") as f:
                data = f.read()
            buf = io.BytesIO(data); buf.seek(0)

            inner_fs = FileStorage(
                stream=buf,
                filename=safe_name,
                content_type=mimetypes.guess_type(safe_name)[0] or "application/octet-stream",
            )

           
            # processed_file, processed_filename = process_upload_file(inner_fs)
            resource_path = FileUploadUtil.upload_v2(inner_fs, base_dir)

            basename = resource_path.rsplit("/", 1)[-1]
            desc = basename.rsplit(".", 1)[0]
            results.append({
                "url": resource_path,
                "name": safe_name,
                "desc": desc,
                "id": str(uuid.uuid4()),
                "ext": Path(basename).suffix.lstrip(".").lower(),
                "type": inner_fs.content_type,
                "size": zi.file_size,
            })

    return results


def process_one_file(fs: FileStorage, base_dir: str) -> dict:
    # processed_file, processed_filename = process_upload_file(fs)
    resource_path = FileUploadUtil.upload_v2(fs, base_dir)

    basename = resource_path.rsplit("/", 1)[-1]
    desc = basename.rsplit(".", 1)[0]
    ext = Path(basename).suffix.lstrip(".").lower()
    size = getattr(fs, "content_length", None) or FileUploadUtil._stream_size(fs.stream)

    return {
        "url": resource_path,
        "name": fs.filename,
        "desc": desc,
        "id": str(uuid.uuid4()),
        "ext": ext,
        "type": (fs.content_type or ""),
        "size": size,
    }
