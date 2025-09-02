# -*- coding: utf-8 -*-
# @Author  : shaw-lee
import logging
import os

from .registry import OwlModuleRegistry
from .config import OwlConfigLoader
from .log import OwlLog


'''
    FlaskOwl 是用来模块化基于flask应用的目录结构
'''

class FlaskOwl(object):
    
    def __init__(self,app=None,proot=None):
        if app is not None:
            if proot is None:
                proot = app.root_path
            self.init_app(app,proot)
        
    def init_app(self,app,proot=None):
        """
        初始化插件
        
        Args:
            app: Flask应用实例
            proot: 项目根目录
        """
        if proot is None:
            proot = app.root_path
        self.proot = proot
        app.extensions['flaskowl'] = self
        
        config_loader = OwlConfigLoader(proot)
        config_loader.set_app(app)
        
        module_reg = OwlModuleRegistry(app,proot)
        module_reg.register_modules()
        
        # log_handler = OwlLog.generate_handler_from_config(config_loader.cache)
        # if log_handler:
        #     app.logger.addHandler(log_handler)

        # ---- 日志装配 （文件 + 控制台）----
        handlers = OwlLog.generate_handlers_from_config(config_loader.cache)
        if handlers:
            level_name = (config_loader.cache.get("log.level") or "INFO").upper()
            level = getattr(logging, level_name, logging.INFO)
            app.logger.setLevel(level)

            root_logger = logging.getLogger()  # root
            root_logger.setLevel(level)

            # 已存在的文件 handler 路径去重（防止同一 log 文件被重复挂载）
            existing_files = {os.path.abspath(h.baseFilename)
                              for h in app.logger.handlers if hasattr(h, "baseFilename")}
            # 已存在的“非文件” handler 类型（例如控制台），只保留一个
            existing_nonfile_types = {type(h) for h in app.logger.handlers
                                      if not hasattr(h, "baseFilename")}
            existing_root = {id(h) for h in root_logger.handlers}

            for h in handlers:
                if id(h) not in existing_root:
                    root_logger.addHandler(h)

                if hasattr(h, "baseFilename"):
                    bf = os.path.abspath(h.baseFilename)
                    if bf in existing_files:
                        continue
                    existing_files.add(bf)
                    app.logger.addHandler(h)
                else:
                    if type(h) in existing_nonfile_types:
                        continue
                    existing_nonfile_types.add(type(h))
                    app.logger.addHandler(h)

            # 防止日志再冒泡到 root logger 导致重复写/重复轮转
            app.logger.propagate = False

__all__ = ["FlaskOwl"]
