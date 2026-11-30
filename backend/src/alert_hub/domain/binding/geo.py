"""Геометрия геозон без PostGIS: попадание точки в круг и полигон круга для хранения (FR-2; AGENTS 1).

Геозона в TMS — точка с радиусом (TPOINTS), поэтому попадание проверяется одним геодезическим методом:
расстояние по большому кругу (формула гаверсинусов) от центра до точки не больше радиуса.
В отличие от сравнения «плоских» градусов, метод не искажается с широтой: градус долготы в Минске
короче градуса широты почти вдвое.
"""

import math

from alert_hub.domain.models.trip import Geofence, GeoPoint

EARTH_RADIUS_M = 6_371_008.8
"""Средний радиус Земли (IUGG). Ошибка сферической модели на радиусах геозон — доли процента."""


def distance_m(first: GeoPoint, second: GeoPoint) -> float:
    """Расстояние между точками по большому кругу, в метрах."""
    first_lat = math.radians(first.lat)
    second_lat = math.radians(second.lat)
    delta_lat = second_lat - first_lat
    delta_lon = math.radians(second.lon - first.lon)
    haversine = math.sin(delta_lat / 2) ** 2 + math.cos(first_lat) * math.cos(second_lat) * math.sin(delta_lon / 2) ** 2
    return 2 * EARTH_RADIUS_M * math.asin(min(1.0, math.sqrt(haversine)))


def is_inside(geofence: Geofence, point: GeoPoint) -> bool:
    """True, если точка в геозоне. Граница считается внутри: водитель стоит ровно на краю площадки."""
    return distance_m(geofence.center, point) <= geofence.radius_m


def circle_polygon(center: GeoPoint, radius_m: float, vertices: int) -> tuple[GeoPoint, ...]:
    """Многоугольник, вписанный в круг геозоны, — для поля Geofence.area (6.1) и карты в консоли.

    Проверка попадания идёт по кругу (is_inside), полигон только хранится и показывается.
    """
    angular_radius = radius_m / EARTH_RADIUS_M
    center_lat = math.radians(center.lat)
    center_lon = math.radians(center.lon)
    points = []
    for index in range(vertices):
        bearing = 2 * math.pi * index / vertices
        lat = math.asin(
            math.sin(center_lat) * math.cos(angular_radius)
            + math.cos(center_lat) * math.sin(angular_radius) * math.cos(bearing)
        )
        lon = center_lon + math.atan2(
            math.sin(bearing) * math.sin(angular_radius) * math.cos(center_lat),
            math.cos(angular_radius) - math.sin(center_lat) * math.sin(lat),
        )
        points.append(GeoPoint(lat=math.degrees(lat), lon=math.degrees(lon)))
    return tuple(points)
