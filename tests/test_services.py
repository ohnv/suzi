
from abc import ABC, abstractmethod
from ailine.common.services import Services

class ServiceTestBaseClass(ABC):
    @abstractmethod
    def get(self) -> int: ...

    @abstractmethod
    def set(self, val: int) -> None: ...

class ServiceTestClassA(ServiceTestBaseClass):
    def __init__(self, val: int):
        self.val = val

    def get(self) -> int:
        return self.val
    
    def set(self, val: int) -> None:
        self.val = val

class ServiceTestClassB(ServiceTestBaseClass):
    def __init__(self, a: int, b: int):
        self.a = a
        self.b = b

    def test(self) -> None:
        self.a = 777

def test_services_singleton():
    """
    Insert and retrieve a singleton, ensuring updates to the singleton affect the global 
    instance.
    """
    INITIAL_VAL = 10
    CHANGED_VAL = 20

    Services.register_singleton(ServiceTestBaseClass, ServiceTestClassA(INITIAL_VAL))

    res_a = Services.get(ServiceTestBaseClass)
    assert res_a.get() == INITIAL_VAL

    res_a.set(CHANGED_VAL)
    assert res_a.get() == CHANGED_VAL

    res_b = Services.get(ServiceTestBaseClass)
    assert res_b.get() == CHANGED_VAL

    res_b.set(INITIAL_VAL)
    assert res_a.get() == res_b.get()

    Services.clear()

def test_services_transient():
    """
    Insert and retrieve multiple 'transient' service instances, insuring they are NOT
    linked.
    """
    INITIAL_VAL = 10
    CHANGED_VAL = 20

    Services.register_transient(ServiceTestBaseClass, lambda: ServiceTestClassA(INITIAL_VAL))

    res_a = Services.get(ServiceTestBaseClass)
    assert res_a.get() == INITIAL_VAL

    res_a.set(CHANGED_VAL)
    assert res_a.get() == CHANGED_VAL

    # Ensure our new instance still has the original value as defined by the factory method
    res_b = Services.get(ServiceTestBaseClass)
    assert res_b.get() == INITIAL_VAL

    Services.clear()
