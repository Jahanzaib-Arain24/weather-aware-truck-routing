"""Pure geographic, polyline interpolation, and simplification helpers."""

from bisect import bisect_right
import math

EARTH_RADIUS_MILES = 3958.8


def haversine_miles(lat1: float, lng1: float, lat2: float, lng2: float) -> float:
    """Calculate great-circle distance in miles between two lat/lng points."""
    lat1_rad = math.radians(lat1)
    lat2_rad = math.radians(lat2)
    dlat = math.radians(lat2 - lat1)
    dlng = math.radians(lng2 - lng1)

    a = (
        math.sin(dlat / 2.0) ** 2
        + math.cos(lat1_rad) * math.cos(lat2_rad) * math.sin(dlng / 2.0) ** 2
    )
    c = 2.0 * math.atan2(math.sqrt(a), math.sqrt(1.0 - a))
    return EARTH_RADIUS_MILES * c


def interpolate_point_at_mile(
    coordinates: list[list[float]],
    cumulative_miles: list[float],
    cumulative_seconds: list[float],
    target_mile: float,
) -> tuple[float, float, float]:
    """Linearly interpolate (lat, lng, seconds) along a polyline at target_mile."""
    if not coordinates or len(coordinates) != len(cumulative_miles) or len(coordinates) != len(cumulative_seconds):
        raise ValueError("coordinates, cumulative_miles, and cumulative_seconds must be non-empty and equal length")

    if target_mile <= cumulative_miles[0]:
        lng, lat = coordinates[0]
        return float(lat), float(lng), float(cumulative_seconds[0])

    if target_mile >= cumulative_miles[-1]:
        lng, lat = coordinates[-1]
        return float(lat), float(lng), float(cumulative_seconds[-1])

    idx = bisect_right(cumulative_miles, target_mile)
    m0 = cumulative_miles[idx - 1]
    m1 = cumulative_miles[idx]
    span = m1 - m0
    ratio = 0.0 if span <= 0.0 else (target_mile - m0) / span

    lng0, lat0 = coordinates[idx - 1]
    lng1, lat1 = coordinates[idx]
    s0 = cumulative_seconds[idx - 1]
    s1 = cumulative_seconds[idx]

    lat = lat0 + ratio * (lat1 - lat0)
    lng = lng0 + ratio * (lng1 - lng0)
    seconds = s0 + ratio * (s1 - s0)
    return float(lat), float(lng), float(seconds)


def douglas_peucker(coordinates: list[list[float]], tolerance: float) -> list[list[float]]:
    """Simplify a polyline iteratively using the Douglas-Peucker algorithm."""
    n = len(coordinates)
    if n <= 2 or tolerance <= 0.0:
        return list(coordinates)

    keep = [False] * n
    keep[0] = True
    keep[-1] = True

    stack: list[tuple[int, int]] = [(0, n - 1)]
    while stack:
        start_idx, end_idx = stack.pop()
        if end_idx - start_idx <= 1:
            continue

        start_pt = coordinates[start_idx]
        end_pt = coordinates[end_idx]
        x1, y1 = start_pt[0], start_pt[1]
        x2, y2 = end_pt[0], end_pt[1]
        dx = x2 - x1
        dy = y2 - y1
        denom = math.hypot(dx, dy)

        max_dist = -1.0
        max_idx = -1

        if denom == 0.0:
            for i in range(start_idx + 1, end_idx):
                pt = coordinates[i]
                dist = math.hypot(pt[0] - x1, pt[1] - y1)
                if dist > max_dist:
                    max_dist = dist
                    max_idx = i
        else:
            cross_const = x2 * y1 - y2 * x1
            # Compare against tolerance * denom to avoid dividing inside the inner loop.
            scaled_tol = tolerance * denom
            for i in range(start_idx + 1, end_idx):
                pt = coordinates[i]
                scaled_dist = abs(dy * pt[0] - dx * pt[1] + cross_const)
                if scaled_dist > max_dist:
                    max_dist = scaled_dist
                    max_idx = i
            if max_dist > scaled_tol and max_idx != -1:
                keep[max_idx] = True
                stack.append((start_idx, max_idx))
                stack.append((max_idx, end_idx))
            continue

        if max_dist > tolerance and max_idx != -1:
            keep[max_idx] = True
            stack.append((start_idx, max_idx))
            stack.append((max_idx, end_idx))

    return [pt for pt, flag in zip(coordinates, keep) if flag]


def _radial_prefilter(
    coordinates: list[list[float]],
    min_dist_sq: float,
) -> list[list[float]]:
    """Fast O(N) pass removing consecutive points closer than sqrt(min_dist_sq)."""
    filtered = [coordinates[0]]
    last_x, last_y = coordinates[0][0], coordinates[0][1]
    for pt in coordinates[1:-1]:
        dx = pt[0] - last_x
        dy = pt[1] - last_y
        if dx * dx + dy * dy >= min_dist_sq:
            filtered.append(pt)
            last_x, last_y = pt[0], pt[1]
    filtered.append(coordinates[-1])
    return filtered


def simplify_polyline(
    coordinates: list[list[float]],
    max_points: int = 1500,
) -> list[list[float]]:
    """Simplify a polyline to at most max_points using pre-filtering + Douglas-Peucker."""
    if len(coordinates) <= max_points or len(coordinates) <= 2:
        return list(coordinates)

    xs = [pt[0] for pt in coordinates]
    ys = [pt[1] for pt in coordinates]
    diag = math.hypot(max(xs) - min(xs), max(ys) - min(ys)) or 1.0

    # Fast O(N) radial pre-filter when input is much larger than max_points.
    working = coordinates
    if len(working) > max_points * 2:
        step = diag / (max_points * 4)
        working = _radial_prefilter(working, step * step)
        target_working = int(max_points * 1.5)
        if len(working) > target_working:
            stride = max(2, len(working) // target_working + 1)
            working = [working[0]] + working[1:-1:stride] + [working[-1]]

    if len(working) <= max_points:
        return working

    low = 0.0
    high = diag
    best = [working[0], working[-1]]
    target_floor = int(max_points * 0.85)
    for _ in range(8):
        mid = (low + high) / 2.0
        candidate = douglas_peucker(working, mid)
        count = len(candidate)
        if count <= max_points:
            best = candidate
            if count >= target_floor:
                break
            high = mid
        else:
            low = mid

    return best


def sample_polyline_points(
    coordinates: list[list[float]],
    cumulative_miles: list[float],
    step_mi: float = 5.0,
) -> list[tuple[float, float]]:
    """Sample (lat, lng) points along a polyline roughly every step_mi miles."""
    total_mi = float(cumulative_miles[-1])
    if total_mi <= 0.0 or len(coordinates) < 2:
        return [(float(coordinates[0][1]), float(coordinates[0][0]))]

    dummy_secs = [0.0] * len(coordinates)
    points: list[tuple[float, float]] = []
    mile = 0.0
    while mile < total_mi:
        lat, lng, _ = interpolate_point_at_mile(coordinates, cumulative_miles, dummy_secs, mile)
        points.append((lat, lng))
        mile += step_mi

    end_lng, end_lat = coordinates[-1]
    points.append((float(end_lat), float(end_lng)))
    return points


def offset_via_points(
    coordinates: list[list[float]],
    cumulative_miles: list[float],
    fractions: tuple[float, ...] = (0.30, 0.50, 0.70),
    offset_ratio: float = 0.08,
    min_offset_mi: float = 25.0,
    max_offset_mi: float = 120.0,
) -> list[dict[str, float]]:
    """Generate perpendicular offset via-points on both sides of a route at given fractions."""
    total_mi = float(cumulative_miles[-1])
    if total_mi <= 0.0 or len(coordinates) < 2:
        return []

    offset_mi = min(max_offset_mi, max(min_offset_mi, total_mi * offset_ratio))
    dummy_secs = [0.0] * len(coordinates)
    delta_mi = min(5.0, total_mi * 0.02)
    via_points: list[dict[str, float]] = []

    for frac in fractions:
        target_mi = total_mi * frac
        lat, lng, _ = interpolate_point_at_mile(coordinates, cumulative_miles, dummy_secs, target_mi)
        lat_a, lng_a, _ = interpolate_point_at_mile(
            coordinates, cumulative_miles, dummy_secs, max(0.0, target_mi - delta_mi)
        )
        lat_b, lng_b, _ = interpolate_point_at_mile(
            coordinates, cumulative_miles, dummy_secs, min(total_mi, target_mi + delta_mi)
        )

        cos_lat = max(0.2, math.cos(math.radians(lat)))
        tx = (lng_b - lng_a) * 69.0 * cos_lat
        ty = (lat_b - lat_a) * 69.0
        t_len = math.hypot(tx, ty)
        if t_len == 0.0:
            continue

        # Unit perpendicular normals (+90 and -90 degrees)
        nx = -ty / t_len
        ny = tx / t_len

        dlat = (ny * offset_mi) / 69.0
        dlng = (nx * offset_mi) / (69.0 * cos_lat)

        via_points.append({"lat": round(lat + dlat, 5), "lng": round(lng + dlng, 5)})
        via_points.append({"lat": round(lat - dlat, 5), "lng": round(lng - dlng, 5)})

    return via_points


def route_overlap_ratio(
    candidate_coords: list[list[float]],
    candidate_cum_miles: list[float],
    existing_coords: list[list[float]],
    existing_cum_miles: list[float],
    sample_step_mi: float = 5.0,
    threshold_mi: float = 3.0,
) -> float:
    """Return the fraction of candidate's sample points within threshold_mi of existing route.

    Direction matters: this checks how much of `candidate` is covered by `existing`
    (not vice versa). Both routes are sampled roughly every `sample_step_mi` miles.
    """
    cand_pts = sample_polyline_points(candidate_coords, candidate_cum_miles, sample_step_mi)
    exist_pts = sample_polyline_points(existing_coords, existing_cum_miles, sample_step_mi)
    if not cand_pts or not exist_pts:
        return 0.0

    # Fast bounding filter: 3 miles is ~0.05 deg lat; 0.08 deg covers any valid lng at US lats.
    deg_limit = 0.08
    covered = 0
    for clat, clng in cand_pts:
        for elat, elng in exist_pts:
            if abs(clat - elat) <= deg_limit and abs(clng - elng) <= deg_limit:
                if haversine_miles(clat, clng, elat, elng) <= threshold_mi:
                    covered += 1
                    break

    return covered / len(cand_pts)


def line_offset_via_points(
    origin: dict[str, float],
    destination: dict[str, float],
    wave: int = 1,
    offset_ratio: float = 0.08,
    min_offset_mi: float = 25.0,
    max_offset_mi: float = 120.0,
) -> list[dict[str, float]]:
    """Generate perpendicular offset via-points from the straight origin->destination line.

    Wave 1 returns 3 points: 50% (+ and -) and 35% (+).
    Wave 2 returns 3 points: 65% (+ and -) and 35% (-).
    """
    o_lat, o_lng = float(origin["lat"]), float(origin["lng"])
    d_lat, d_lng = float(destination["lat"]), float(destination["lng"])
    straight_mi = haversine_miles(o_lat, o_lng, d_lat, d_lng)
    if straight_mi <= 0.0:
        return []

    offset_mi = min(max_offset_mi, max(min_offset_mi, straight_mi * offset_ratio))
    mid_lat = (o_lat + d_lat) / 2.0
    cos_lat = max(0.2, math.cos(math.radians(mid_lat)))

    tx = (d_lng - o_lng) * 69.0 * cos_lat
    ty = (d_lat - o_lat) * 69.0
    t_len = math.hypot(tx, ty)
    if t_len == 0.0:
        return []

    nx = -ty / t_len
    ny = tx / t_len

    specs = (
        [(0.50, 1.0), (0.50, -1.0), (0.35, 1.0)]
        if wave == 1
        else [(0.65, 1.0), (0.65, -1.0), (0.35, -1.0)]
    )

    via_points: list[dict[str, float]] = []
    for frac, sign in specs:
        base_lat = o_lat + frac * (d_lat - o_lat)
        base_lng = o_lng + frac * (d_lng - o_lng)
        pt_cos = max(0.2, math.cos(math.radians(base_lat)))
        dlat = (sign * ny * offset_mi) / 69.0
        dlng = (sign * nx * offset_mi) / (69.0 * pt_cos)
        via_points.append({"lat": round(base_lat + dlat, 5), "lng": round(base_lng + dlng, 5)})

    return via_points


def backtracking_fraction(
    coordinates: list[list[float]],
    cumulative_miles: list[float],
    sample_step_mi: float = 5.0,
) -> float:
    """Return fraction of ~5-mile steps where haversine distance to destination increases."""
    pts = sample_polyline_points(coordinates, cumulative_miles, sample_step_mi)
    if len(pts) < 2:
        return 0.0

    dest_lat, dest_lng = pts[-1]
    dists = [haversine_miles(lat, lng, dest_lat, dest_lng) for lat, lng in pts]
    steps = len(dists) - 1
    increasing = sum(1 for i in range(1, len(dists)) if dists[i] > dists[i - 1])
    return increasing / steps
