"""Named GeoJSON values; coordinate dimensions remain an Engine/runtime check."""

from __future__ import annotations

from enum import StrEnum
from typing import Literal, TypeAlias, TypedDict

Position: TypeAlias = list[float]


class Point(TypedDict):
    type: Literal["Point"]
    coordinates: Position


class LineString(TypedDict):
    type: Literal["LineString"]
    coordinates: list[Position]


class Polygon(TypedDict):
    type: Literal["Polygon"]
    coordinates: list[list[Position]]


class MultiPoint(TypedDict):
    type: Literal["MultiPoint"]
    coordinates: list[Position]


class MultiLineString(TypedDict):
    type: Literal["MultiLineString"]
    coordinates: list[list[Position]]


class MultiPolygon(TypedDict):
    type: Literal["MultiPolygon"]
    coordinates: list[list[list[Position]]]


class GeometryCollection(TypedDict):
    type: Literal["GeometryCollection"]
    geometries: list[GeometryValue]


GeometryValue: TypeAlias = (
    Point | LineString | Polygon | MultiPoint | MultiLineString | MultiPolygon | GeometryCollection
)


class GeometryKind(StrEnum):
    ANY = "any"
    POINT = "point"
    LINESTRING = "linestring"
    POLYGON = "polygon"
    MULTIPOINT = "multipoint"
    MULTILINESTRING = "multilinestring"
    MULTIPOLYGON = "multipolygon"
    COLLECTION = "geometrycollection"


class GeometryAxes(StrEnum):
    XY = "xy"
    XYZ = "xyz"
    XYM = "xym"
    XYZM = "xyzm"
