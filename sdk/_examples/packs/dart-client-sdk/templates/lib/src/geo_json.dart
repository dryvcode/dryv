/// RFC 7946 geometry wire value. Coordinate depth follows the discriminant.
class GeoJson {
  GeoJson._(this.type, this.coordinates, this.geometries);
  final String type;
  final Object? coordinates;
  final List<GeoJson>? geometries;
  factory GeoJson.fromJson(Map<String, Object?> json) {
    final type = json['type'] as String;
    const depth = {
      'Point': 1,
      'MultiPoint': 2,
      'LineString': 2,
      'MultiLineString': 3,
      'Polygon': 3,
      'MultiPolygon': 4,
    };
    if (type == 'GeometryCollection') {
      final geometries = (json['geometries'] as List<Object?>)
          .map((item) => GeoJson.fromJson(item as Map<String, Object?>))
          .toList();
      return GeoJson._(type, null, geometries);
    }
    final expected = depth[type];
    if (expected == null)
      throw FormatException('Unknown GeoJSON geometry: $type');
    void validate(Object? value, int nesting) {
      if (nesting == 0) {
        if (value is! num || !value.isFinite)
          throw const FormatException('Expected finite coordinate');
        return;
      }
      if (value is! List<Object?>)
        throw const FormatException('Expected coordinate array');
      if (nesting == 1 && value.length < 2)
        throw const FormatException('Expected position');
      for (final item in value) validate(item, nesting - 1);
    }

    validate(json['coordinates'], expected);
    return GeoJson._(type, json['coordinates'], null);
  }
  Map<String, Object?> toJson() => {
    'type': type,
    if (geometries != null)
      'geometries': geometries!.map((item) => item.toJson()).toList()
    else
      'coordinates': coordinates,
  };
}
