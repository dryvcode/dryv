import 'out/lib/client.dart';

void main() {
  final payload = <String, Object?>{
    'title': {'text': 'Karibu', 'language': 'sw', 'isFallback': false, 'direction': 'ltr'},
    'labels': {'KE': 'Kenya'},
    'translations': {'sw': {'text': 'Karibu', 'language': 'sw', 'isFallback': false, 'direction': 'ltr'}},
    'sections': [{'heading': {'text': 'Places', 'language': 'en', 'isFallback': true, 'direction': 'ltr'}, 'labels': {'a': 'A'}}],
    'location': {'type': 'Point', 'coordinates': [36.8, -1.3]}
  };
  final response = Response.fromJson(payload);
  if (response.title.language != 'sw' || response.labels['KE'] != 'Kenya' || response.translations['sw']?.text != 'Karibu' || response.sections.single.heading.isFallback != true || response.location.type != 'Point') throw StateError('Typed response lost data');
  final roundTrip = Response.fromJson(response.toJson());
  if (roundTrip.sections.single.labels['a'] != 'A') throw StateError('Nested roundtrip failed');
  try { GeoJson.fromJson({'type': 'Point', 'coordinates': ['bad', 2]}); throw StateError('Invalid geometry accepted'); } on FormatException { /* expected */ }
}
