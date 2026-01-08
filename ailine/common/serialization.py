from dataclasses import asdict, dataclass
from typing import Annotated, Any, Protocol, Self, TypeAlias, get_args, get_origin, get_type_hints

# WIP
# Provides some foundational classes and attributes designed to be used with JSON
# and database serialization

JsonValue: TypeAlias = str | int | float | bool | None | dict[str, 'JsonValue'] | list['JsonValue']
JsonDict: TypeAlias = dict[str, JsonValue]

class NoRead:
    """
    Indicates the class field should not be read during (json) dict/file load.

    Use in combination with JsonSerializable on the class and Annotated on the field

    Usage:

    ```
    @dataclass
    class MyClass(JsonSerializable):
        my_field: Annotated[str, NoRead, NoWrite]
    ```
    """
    pass

class NoWrite:
    """
    Indicates the class field should not be written during (json) file load.

    Use in combination with JsonSerializable on the class and Annotated on the field.

    Usage:

    ```
    @dataclass
    class MyClass(JsonSerializable):
        my_field: Annotated[str, NoRead, NoWrite]
    ```
    """
    pass


def get_annotations(model: object, attribute: type) -> set[str]:
    """Get field names that have a specific marker annotation"""
    hints = get_type_hints(model, include_extras=True)
    marked_fields: set[str] = set()

    for field_name, hint in hints.items():
        if get_origin(hint) is Annotated:
            args = get_args(hint)
            # args[0] is the actual type, args[1:] is metadata
            for meta in args[1:]:
                if meta is attribute:
                    marked_fields.add(field_name)

    return marked_fields


def remove_no_write(model_type: type, dict: JsonDict) -> JsonDict:
    """
    Strips class fields from the incoming dictionary that have the 'NoWrite' annotation
    applied to them.
    """
    matching_fields = get_annotations(model_type, NoWrite)
    for field in matching_fields:
        del dict[field]

    return dict

def remove_no_read(model_type: type, dict: JsonDict) -> JsonDict:
    """
    Strips class fields from the incoming dictionary that have the 'NoRead' annotation
    applied to them.
    """
    matching_fields = get_annotations(model_type, NoRead)
    for field in matching_fields:
        del dict[field]

    return dict


def to_dict_excluding_no_write(model: JsonSerializable) -> JsonDict:
    """Convert object to dict, excluding NoWrite fields"""
    return remove_no_write(type(model), model.to_dict())


def to_dict_excluding_no_read(model: type[JsonSerializable], data: dict[str, Any]):
    """Create object from dict, using defaults for NoRead fields"""
    no_read_fields = get_annotations(model, NoRead)

    # Filter out NoRead fields from input data
    filtered_data = {
        k: v for k, v in data.items()
        if k not in no_read_fields
    }

    return model.from_dict(filtered_data)


@dataclass
class JsonSerializable(Protocol):
    """Protocol for models that can be serialized to/from JSON"""
    def to_dict(self) -> JsonDict:
        return asdict(self)

    @classmethod
    def from_dict(cls, data: JsonDict | None) -> Self | None:
        if data is None:
            return None

        return cls(**data)


def custom_json_serializer(obj: JsonSerializable):
    if hasattr(obj, 'to_dict'):
        return obj.to_dict()
    raise TypeError(f"Object of type {type(obj)} is not JSON serializable")
