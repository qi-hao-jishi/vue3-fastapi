#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# @desc : 自定义日志
"""
本模块用 loguru 统一整个项目的日志输出, 核心做了两件事:
1. 拦截 uvicorn 的标准库 logging 日志, 转发给 loguru (见 InterceptHandler)
2. 配置 loguru 的输出目标: 控制台 + 日志文件, 并自定义日志格式 (见 init_logging)

模块加载时即执行 `my_logger = init_logging()` (文件末尾),
所以其他模块 `from common.custom_log import my_logger` 时日志已初始化完毕。
"""
import logging
import os
import sys
from pprint import pformat

from loguru import logger
from loguru._defaults import LOGURU_FORMAT

from core.config import settings

"""
    如何使用 Loguru 在 FastAPI 中覆盖 Uvicorn Logger
    1. https://medium.com/1mgofficial/how-to-override-uvicorn-logger-in-fastapi-using-loguru-124133cdcd4e
    2. https://blog.csdn.net/qq_29622543/article/details/115655275
    3. https://juejin.cn/post/7063739614590140424 【使用】
"""


class InterceptHandler(logging.Handler):
    """
    标准库 logging -> loguru 的"桥接"处理器:
    uvicorn/fastapi 内部用的是标准库 logging, 而本项目统一用 loguru。
    把本 Handler 挂到 logging 的 logger 上, 所有标准库日志就会被截获并转发给 loguru,
    从而实现"全项目只有一套日志系统"的效果。
    """

    def emit(self, record: logging.LogRecord):
        """ 每条标准库日志都会回调此方法, 将其转换为 loguru 日志 """
        # Get corresponding Loguru level if it exists
        # 把 logging 的级别名(如 WARNING)映射为 loguru 的级别名;
        # loguru 没有的级别(如自定义级别)则退回用数字级别 levelno
        try:
            level = logger.level(record.levelname).name
        except ValueError:
            level = record.levelno

        # Find caller from where originated the logged message
        # 向上回溯调用栈, 找到"真正发起日志"的那一帧:
        # 前几帧都停留在 logging 库内部源码文件里, 一路 f_back 跳过它们,
        # depth 记录跳过的层数, 保证 loguru 输出时显示的是业务代码的文件名/行号, 而不是 logging 源码位置
        frame, depth = logging.currentframe(), 2
        while frame.f_code.co_filename == logging.__file__:
            frame = frame.f_back
            depth += 1

        # opt(depth=...) 告诉 loguru 往上层数找调用者; exception=... 保留原始异常堆栈
        logger.opt(depth=depth, exception=record.exc_info).log(
            level, record.getMessage()
        )


def format_record(record: dict) -> str:
    """
    这里的代码是copy的，记录日志格式的
    Custom format for loguru loggers.
    Uses pformat for log any data like request/response body during debug.
    Works with logging if loguru handler it.
    Example:
    # >>> payload = [{"users":[{"name": "Nick", "age": 87, "is_active": True}, {"name": "Alex", "age": 27, "is_active": True}], "count": 2}]
    # >>> logger.bind(payload=).debug("users payload")
    # >>> [   {   'count': 2,
    # >>>         'users': [   {'age': 87, 'is_active': True, 'name': 'Nick'},
    # >>>                      {'age': 27, 'is_active': True, 'name': 'Alex'}]}]

    loguru 的自定义格式化函数(作为 format= 参数传入):
    每条日志输出前调用, 返回最终使用的格式字符串。
    亮点: 若日志通过 logger.bind(payload=...) 携带了结构化数据(如请求/响应体),
    会用 pprint.pformat 把它格式化成缩进对齐的多行文本, 再拼接到日志末尾, 便于调试。
    """

    # 基础格式: 使用 loguru 默认模板(时间 | 级别 | 文件:行号 - 消息)
    format_string = "自定义日志" +LOGURU_FORMAT
    # record["extra"] 存放 logger.bind(...) 注入的附加字段; 有 payload 就美化后追加
    if record["extra"].get("payload") is not None:
        # pformat: indent=4 缩进4格, width=88 每行最宽88字符, compact=True 尽量紧凑排版
        record["extra"]["payload"] = pformat(
            record["extra"]["payload"], indent=4, compact=True, width=88
        )
        # <level>...</level> 是 loguru 的颜色标签, 让 payload 与日志级别同色
        format_string += "\n<level>{extra[payload]}</level>"

    # 追加异常堆栈占位符(有 traceback 时自动渲染)并换行
    format_string += "{exception}\n"
    return format_string


def init_logging():
    """ 初始化全局日志: 接管 uvicorn 日志 + 配置 loguru 输出目标, 返回 loguru logger """
    # 找出所有已注册的 uvicorn.access 标准库 logger, 清空它们自带的 Handler
    # (loggers 是生成器表达式, 遍历 logging 全局注册表中名字以 uvicorn.access 开头的项)
    # 目的: 防止访问日志被输出两次(一次走 uvicorn 默认格式, 一次走 loguru)
    loggers = (
        logging.getLogger(name)
        for name in logging.root.manager.loggerDict
        if name.startswith("uvicorn.access")
    )
    for uvicorn_logger in loggers:
        uvicorn_logger.handlers = []

    # 这里的操作是为了改变uvicorn默认的logger，使之采用loguru的logger
    # change handler for default uvicorn logger
    # 把 uvicorn 根 logger 的处理器替换为桥接器: 之后 uvicorn 的所有标准库日志都会流入 loguru
    intercept_handler = InterceptHandler()
    logging.getLogger("uvicorn").handlers = [intercept_handler]

    # 设置控制台输出级别,输出格式
    logger.add(sys.stdout, level=settings.LOGGER_LEVEL, format=format_record)  # 控制台输出

    # 拼装日志文件完整路径: 当前工作目录/LOGGER_DIR/LOGGER_NAME (如 ./logs/app.log)
    logger_name_path = os.path.join(os.getcwd() + os.sep + settings.LOGGER_DIR, settings.LOGGER_NAME)  # 日志保存路径
    # 文件输出: enqueue=True 多线程/多进程下异步写入不丢日志;
    # rotation 按条件切分新文件(如按大小/每天); retention 自动清理过期旧日志
    logger.add(logger_name_path, enqueue=True, level=settings.LOGGER_LEVEL,
               rotation=settings.LOGGER_ROTATION, retention=settings.LOGGER_RETENTION)  # 文件输出

    # 配置loguru的日志句柄，sink代表输出的目标
    # https://loguru.readthedocs.io/en/stable/overview.html#suitable-for-scripts-and-libraries
    # 注意: configure 会用 handlers 列表"重建"输出配置, 再次声明控制台+文件两个 sink
    logger.configure(handlers=[
        {"sink": sys.stdout, "level": settings.LOGGER_LEVEL, "format": format_record},  # 控制台输出
        {"sink": logger_name_path, "level": settings.LOGGER_LEVEL, "format": format_record}  # 文件输出
    ])
    return logger


# 模块导入时立即执行初始化, 全局单例: 各模块统一 from common.custom_log import my_logger 使用
my_logger = init_logging()
