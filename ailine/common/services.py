from abc import ABC, abstractmethod
from collections.abc import Callable
from typing import cast, override

class LifetimeProtocol[T](ABC):
    @abstractmethod
    def get(self) -> T: ...


class SingletonLifetime[T](LifetimeProtocol[T]):
    _instance: T

    def __init__(self, instance: T):
        self._instance = instance

    @override
    def get(self) -> T:
        return self._instance
    

class TransientLifetime[T](LifetimeProtocol[T]):
    _constructor_factory: Callable[[], T]

    def __init__(self, constructor_factory: Callable[[], T]):
        self._constructor_factory = constructor_factory

    @override
    def get(self) -> T:
        return self._constructor_factory()


class Services:
    """
    Basic global services provider. Supports singleton and transient scopes, both named
    and default.
    
    Usage: 

    ```
    # Registering a singleton
    db = SqliteDatabase(...)
    await db.initialize()
    Services.register_singleton(Database, db)

    # Registering a Transient
    Services.register_transient(Echo, lambda: create_echo("print", None))

    # Registering a named singleton
    Services.register_singleton(Channel, Channel("my-station"), "my-station")

    # Service retrieval
    db = Services.get(Database) # This will always be the same instance
    echo = Services.get(Echo)   # This will always be a new instance
    channel = Services.get(Channel, "my-station")
    ```
    """

    _services: dict[tuple[type, str | None], LifetimeProtocol[object]] = dict()
    
    @classmethod
    def register_singleton[T](cls, base: type[T], instance: T, name: str | None = None) -> None:
        """
        Register a service instance in the Singleton scope. All future get() calls will 
        receive the exact same instance.
        """
        s = cls._services.get((base, name))
        if s is not None:
            raise Exception(f"Service already registered for type '{base.__name__}' with (optional/no) name '{name}'")

        cls._services[(base, name)] = SingletonLifetime(instance)

    @classmethod 
    def register_transient[T](cls, base: type[T], callback: Callable[[], T], name: str | None = None) -> None:
        """
        Register a service instance with a Transient lifetime. All future calls will
        receive a new instance of the Service using the supplied factory/constructor.
        """
        s = cls._services.get((base, name))
        if s is not None:
            raise Exception(f"Service already registered for type '{base.__name__}' with (optional/no) name '{name}'")
        
        cls._services[(base, name)] = TransientLifetime(callback)
    
    @classmethod
    def get[T](cls, service_type: type[T], name: str | None = None) -> T:
        s = cls._services.get((service_type, name))
        if s is None:
            raise KeyError(
                f"Unknown service '{service_type.__name__}' with (optional/no) name '{name}' requested. Ensure service registration before calling 'get'.", 
                service_type)
        
        return cast(T, s.get())
    
    @classmethod
    def clear(cls) -> None:
        """Clear all injected services. Useful for testing."""
        cls._services.clear()