#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# @desc : 封装数据库增删改查方法
#
# 【本文件是什么】
# 所有具体表 CRUD 类(如 crud/user.py 的 CRUDUser)的"泛型基类"。
# 它把 SQLAlchemy 的通用操作(查单条/分页查/新增/更新/删除/计数)抽出来写一遍,
# 子类只要传入自己的模型类, 这些方法就自动针对那张表生效 —— 类似 Java 里的
# 泛型基类 AbstractBaseDao<T> 或 MyBatis-Plus 的 BaseMapper<T>。
#
# 被谁使用(继承): crud/user.py, crud/role.py, crud/resource.py,
#                crud/user_role.py, crud/sys_log.py


from typing import Generic, TypeVar, Type, Any

from fastapi.encoders import jsonable_encoder
from pydantic import BaseModel
from sqlalchemy import select, update, asc, desc, Select
from sqlalchemy.orm import Session

from models import Base  # SQLAlchemy 声明基类: 所有 MySQL ORM 模型都继承它
from schemas import PageSchema  # 分页参数(page/page_size)的 pydantic 模型

# 【TypeVar = Python 的泛型参数声明, 相当于 Java 的 <T extends Xxx>】
# bound= 限定类型上限: ModelType 只能是"继承了 SQLAlchemy Base 的模型类"(数据库表对象)
ModelType = TypeVar("ModelType", bound=Base)
# CreateSchemaType/UpdateSchemaType: 只能是"继承了 pydantic BaseModel 的类"(接口入参校验对象)
# 这样设计让"数据库模型"和"接口传输模型"彻底分离, 各自校验各自的
CreateSchemaType = TypeVar("CreateSchemaType", bound=BaseModel)
UpdateSchemaType = TypeVar("UpdateSchemaType", bound=BaseModel)


class CRUDBase(Generic[ModelType, CreateSchemaType, UpdateSchemaType]):
    """ CRUD 增 查 改 删

    Generic[...] 声明这个类是泛型类, 三个类型参数含义见上方 TypeVar。
    用法(见 crud/user.py): class CRUDUser(CRUDBase[LocalUser, UserCreate, UserUpdate])
    → 此后子类绑定的 self.model 就是那张表的模型, 所有方法自动操作对应的表。
    """

    def __init__(self, model: Type[ModelType]):
        # 构造时传入具体的模型"类本身"(不是实例), 存下来供所有方法使用
        # Type[ModelType] 读作"ModelType 这个类", 相当于 Java 的 Class<T> 📛
        self.model = model

    def get(self, db: Session, id: Any) -> ModelType | None:
        """ 按主键查一条; 查不到返回 None

        db.get(模型类, 主键) 是 SQLAlchemy 2.x 的主键查询写法,
        等价于 Java 的 entityManager.find(LocalUser.class, id)。
        返回类型 ModelType | None 表示"要么模型对象要么 None"(Python 3.10+ 的联合类型写法)。
        """
        return db.get(self.model, id)

    def get_all(self, db: Session, page: PageSchema, sql: Select = None, *args) -> list[ModelType | None]:
        """ 分页查询所有对象

        sql: 可选传入自定义的 select 语句(子类想查连表/带条件时用), 不传则默认查整张表。
        *args: Python 的"可变参数"收集语法, 调用时多传的位置参数会被打包成元组放进 args
               (本方法实际没用到, 是留给子类扩展的占位)。
        """
        stmt = select(self.model) if sql is None else sql  # 三元表达式: 没传 sql 就 SELECT * FROM 表
        # 页码从 1 开始: 第2页跳过10条 → offset=(2-1)*10=10; limit 取一页的量; id 倒序=最新在前
        stmt = stmt.offset((page.page - 1) * page.page_size).limit(page.page_size).order_by(desc(self.model.id))
        return db.scalars(stmt).all()  # scalars() 把结果行拆成纯模型对象列表; # type: ignore 告诉类型检查器别报错

    def create(self, db: Session, obj_in: CreateSchemaType) -> ModelType:
        """ 添加对象: pydantic入参 → 转dict → 构造ORM对象 → 插入 """
        # jsonable_encoder: 把 pydantic 对象转成"纯JSON安全"的字典(datetime→字符串等)
        obj_in_data = jsonable_encoder(obj_in)
        # ** 是 Python 的"解包"语法: {"name":"x","password":"y"} → model(name="x", password="y")
        # 相当于把字典的键值对自动摊开成一个个命名参数传给构造函数
        db_obj = self.model(**obj_in_data)  # type: ignore
        db.add(db_obj)     # 把对象交给 Session 管理(此时还没写库, 只是"排队")
        db.commit()        # 提交事务, 这时才真正 INSERT 进数据库
        db.refresh(db_obj) # 重新读一次, 把数据库生成的字段(如自增id、默认时间戳)回填到对象上
        return db_obj

    def update(self, db: Session, db_obj: ModelType, obj_in: UpdateSchemaType | dict[str, Any]) -> ModelType:
        """ 更新对象: 把 obj_in 里"实际提供的字段"逐个覆盖到数据库对象上

        db_obj: 已经从库里查出来的 ORM 对象;
        obj_in: 可以是 pydantic 更新模型, 也可以直接传字典(调用方自己筛好字段)。
        """
        obj_data = jsonable_encoder(db_obj)  # 当前数据库对象的字典形式, 用来遍历"有哪些字段"
        if isinstance(obj_in, dict):  # 判断对象是否为字典类型(更新部分字段)
            update_data = obj_in
        else:
            # exclude_unset=True: 只取"调用时显式传了值"的字段, 没传的不碰
            # 作用: 前端 PUT 只改了 name, 就只更新 name, 不会把其他字段清空 —— "部分更新"的关键 ✏️
            update_data = obj_in.dict(exclude_unset=True)
        for field in obj_data:  # 遍历数据库对象的全部字段名
            if field in update_data:  # 只覆盖本次请求真正要改的字段
                # setattr(对象, "字段名", 新值): 按字符串名字动态赋值, 等价于 db_obj.字段 = 值
                setattr(db_obj, field, update_data[field])
        db.add(db_obj)     # 对象通常已在 Session 管理中, 此处 add 是保险(游离状态时会重新接管)
        db.commit()        # 真正执行 UPDATE
        db.refresh(db_obj) # 回读最新值, 保证返回对象和库里一致
        return db_obj

    def remove(self, db: Session, *, id: int) -> ModelType:
        """ 按主键删除

        参数列表里的 * 是分隔符: 它之后的 id 变成"关键字专属参数",
        调用必须写 remove(db, id=1), 不能写 remove(db, 1) —— 防止传参顺序搞错。
        """
        obj = db.query(self.model).get(id)  # 1.x 老写法: 先按主键把对象查出来
        db.delete(obj)   # 交给 Session 标记删除
        db.commit()      # 执行 DELETE
        return obj

    def get_count(self, db: Session) -> int:
        """ 统计总数: SELECT COUNT(*) FROM 表, 配合 get_all 分页返回 total 用 """
        return db.query(self.model).count()
