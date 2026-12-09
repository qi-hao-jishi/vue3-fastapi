#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# @desc : 表结构(只测试了MySQL)
"""
参考文档:
    [1]: https://docs.sqlalchemy.org/en/20/orm/mapping_styles.html#declarative-mapping
    [2]: https://docs.sqlalchemy.org/en/20/orm/declarative_config.html#mapper-configuration-options-with-declarative
    [3]: https://docs.sqlalchemy.org/en/20/orm/declarative_mixins.html#composing-mapped-hierarchies-with-mixins
    [4]: https://docs.sqlalchemy.org/en/20/orm/declarative_config.html#other-declarative-mapping-directives
"""
import re
from datetime import datetime

from sqlalchemy import String, Integer, SmallInteger, ForeignKey, func, text
from sqlalchemy.orm import DeclarativeBase, mapped_column, relationship, Mapped, declared_attr
from typing_extensions import Annotated

# 类型别名: 主键字段的公共定义
# 等价于 id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True, comment="主键ID")
# 所有表的 id 字段直接写 id: Mapped[idPk] 即可, 无需重复声明主键属性
idPk = Annotated[int, mapped_column(primary_key=True, autoincrement=True, comment="主键ID")]


class Base(DeclarativeBase):
    """ ORM 基类 | 详见[1]、[3]

    所有表结构类的父类, 作用:
    1. 登记子类表结构 -> Base.metadata 中, 供 create_all/drop_all 统一建表/删表
    2. 提供所有表共享的 MySQL 表级配置(__table_args__)
    3. 自动生成表名(驼峰类名 -> 下划线小写表名)
    """
    __table_args__ = {
        "mysql_engine": "InnoDB",  # MySQL引擎: 支持事务、行锁
        "mysql_charset": "utf8mb4",  # 设置表的字符集: 支持 emoji、生僻字
        "mysql_collate": "utf8mb4_general_ci",  # 设置表的校对集: 大小写不敏感比较
        # "mysql_comment": "表名备注",  # 设置表名备注
    }

    # 驼峰命名转为小写下划线命名: https://blog.csdn.net/mouday/article/details/90079956
    # @declared_attr.directive: 每个子类定义时执行一次, 把返回值作为该子类的 __tablename__
    # 例如: User -> user, UserRole -> user_role, SysLog -> sys_log
    @declared_attr.directive
    def __tablename__(cls) -> str:
        snake_case = re.sub(r"(?P<key>[A-Z])", r"_\g<key>", cls.__name__)  # 大写字母前加下划线
        return snake_case.lower().strip('_')  # 转小写并去掉开头多余的下划线


class CommonMixin:
    """ 公共元素类 | 详见[4]

    公共字段混入(Mixin): 各表继承它即可自动拥有这 3 个字段, 避免重复定义
    类似 Spring Boot 的 BaseEntity / JpaAuditEntity
    """

    is_deleted: Mapped[int | None] = \
        mapped_column(SmallInteger, server_default=text('0'), comment="是否删除: 0 未删除 1 已删除")
    create_time: Mapped[datetime | None] = \
        mapped_column(insert_default=func.now(), comment="创建时间")  # insert_default: 仅插入时取当前时间
    update_time: Mapped[datetime | None] = \
        mapped_column(server_default=func.now(), onupdate=func.now(), comment="更新时间")  # onupdate: 每次更新自动刷新


class User(Base, CommonMixin):
    """ 用户表 """

    id: Mapped[idPk]  # 主键: 自增 int
    name: Mapped[str] = mapped_column(String(60), unique=True, comment="用户名")  # unique: 唯一索引
    password: Mapped[str] = mapped_column(String(64), comment="密码")  # 存 MD5 加密后的密文
    avatar: Mapped[str | None] = mapped_column(String(60), comment="头像")  # | None: 允许为 NULL
    sex: Mapped[int | None] = mapped_column(SmallInteger, server_default=text('0'), comment="性别: 0 未知 1 男 2 女")
    phone: Mapped[str | None] = mapped_column(String(30), comment="手机号")
    version: Mapped[int] = mapped_column(Integer, server_default=text('1'), comment="版本号")  # 用于登录态校验: 权限变更时 +1

    # 关系: 一个用户 -> 多条用户角色记录(中间表)
    # back_populates 指向 UserRole.user, 双向绑定后可 user.user_role 直接导航
    user_role = relationship("UserRole", back_populates="user")


class Role(Base, CommonMixin):
    """ 角色表 """

    id: Mapped[idPk]
    name: Mapped[str] = mapped_column(String(32), comment="角色名称")  # 如: 超级管理员
    code: Mapped[str] = mapped_column(String(32), comment="角色code")  # 如: ROLE_ADMIN
    description: Mapped[str | None] = mapped_column(String(60), comment="角色描述")

    # 关系: 角色 <-> 用户(经中间表 UserRole)、角色 <-> 资源(经中间表 RoleResource)
    user_role = relationship("UserRole", back_populates="role")
    role_resource = relationship("RoleResource", back_populates="role")


class Resource(Base, CommonMixin):
    """ 资源表 (菜单/按钮权限点, 组成权限树) """

    id: Mapped[idPk]
    name: Mapped[str] = mapped_column(String(32), comment="资源名称")  # 如: 用户管理、新增用户
    level: Mapped[int] = mapped_column(SmallInteger, server_default=text('0'), comment="层级: 0 目录 1 菜单 2 权限")
    pid: Mapped[int] = mapped_column(server_default=text('0'), comment="父节点id")  # 自关联: 构成树形结构
    icon: Mapped[str | None] = mapped_column(String(64), comment="图标")
    menu_url: Mapped[str | None] = mapped_column(String(64), comment="页面路由")  # 前端页面路径, 如 /system/user
    request_url: Mapped[str | None] = mapped_column(String(64), comment="请求url")  # 后端接口路径, 如 /user/list
    permission_code: Mapped[str | None] = mapped_column(String(32), comment="权限code")  # 如: sys:user:list

    role_resource = relationship("RoleResource", back_populates="resource")


class UserRole(Base):
    """ 用户角色表 (多对多中间表: User <-> Role) """

    id: Mapped[idPk]
    user_id: Mapped[int] = mapped_column(ForeignKey("user.id"), comment="用户id")  # 外键 -> user 表
    role_id: Mapped[int] = mapped_column(ForeignKey("role.id"), comment="角色id")  # 外键 -> role 表

    # 反向关系: 与 User.user_role、Role.user_role 成对出现
    user = relationship("User", back_populates="user_role")
    role = relationship("Role", back_populates="user_role")


class RoleResource(Base):
    """ 角色资源表 (多对多中间表: Role <-> Resource) """

    id: Mapped[idPk]
    role_id: Mapped[int] = mapped_column(ForeignKey("role.id"), comment="角色id")
    resource_id: Mapped[int] = mapped_column(ForeignKey("resource.id"), comment="资源id")

    role = relationship("Role", back_populates="role_resource")
    resource = relationship("Resource", back_populates="role_resource")


class SysLog(Base):
    """ 日志表 (记录每次接口请求的访问日志) """

    id: Mapped[idPk]
    url: Mapped[str] = mapped_column(String(64), comment="请求url")  # 如 /api/user/list
    method: Mapped[str] = mapped_column(String(10), comment="请求方法")  # GET/POST/PUT/DELETE
    ip: Mapped[str] = mapped_column(String(20), comment="请求ip")
    params: Mapped[str | None] = mapped_column(String(255), comment="请求参数")  # 查询参数/请求体摘要
    spend_time: Mapped[str | None] = mapped_column(String(30), comment="响应时间")  # 接口耗时
    create_time: Mapped[str | None] = mapped_column(String(30), comment="创建时间")  # 注意: 此表未继承 CommonMixin, 手动声明
