#!/usr/bin/env python3
# -*- coding: utf-8 -*-
from fastapi import FastAPI, Depends

from apis import public, user, sys_log, upload, echarts, role, resource
from common.depends import check_permission
from core.config import settings


def register_router(app: FastAPI):
    """ 注册所有路由(接口)

    将 apis 目录下各模块的 APIRouter 挂载到 app 上:
    - prefix: 统一接口前缀, 如 /api、/api/user
    - tags:   接口文档(Swagger UI)里的分组标签, 便于归类查看
    - dependencies: 路由级依赖, 这里统一做登录/权限校验
    """

    # 公共接口: 登录、注册等, 无需登录即可访问(不加权限依赖)
    app.include_router(public.router, prefix=settings.API_PREFIX, tags=["Public"])

    # 图表数据接口: /api 下的 echarts 相关接口, 需通过 check_permission 权限校验
    app.include_router(echarts.router, prefix=settings.API_PREFIX, tags=["Echarts"],
                       dependencies=[Depends(check_permission([]))])

    # 用户接口: /api/user 开头, 如 /api/user/login 之外的用户管理接口
    app.include_router(user.router, prefix=settings.API_PREFIX + "/user", tags=["User"],
                       dependencies=[Depends(check_permission([]))])

    # 角色接口: /api/role 开头, 角色的增删改查
    app.include_router(role.router, prefix=settings.API_PREFIX + "/role", tags=["Role"],
                       dependencies=[Depends(check_permission([]))])

    # 资源(菜单/权限点)接口: /api/resource 开头
    app.include_router(resource.router, prefix=settings.API_PREFIX + "/resource", tags=["Resource"],
                       dependencies=[Depends(check_permission([]))])

    # 系统日志接口: /api/log 开头
    app.include_router(sys_log.router, prefix=settings.API_PREFIX + "/log", tags=["Log"],
                       dependencies=[Depends(check_permission([]))])

    # 文件上传接口: /api/upload 开头, 仅示例无需额外权限校验(按需可加 dependencies)
    app.include_router(upload.router, prefix=settings.API_PREFIX + "/upload", tags=["Upload"])
