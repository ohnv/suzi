class TypeRegistry:
    """
    Stores str:type registrations, allowing you to retrieve class definitions 
    easily at runtime.
    
    Primarily used for converting polymorphic datatypes stored within the 
    database into their registered type.

    Usage:
    ```
    type_registry = Services.get(TypeRegistry)
    type_registry.register_type("my-custom-type", MyCustomType)

    req_type = type_registry.get_type("my-custom-type")
    #req_type is now MyCustomType
    ```
    """
    _registry: dict[str, type]

    def __init__(self):
        self._registry = dict()

    def register_type(self, type: str, data_class: type):
        if self._registry.get(type) is not None:
            raise KeyError("Cannot register the same type twice")
        
        self._registry[type] = data_class

    def get_type(self, type: str) -> type:
        return self._registry[type]