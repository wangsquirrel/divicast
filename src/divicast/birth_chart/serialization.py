"""八字值的 JSON 编码。保持共享干支、五行及六爻的 Python 表示不变。"""

from __future__ import annotations

from collections.abc import Callable
from functools import lru_cache
from typing import TYPE_CHECKING, Annotated, Any, TypeVar, cast

from pydantic import ConfigDict, GetCoreSchemaHandler, GetJsonSchemaHandler, TypeAdapter
from pydantic.json_schema import JsonSchemaValue
from pydantic_core import CoreSchema, core_schema

from ..base.symbol import MetaphysicalSymbol
from ..entities.ganzhi import Dizhi, SixtyJiazi, Tiangan

__all__ = ["Exportable", "Serializable", "Symbol", "computed_property", "value_config", "when"]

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
        visible = [item for item in args.get("computed_fields") or () if not item["property_name"].startswith("_")]
        args["computed_fields"] = visible
        if visible:
            # 回读输出时只消费已声明的计算属性。拒绝与干支等原始值矛盾的数据。
            names = frozenset(item["property_name"] for item in visible)

            def validate(data: Any, build: core_schema.ValidatorFunctionWrapHandler) -> Any:
                if not isinstance(data, dict) or not (provided := names.intersection(data)):
                    return build(data)
                value = build({k: v for k, v in data.items() if k not in provided})
                expected = value.to_dict(include=provided)
                for key in provided:
                    if data[key] != expected[key] and data[key] != getattr(value, key):
                        raise ValueError(f"inconsistent computed field {key}")
                return value

            return core_schema.no_info_wrap_validator_function(
                validate, schema, ref=cast(dict[str, Any], schema).pop("ref", None)
            )
        return schema


class _ChineseName:
    """符号在 Python 中保持原类型，在 JSON 中使用中文名。"""

    @classmethod
    def __get_pydantic_core_schema__(cls, source: type[Any], handler: GetCoreSchemaHandler) -> CoreSchema:
        parse: Callable[[str], Any]
        if source is SixtyJiazi:
            stems, branches = list(Tiangan), list(Dizhi)
            names = [f"{stems[i % 10]}{branches[i % 12]}" for i in range(60)]
            parse = SixtyJiazi.parse
        elif issubclass(source, MetaphysicalSymbol):
            names = [str(s) for s in source]
            parse = source.__getitem__
        else:
            raise TypeError(f"Unsupported chart symbol: {source}")
        literals = core_schema.literal_schema(names)
        value = core_schema.no_info_after_validator_function(parse, literals)
        return core_schema.json_or_python_schema(
            json_schema=value,
            python_schema=core_schema.union_schema([core_schema.is_instance_schema(source), value]),
            serialization=core_schema.plain_serializer_function_ser_schema(
                str, when_used="json", return_schema=literals
            ),
        )


_T = TypeVar("_T")
Symbol = Annotated[_T, _ChineseName]
