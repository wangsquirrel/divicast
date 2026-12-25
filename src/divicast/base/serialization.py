"""共享领域值的导出能力。"""

from __future__ import annotations

from functools import lru_cache
from typing import TYPE_CHECKING, Annotated, Any, TypeVar, cast

from pydantic import (
    ConfigDict,
    GetCoreSchemaHandler,
    GetJsonSchemaHandler,
    SerializationInfo,
    SerializerFunctionWrapHandler,
    TypeAdapter,
)
from pydantic.json_schema import JsonSchemaValue
from pydantic_core import CoreSchema, core_schema

from ..entities.ganzhi import Dizhi, SixtyJiazi, Tiangan
from .symbol import MetaphysicalSymbol

__all__ = [
    "Exportable",
    "Serializable",
    "Symbol",
    "computed_property",
    "optional_section",
    "serialize_union_member",
    "value_config",
    "when",
]

# computed_field 把 getter 包装成只读属性。向静态检查器暴露同样的访问方式。
if TYPE_CHECKING:
    from builtins import property as computed_property
else:
    from pydantic import computed_field as computed_property


class Exportable:
    """标准报告和独立结果共用的导出接口。只缓存类型，不缓存命盘。"""

    __slots__ = ()

    @classmethod
    @lru_cache(maxsize=128)
    def _adapter(cls) -> TypeAdapter[Exportable]:
        return TypeAdapter(cls)

    def to_dict(self, *, include: Any = None, exclude: Any = None) -> dict[str, Any]:
        return self._adapter().dump_python(self, mode="json", include=include, exclude=exclude)

    def to_json(self, *, include: Any = None, exclude: Any = None, indent: int | None = None) -> str:
        return self._adapter().dump_json(self, include=include, exclude=exclude, indent=indent).decode()

    @classmethod
    def json_schema(cls) -> dict[str, Any]:
        return cls._adapter().json_schema(mode="serialization")


def serialize_union_member(value: object, handler: SerializerFunctionWrapHandler, info: SerializationInfo):
    """裁剪联合类型时，使用具体结果的序列化规则，避免 Pydantic 2.11 按字段数误判类型。"""
    if (info.include is None and info.exclude is None) or not isinstance(value, Exportable):
        return handler(value)
    return value._adapter().dump_python(
        value,
        mode="json" if info.mode_is_json() else "python",
        include=cast(Any, info.include),
        exclude=cast(Any, info.exclude),
        by_alias=info.by_alias,
        exclude_none=info.exclude_none,
        exclude_defaults=info.exclude_defaults,
        exclude_unset=info.exclude_unset,
    )


def optional_section(schema: JsonSchemaValue) -> None:
    # Python 端用 None 表示未请求。输出时整个键省略，出现的章节一定是对象。
    schema.pop("default", None)
    choices = schema.pop("anyOf")
    schema.update(next(s for s in choices if s.get("type") != "null"))


def when(field: str, value: object, **constraints: Any) -> dict[str, Any]:
    """JSON Schema 中由标志字段决定的约束，沿用模型生成的字段类型。"""
    return {
        "if": {"required": [field], "properties": {field: {"const": value}}},
        "then": {"properties": constraints},
    }


def value_config(*conditions: dict[str, Any]) -> ConfigDict:
    config = ConfigDict(extra="forbid", json_schema_serialization_defaults_required=True)
    if conditions:
        config["json_schema_extra"] = {"allOf": list(conditions)}
    return config


class Serializable(Exportable):
    """冻结 dataclass 的输出规则。嵌套导出、字段选择和 Schema 同样排除内部状态。"""

    __slots__ = ()

    __pydantic_config__ = value_config()

    @classmethod
    def __get_pydantic_json_schema__(cls, schema: CoreSchema, handler: GetJsonSchemaHandler) -> JsonSchemaValue:
        result = handler(schema)
        # 不同 Pydantic 版本对标准 dataclass 文档的处理不同。只保留手写说明，跳过自动生成的签名。
        if cls.__doc__ and not cls.__doc__.startswith(f"{cls.__name__}("):
            handler.resolve_ref_schema(result)["description"] = cls.__doc__.strip()
        return result

    @classmethod
    def __get_pydantic_core_schema__(cls, source_type: Any, handler: GetCoreSchemaHandler) -> CoreSchema:
        schema = handler(source_type)
        node = handler.resolve_ref_schema(schema)
        while node["type"] in ("definitions", "function-before", "function-after", "function-wrap", "dataclass"):
            node = node["schema"]
        if node["type"] != "dataclass-args":
            raise TypeError(f"Expected dataclass fields for {cls.__name__}")
        args = cast(core_schema.DataclassArgsSchema, node)
        for item in args["fields"]:
            if item["name"].startswith("_"):
                item["serialization_exclude"] = True
        args["computed_fields"] = [
            item for item in args.get("computed_fields") or () if not item["property_name"].startswith("_")
        ]
        return schema


class _ChineseName:
    """符号在 Python 中保持原类型，在 JSON 中使用中文名。"""

    @classmethod
    def __get_pydantic_core_schema__(cls, source: type[Any], handler: GetCoreSchemaHandler) -> CoreSchema:
        if source is SixtyJiazi:
            stems, branches = list(Tiangan), list(Dizhi)
            names = [f"{stems[i % 10]}{branches[i % 12]}" for i in range(60)]
        elif issubclass(source, MetaphysicalSymbol):
            names = [str(s) for s in source]
        else:
            raise TypeError(f"Unsupported chart symbol: {source}")
        serializer = core_schema.plain_serializer_function_ser_schema(
            str, when_used="json", return_schema=core_schema.literal_schema(names)
        )
        return core_schema.json_or_python_schema(
            json_schema=handler(source),
            python_schema=core_schema.is_instance_schema(source),
            serialization=serializer,
        )


_T = TypeVar("_T")
Symbol = Annotated[_T, _ChineseName]
