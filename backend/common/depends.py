#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# @Time : 2023/1/29 16:23
from typing import Annotated

from fastapi import Depends
from redis_om import NotFoundError
from sqlalchemy.orm import Session
from starlette import status
from starlette.requests import Request

from core.config import settings
from core.init_db import SessionLocal
from crud import resource_crud, user_crud
from models import LocalUser
from schemas import PageSchema, LocalUserSchema
from common.custom_exc import BadCredentials, UserErrors


# Annotated: https://fastapi.tiangolo.com/tutorial/dependencies/
# 本文件集中定义 FastAPI 的"依赖项"(Dependencies):
# 通过 Depends(...) 注入, 让接口在执行前自动完成 数据库连接/登录认证/权限校验 等公共逻辑,
# 避免在每个接口里重复编写。


def get_db():
    """ 得到数据库的会话 (数据库依赖) """
    db = SessionLocal()  # 会话工厂(工厂对象帮助我们管理), 创建一个新 Session
    try:
        # 就是函数式暂时,调用方执行完成了,这里才会继续执行
        # - 等使用这个依赖的接口函数全部跑完（不管正常返回，还是中途抛异常），控制权回到这个函数，继续往下走，执行 `finally`。
        yield db  # yield 出去给接口使用; 用 yield 而非 return, FastAPI 会在请求结束后执行 finally
    finally:
        db.close()  # 无论是否报错, 请求结束后都关闭会话, 防止连接泄漏


# 类型别名: 凡是参数标注为 GetDB 的地方, FastAPI 自动注入 Depends(get_db) 的结果(Session)
GetDB = Annotated[Session, Depends(get_db)]


def check_cookie(request: Request, db: GetDB):
    """ 校验cookie -- 认证 (Authentication: 校验"你是谁")

    流程:
    1. 白名单路径(登录/注册)直接放行, 不校验
    2. 取 Cookie 中的 sessionId, 从 Redis 取出缓存的用户信息
    3. 对比 Redis 旧数据 与 MySQL 新数据(用户是否被删/权限或信息是否变更)
    4. 校验通过返回用户对象; 失败抛 BadCredentials(认证失败)
    """
    if request.get("path") in settings.COOKIE_NOT_CHECK:  # 不校验Cookie
        return  # 白名单路径(如 /api/user/login)直接放行

    session = request.cookies.get(settings.COOKIE_KEY)  # 从请求 Cookie 中取出 sessionId
    try:
        _user = LocalUser.get(session)  # 用 sessionId 从 Redis 取出缓存的用户信息
        user_obj = user_crud.get(db, _user.id)  # noqa  # 再从 MySQL 查出该用户最新数据
        assert user_obj, "用户不存在"  # 判断 user_obj 是否存在(用户可能已被删除)

        old_user = LocalUserSchema(**_user.dict())  # 旧用户信息(Redis 缓存的)
        new_user = LocalUserSchema.from_orm(user_obj)  # 新用户信息(MySQL 数据库的)
        assert old_user.version == new_user.version, "用户权限变更"  # 判断用户权限是否变更

        assert old_user.dict() == new_user.dict(), "用户信息变更"  # 判断用户信息是否变更

        return _user  # 认证通过, 返回用户对象(后续接口可用)
    except NotFoundError:
        raise BadCredentials()  # Redis 中查无此 session -> 未登录/已过期
    except AssertionError as e:
        raise BadCredentials(err_desc=str(e))  # 校验失败(用户不存在/权限变更/信息变更)


# 类型别名: 接口参数标注 CheckCookie 即可自动完成登录校验, 并注入当前用户对象
CheckCookie = Annotated[LocalUser, Depends(check_cookie)]


# 这个看可以这么看: 参数可以是 list[str] | None,默认是 None
def check_permission(code: list[str] | None = None):
    """ 校验权限code -- 鉴权 (Authorization: 校验"你有没有权限")

    这是一个"依赖工厂"(返回内部 wrapper 函数), 支持两种模式:
    1. code 为空(默认): 按请求路径查资源表, 若该路径配置了权限码则校验用户是否拥有
    2. code 非空: 直接校验用户是否拥有指定权限码列表(必须全部包含)

    用法(见 register/router.py):
        dependencies=[Depends(check_permission([]))]  # 路由级统一鉴权
    """

    def wrapper(request: Request, db: GetDB, _user: CheckCookie):
        # wrapper 内先隐式执行 CheckCookie(登录校验), 拿到 _user 后再做权限校验
        if not code:
            # 模式1: 未显式指定权限码 -> 按当前请求路径查找资源表
            # 例如 "/api/user/list" 去掉前缀后变成 "/user/list" 再查资源
            resource = resource_crud.get_resource_by_url(db, request.get("path").replace(settings.API_PREFIX, ""))
            if resource and resource.permission_code not in _user.permission_codes:  # 查不到资源, 表示不需要权限
                raise UserErrors(code=status.HTTP_403_FORBIDDEN, err_desc="没有权限")  # 有资源但用户无该权限码 -> 403
        else:
            # 模式2: 显式指定了所需权限码, 判断用户权限码集合是否包含它们(必须全部满足)
            if not set(code).issubset(set(_user.permission_codes)):  # 判断一个列表中是否包含另一个列表中的元素
                raise UserErrors(code=status.HTTP_403_FORBIDDEN, err_desc="没有权限")  # 缺少任一权限码 -> 403

    return wrapper  # 返回真正的依赖函数, 交给 Depends 使用


def page_query(page: int = 1, page_size: int = 10):
    """ 获取查询参数 (分页依赖) """
    # FastAPI 自动从 URL 查询参数中取值, 如 /api/xxx?page=2&page_size=20
    return PageSchema(page=page, page_size=page_size)  # 封装成分页对象注入给接口


# 类型别名: 接口参数标注 PageQuery 即可自动获得分页参数 page/page_size
PageQuery = Annotated[PageSchema, Depends(page_query)]
