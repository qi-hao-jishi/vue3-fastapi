#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# @desc : 存储在Redis中的数据模板 (原生 redis-py 实现, 不依赖 redis-om)
from datetime import datetime

import redis
from pydantic import BaseModel, Field

from core.config import settings


class NotFoundError(Exception):
    """ Redis 中查不到对应 key 时抛出 (替代原 redis_om.NotFoundError) """


REDIS_CONNECTION = redis.Redis.from_url(url=settings.REDIS_URI, decode_responses=True)  # redis 连接


class LocalResource(BaseModel):
    """ 用户资源信息 (嵌入式模型, 暂未启用) """
    id: int | None
    name: str | None
    level: str | None
    pid: str | None
    icon: str | None
    menu_url: str | None
    request_url: str | None
    permission_code: str | None
    is_deleted: int | None
    create_time: datetime | None
    update_time: datetime | None


class LocalUser(BaseModel):
    """ Redis用户信息: 以 JSON 字符串存于 {前缀}:user:{sessionId} """
    id: int
    name: str | None
    password: str | None
    avatar: str | None
    sex: int | None
    phone: str | None
    version: int | None
    is_deleted: int | None
    create_time: datetime | None
    update_time: datetime | None
    role_name: str | None  # 用户角色名称
    permission_codes: list[str] = Field(default_factory=list)  # 用户可以访问的权限code列表
    pk: str | None = None  # sessionId (redis key 的一部分)

    class Config:
        orm_mode = True  # 支持 from_orm(SQLAlchemy 对象)

    @classmethod
    def make_key(cls, pk: str) -> str:
        """ 拼接 redis key """
        return f"{settings.REDIS_GLOBAL_PREFIX}:user:{pk}"

    def save(self) -> "LocalUser":
        """ 序列化并写入 redis (返回 self 以支持链式 .expire()) """
        REDIS_CONNECTION.set(self.make_key(self.pk), self.json())
        return self

    def expire(self, seconds: int) -> "LocalUser":
        """ 设置过期时间 """
        REDIS_CONNECTION.expire(self.make_key(self.pk), seconds)
        return self

    @classmethod
    def get(cls, pk: str) -> "LocalUser":
        """ 从 redis 读取用户信息, 不存在时抛 NotFoundError """
        raw = REDIS_CONNECTION.get(cls.make_key(pk))
        if raw is None:
            raise NotFoundError
        return cls.parse_raw(raw)

    @classmethod
    def delete(cls, pk: str) -> int:
        """ 删除 redis 中的用户信息 """
        return REDIS_CONNECTION.delete(cls.make_key(pk))


class RequestIp(BaseModel):
    """ Redis请求IP信息(重复请求计数): 存于 {前缀}:request:{ip}+{path} """
    num: int
    pk: str | None = None

    @classmethod
    def make_key(cls, pk: str) -> str:
        """ 拼接 redis key """
        return f"{settings.REDIS_GLOBAL_PREFIX}:request:{pk}"

    def save(self) -> "RequestIp":
        """ 写入计数并设置 3 秒过期窗口 (返回 self 以支持链式 .expire()) """
        REDIS_CONNECTION.set(self.make_key(self.pk), self.json())
        return self

    def update(self) -> "RequestIp":
        """ 覆盖写计数, 但保留原有 TTL (keepttl) """
        REDIS_CONNECTION.set(self.make_key(self.pk), self.json(), keepttl=True)
        return self

    def expire(self, seconds: int) -> "RequestIp":
        """ 设置过期时间 """
        REDIS_CONNECTION.expire(self.make_key(self.pk), seconds)
        return self

    @classmethod
    def get(cls, pk: str) -> "RequestIp":
        """ 读取计数信息, 不存在时抛 NotFoundError """
        raw = REDIS_CONNECTION.get(cls.make_key(pk))
        if raw is None:
            raise NotFoundError
        return cls.parse_raw(raw)
