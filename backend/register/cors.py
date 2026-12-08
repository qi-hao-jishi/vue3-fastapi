#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# @desc : 解决跨域请求
from fastapi import FastAPI
from starlette.middleware.cors import CORSMiddleware

from core.config import settings


def register_cors(app: FastAPI):
    """ 注册跨域中间件，允许前端跨域访问后端接口

    背景：浏览器同源策略要求协议+域名+端口一致，否则浏览器会拦截响应。
    前端(如 http://127.0.0.1:5173)访问后端(如 http://127.0.0.1:8000)
    端口不同即为跨域，需要后端返回 CORS 响应头放行。

    官方文档: https://fastapi.tiangolo.com/zh/tutorial/cors/
    """
    app.add_middleware(
        CORSMiddleware,  # Starlette 提供的 CORS 中间件，自动处理预检请求(OPTIONS)
        # 允许的来源白名单：来自配置文件 settings.CORS_ORIGINS
        # 例如 ["http://127.0.0.1:5173"]，务必写精确地址，不要用 "*"
        allow_origins=[str(origin) for origin in settings.CORS_ORIGINS],
        allow_credentials=True,  # 允许携带凭证(Cookie/Authorization 头)
                                # 注意：allow_credentials=True 时 allow_origins 不能用 "*"
        allow_methods=["*"],  # 允许的 HTTP 方法：GET/POST/PUT/DELETE 等全部放行
        allow_headers=["*"],  # 允许的请求头：Content-Type、Authorization 等全部放行
    )
