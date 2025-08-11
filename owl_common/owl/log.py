# -*- coding: utf-8 -*-
# @Author  : shaw-lee
import logging
import os
import platform
import time
from typing import Dict
from concurrent_log_handler import ConcurrentRotatingFileHandler as SafeRotatingFileHandler


class MinLevelFilter(logging.Filter):
    def __init__(self, min_level: int):
        super().__init__()
        self.min_level = min_level
    def filter(self, record: logging.LogRecord) -> bool:
        return record.levelno >= self.min_level

class OwlLog:

    @classmethod
    def generate_handlers_from_config(cls, config: Dict) -> list[logging.Handler]:
        """
        开发(Windows)：控制台
        生产(否则)：全量(INFO+) + ERROR独立文件 + 控制台
        两个文件都按大小滚动，并用 namer 命名为: *.log-YYYY-MM-DD.N
        """
        level_name = (config.get("log.level") or "INFO").upper()
        level = getattr(logging, level_name, logging.INFO)

        fmt = config.get("log.format") or "%(asctime)s [%(levelname)s] %(name)s - %(message)s"
        date_fmt = config.get("log.dateFmt") or "%Y-%m-%d %H:%M:%S"
        formatter = logging.Formatter(fmt=fmt, datefmt=date_fmt)

        # 是否开发环境：Windows
        is_dev = platform.system().lower().startswith("win")

        # 基础路径/文件名
        file_name = config.get("log.fileName")
        if not file_name:
            name = (config.get("log.name") or "app").strip()
            if platform.system().lower().startswith("win"):
                log_dir = config.get("log.dir_dev_win") or "D:/logs"
            else:
                log_dir = config.get("log.dir_linux") or "/home/logs"
            file_name = os.path.join(log_dir, f"{name}.log")

        os.makedirs(os.path.dirname(os.path.abspath(file_name)), exist_ok=True)

        # 大小与保留
        size_raw = str(config.get("log.fileSize") or "10MB").upper()
        if size_raw.endswith("MB"):
            max_bytes = int(size_raw[:-2]) * 1024 * 1024
        elif size_raw.endswith("KB"):
            max_bytes = int(size_raw[:-2]) * 1024
        else:
            max_bytes = int(size_raw)
        backup_count = int(config.get("log.fileNum") or 180)

        # 通用：自定义归档命名  app.log.1 -> app.log-YYYY-MM-DD.1
        def _namer(default_path: str) -> str:
            dir_path = os.path.dirname(default_path)
            base_path = os.path.basename(default_path)  # app.log.1
            if "." in base_path:
                stem, num = base_path.rsplit(".", 1)  # stem=app.log, num=1
            else:
                stem, num = base_path, "1"
            today = time.strftime("%Y-%m-%d")
            new_base = f"{stem}-{today}.{num}"
            return os.path.join(dir_path, new_base)

        handlers: list[logging.Handler] = []

        # 控制台
        console_handler = logging.StreamHandler()
        console_handler.setLevel(level)
        console_handler.setFormatter(formatter)
        handlers.append(console_handler)
        log_enabled = config.get("log.enabled",True)
        # 如果日志未启用，或者是开发环境，则只使用控制台输出
        if not log_enabled or is_dev:
            return handlers

        # 生产：全量文件
        info_handler = SafeRotatingFileHandler(
            file_name, maxBytes=max_bytes, backupCount=backup_count, encoding="utf-8"
        )
        info_handler.setLevel(level)  # e.g. INFO
        info_handler.setFormatter(formatter)
        info_handler.namer = _namer
        handlers.append(info_handler)

        # 生产：ERROR 独立文件
        root, ext = os.path.splitext(file_name)  # .../app .log
        err_file = f"{root}-error{ext}"  # .../app-error.log
        error_handler = SafeRotatingFileHandler(
            err_file, maxBytes=max_bytes, backupCount=backup_count, encoding="utf-8"
        )
        error_handler.setLevel(logging.ERROR)
        error_handler.addFilter(MinLevelFilter(logging.ERROR))
        error_handler.setFormatter(formatter)
        error_handler.namer = _namer
        handlers.append(error_handler)

        return handlers

    @classmethod
    def mb_to_bytes(cls, mb:int) -> int:
        """
        转换MB为字节

        Args:
            mb (int): 输入

        Returns:
            int: 输出
        """
        return mb * 1024 * 1024
    
    @classmethod
    def kb_to_bytes(cls, kb:int) -> int:
        """
        转换KB为字节

        Args:
            mb (int): 输入

        Returns:
            int: 输出
        """
        return kb * 1024

if __name__ == '__main__':
    # default_name
    default_name = "/path/app.log.1"
    dirn = os.path.dirname(default_name)
    base = os.path.basename(default_name)
    print("dirn:", dirn)
    print("base:", base)
    enabled = False
    if not enabled:
       print("日志未启用")
