from abc import ABC, abstractmethod
import inspect
import logging
from typing import Literal, override
from textual import Logger as TextualLogger

EchoBackend = Literal["textual", "logger", "print"]

# Note: Unsure if I will keep using this. It basically allows us to use the 
# basic features of print, logger, and textuals logger interchangeably. 
# Semi-useful for test purposes, specifically tests which don't involve Textual 
# (as Textuals logger doesn't output anything at all in that case)
class Echo(ABC):
    """
    Unified logging interface for TUI/CLI apps - whether running as part of a Textual 
    app, within tests, or something else. 
    
    Various backends (currently Textual's logger, the default logger, and 'print') are
    supported using adapters.

    Create an Echo using the create_echo helper method below.
    """    
    @abstractmethod
    def debug(self, *args: object, **kwargs: object) -> None:
        """Log at DEBUG level."""
        pass
    
    @abstractmethod
    def info(self, *args: object, **kwargs: object) -> None:
        """Log at INFO level."""
        pass
    
    @abstractmethod
    def warning(self, *args: object, **kwargs: object) -> None:
        """Log at WARNING level."""
        pass
    
    @abstractmethod
    def error(self, *args: object, **kwargs: object) -> None:
        """Log at ERROR level."""
        pass


class _StdLoggerAdapter(Echo):
    """
    Adapter for standard logging.Logger. Makes it behave more like how print() and 
    Textuals logger behave, in that you can pass multiple strings AND objects to them, 
    and they will be stringified as need
    """
    
    def __init__(self, logger: logging.Logger) -> None:
        self._logger: logging.Logger = logger
    
    def _log(self, level: int, *args: object, **kwargs: object) -> None:
        if args:
            message = " ".join(str(arg) for arg in args)
            self._logger.log(level, message, **kwargs, stacklevel=3)
        else:
            # Fallback if no args
            self._logger.log(level, "", **kwargs, stacklevel=3)
    
    @override
    def debug(self, *args: object, **kwargs: object) -> None:
        self._log(10, *args, **kwargs)
    
    @override
    def info(self, *args: object, **kwargs: object) -> None:
        self._log(20, *args, **kwargs)
    
    @override
    def warning(self, *args: object, **kwargs: object) -> None:
        self._log(30, *args, **kwargs)
    
    @override
    def error(self, *args: object, **kwargs: object) -> None:
        self._log(40, *args, **kwargs)


class _PrintAdapter(Echo):
    """Adapter for basic print() method"""
    def __init__(self) -> None:
        ...

    def _print_with_context(self, level: str, *args: object, **kwargs: object) -> None:
        # Get stack information
        stack = inspect.stack()
        caller = stack[2]  
        
        split = caller.filename.split('/')
        file = split[-1]
        location = f"{file}:{caller.lineno}"

        print(f"[{level}] {location} - ", *args, **kwargs)

    @override
    def debug(self, *args: object, **kwargs: object) -> None:
        self._print_with_context("DEBUG", *args, **kwargs)
    
    @override
    def info(self, *args: object, **kwargs: object) -> None:
        self._print_with_context("INFO", *args, **kwargs)
    
    @override
    def warning(self, *args: object, **kwargs: object) -> None:
        self._print_with_context("WARNING", *args, **kwargs,)
    
    @override
    def error(self, *args: object, **kwargs: object) -> None:
        self._print_with_context("ERROR", *args, **kwargs)


def create_echo(backend_type: EchoBackend, backend_logger: logging.Logger | TextualLogger | None) -> Echo:
    """Factory to create the appropriate Echo adapter."""
    if backend_type == "textual":
        if not isinstance(backend_logger, TextualLogger):
            raise TypeError("For 'textual' backend, provide a textual.Logger")
        
        return backend_logger # type: ignore
    
    if backend_type == "logger":
        if not isinstance(backend_logger, logging.Logger):
            raise TypeError("For 'std' backend, provide a logging.Logger")
        
        return _StdLoggerAdapter(backend_logger)
    
    elif backend_type == "print":
        if backend_logger is not None:
            raise TypeError("For 'print' backend, simply don't provide a logger implementation")
        
        return _PrintAdapter()