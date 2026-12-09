#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# @desc : 路由日志记录器
# 通过自定义 APIRoute, 在"每个接口请求"的前后插入横切逻辑:
#   1. 请求进入时: 防重复请求限流 (同一 IP + 路径 3 秒内最多 10 次)
#   2. 请求结束时: 记录响应耗时、组装访问日志, 写入 loguru 文件日志 + MySQL sys_log 表
import time
from typing import Callable
from urllib.parse import parse_qsl

from fastapi.encoders import jsonable_encoder
from fastapi.routing import APIRoute
from starlette.requests import Request
from starlette.responses import Response

from core.init_db import SessionLocal
from crud import sys_log_crud
from models import RequestIp, SysLog, NotFoundError
from common.custom_log import my_logger
from common.custom_exc import DuplicateRequests
from utils.handle_date import get_current_time
from utils.handle_ip import IPUtils


# 详见: https://fastapi.tiangolo.com/advanced/custom-request-and-route/#custom-apiroute-class-in-a-router


class LogRoute(APIRoute):
    """ 自定义路由类: 重写 get_route_handler, 包装原始处理函数 (需在创建 APIRouter 时通过 route_class=LogRoute 指定) """
    def get_route_handler(self) -> Callable:
        """ 返回被"增强"后的路由处理函数 """
        original_route_handler = super().get_route_handler()  # FastAPI 原始的路由处理函数 (参数校验、调用接口、生成响应)

        async def custom_route_handler(request: Request) -> Response:
            """ 每次请求实际执行的包装逻辑: 限流 -> 调用原处理函数 -> 计时 -> 记录日志 """
            prevent_duplicate_requests(request)  # 防止重复请求 (超限时抛 DuplicateRequests, 由全局异常处理器拦截)

            before = time.time()  # 记录请求开始时间戳
            response: Response = await original_route_handler(request)  # 执行真正的接口逻辑, 拿到响应
            duration = time.time() - before  # 接口处理耗时(秒)
            response.headers["X-Response-Time"] = str(duration)  # 把耗时写入响应头, 方便前端/调试观察

            await save_log(request, duration)  # 可以在这里将日志保存到数据库

            return response

        return custom_route_handler


def prevent_duplicate_requests(request: Request):
    """ 防止重复请求 (同一 IP + 路径, 3 秒滑动窗口内计数, 超过阈值直接拒绝) """
    # 限流 key: 客户端IP + 请求路径, 例如 "127.0.0.1+/api/user/login"
    key = f"{request.client.host}+{request.get('path')}"
    try:
        request_obj = RequestIp.get(key)  # 从 Redis 读取该 key 当前的计数记录 (不存在会抛 NotFoundError)
        if request_obj.num >= 10:  # 窗口内已累计达到 10 次 -> 判定为重复/恶意请求
            raise DuplicateRequests()
        else:
            # 计数 +1 覆盖写回 Redis, keepttl 保留原有剩余过期时间 (窗口不续签)
            RequestIp(num=request_obj.num + 1, pk=key).update()
    except NotFoundError:
        # 首次请求 (或上一个窗口已过期): 计数从 1 开始, 并设置 3 秒过期, 形成限流窗口
        RequestIp(num=1, pk=key).save().expire(3)


async def get_request_params(request: Request) -> dict:
    """ 汇总一次请求的所有入参: 路径参数 + 查询参数 + JSON 请求体 """
    params: dict = {}  # 存储结果

    path_params = request.get("path_params")  # 路径参数 (如 /user/{id} 中的 id, 由路由匹配时解析)
    if path_params:
        params.update(path_params)

    query_string = request.get("query_string")  # 原始查询串 (bytes), 如 b"page=1&size=10"
    if query_string:
        query_params = parse_qsl(str(query_string, "utf-8"))  # 解码并解析为 [(k, v), ...] 键值对列表
        params.update(query_params)

    # 仅对"写操作"方法且请求体为 JSON 时读取 body (GET/DELETE 等无 body, 表单上传不在此列)
    methods = ["POST", "PUT", "PATCH"]
    content_type = request.headers.get("content-type")
    if request.method in methods and "application/json" in content_type:
        body_params = await request.json()  # 请求体参数 (FastAPI 已缓存 body, 此处读取不影响接口本身)
        params.update(body_params)

    return params


async def save_log(request: Request, duration: float):
    """ 组装访问日志: 先写文件日志(loguru), 再持久化到 MySQL 的 sys_log 表 """
    request_params = await get_request_params(request)  # 汇总请求入参

    params_str = str(request_params)  # 入参转为字符串存储 (字典形态, 便于人工排查)
    sys_log = SysLog(url=request.get("path"),  # 请求路径
                     method=request.method,  # 请求方法 (GET/POST/...)
                     ip=IPUtils.get_ip(request),  # 客户端 IP (优先取代理头)
                     params=params_str,  # 请求参数
                     spend_time=duration,  # 接口耗时(秒)
                     create_time=get_current_time())  # 访问时间

    my_logger.info(f"访问记录: {jsonable_encoder(sys_log)}.")  # 输出到 loguru 文件日志 (jsonable_encoder 把 ORM 对象转为可 JSON 化的 dict)

    if request.get("path") == "/api/log/list":  # 排除日志接口
        # 查看日志的接口本身若也入库, 会造成"查一次日志又产生一条日志"的无限膨胀
        return

    with SessionLocal() as db:  # 独立开一个数据库会话 (请求上下文外的手动管理)
        sys_log_crud.create(db, sys_log)  # 日志写入 MySQL
