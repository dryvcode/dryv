"""Load a concrete EnginePort factory for the runnable API process."""

from __future__ import annotations

from importlib import import_module

from .port import EnginePort


class EngineFactoryError(RuntimeError):
    pass


def load_engine(factory_reference: str) -> EnginePort:
    module_name, separator, attribute_name = factory_reference.partition(":")
    if not separator or not module_name.strip() or not attribute_name.strip():
        raise EngineFactoryError("engine factory must use the form 'python.module:factory'")

    try:
        module = import_module(module_name)
    except ImportError as exc:
        raise EngineFactoryError(
            f"could not import engine factory module {module_name!r}: {exc}"
        ) from exc

    factory = getattr(module, attribute_name, None)
    if not callable(factory):
        raise EngineFactoryError(f"engine factory {factory_reference!r} is not callable")

    engine = factory()
    if not isinstance(engine, EnginePort):
        raise EngineFactoryError(
            f"engine factory {factory_reference!r} did not return an EnginePort"
        )
    return engine
