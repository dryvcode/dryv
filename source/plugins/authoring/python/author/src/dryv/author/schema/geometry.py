"""Geometry declarations and named GeoJSON value contracts."""

from dryv.author.contracts.schema.geometry import GeometryAxes as GeometryAxes
from dryv.author.contracts.schema.geometry import GeometryCollection as GeometryCollection
from dryv.author.contracts.schema.geometry import GeometryKind as GeometryKind
from dryv.author.contracts.schema.geometry import GeometryValue as GeometryValue
from dryv.author.contracts.schema.geometry import LineString as LineString
from dryv.author.contracts.schema.geometry import MultiLineString as MultiLineString
from dryv.author.contracts.schema.geometry import MultiPoint as MultiPoint
from dryv.author.contracts.schema.geometry import MultiPolygon as MultiPolygon
from dryv.author.contracts.schema.geometry import Point as Point
from dryv.author.contracts.schema.geometry import Polygon as Polygon

ANY = GeometryKind.ANY
POINT = GeometryKind.POINT
LINESTRING = GeometryKind.LINESTRING
POLYGON = GeometryKind.POLYGON
MULTIPOINT = GeometryKind.MULTIPOINT
MULTILINESTRING = GeometryKind.MULTILINESTRING
MULTIPOLYGON = GeometryKind.MULTIPOLYGON
COLLECTION = GeometryKind.COLLECTION
XY = GeometryAxes.XY
XYZ = GeometryAxes.XYZ
XYM = GeometryAxes.XYM
XYZM = GeometryAxes.XYZM

__all__ = [
    "ANY",
    "COLLECTION",
    "LINESTRING",
    "MULTILINESTRING",
    "MULTIPOINT",
    "MULTIPOLYGON",
    "POINT",
    "POLYGON",
    "XY",
    "XYM",
    "XYZ",
    "XYZM",
    "GeometryAxes",
    "GeometryCollection",
    "GeometryKind",
    "GeometryValue",
    "LineString",
    "MultiLineString",
    "MultiPoint",
    "MultiPolygon",
    "Point",
    "Polygon",
]
