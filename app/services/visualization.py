"""Server-generated, dependency-free SVG data for the PERT normal curve."""

import math


def normal_distribution_chart(chosen_path, width=760, height=310):
    """Build a normal-density curve and the area P(T <= target) for one path.

    The probability itself is taken from the existing PERT service result. The
    curve uses the same path TE and SD, standardized as z=(t-TE)/SD.
    """
    if not chosen_path:
        return {"available": False, "reason": "Belum ada jalur kritis."}

    mean = float(chosen_path["te"])
    sd = float(chosen_path["sd"])
    target = chosen_path.get("target")
    probability = chosen_path.get("probability")
    z_target = chosen_path.get("z")
    if sd <= 0:
        return {
            "available": False,
            "point_mass": True,
            "mean": mean,
            "target": target,
            "probability": probability,
            "reason": "SD = 0; distribusi normal kontinu tidak dapat digambar.",
        }
    if target is None or probability is None:
        return {
            "available": False,
            "point_mass": False,
            "mean": mean,
            "sd": sd,
            "reason": "Masukkan target untuk menggambar area probabilitas.",
        }

    plot_left, plot_right = 62.0, float(width - 26)
    plot_top, plot_bottom = 22.0, float(height - 48)
    # A ±6σ view keeps omitted normal tails negligible while preserving a
    # readable duration-axis scale for the usual target range.
    z_min, z_max = -6.0, 6.0
    marker_in_range = z_min <= z_target <= z_max
    marker_z = min(z_max, max(z_min, z_target))
    normalizer = math.sqrt(2 * math.pi)

    def pdf(z):
        # Density is expressed in project-duration units on the horizontal axis.
        return math.exp(-0.5 * z * z) / (normalizer * sd)

    def x_pixel(z):
        return plot_left + (z - z_min) / (z_max - z_min) * (plot_right - plot_left)

    peak = pdf(0)
    peak_y = plot_top + 7

    def y_pixel(z):
        return plot_bottom - pdf(z) / peak * (plot_bottom - peak_y)

    samples = []
    sample_count = 120
    for index in range(sample_count + 1):
        z = z_min + (z_max - z_min) * index / sample_count
        samples.append((z, x_pixel(z), y_pixel(z)))

    def path_line(points):
        return " ".join(
            ("M" if index == 0 else "L") + f" {x:.2f} {y:.2f}"
            for index, (_z, x, y) in enumerate(points)
        )

    curve_path = path_line(samples)
    area_points = [point for point in samples if point[0] <= marker_z]
    marker_x = x_pixel(marker_z)
    marker_y = y_pixel(marker_z)
    if not area_points:
        area_path = f"M {plot_left:.2f} {plot_bottom:.2f} L {plot_left:.2f} {plot_bottom:.2f} Z"
    else:
        area_path = (
            f"M {plot_left:.2f} {plot_bottom:.2f} "
            + " ".join(f"L {x:.2f} {y:.2f}" for _z, x, y in area_points)
            + f" L {marker_x:.2f} {marker_y:.2f} "
            + f"L {marker_x:.2f} {plot_bottom:.2f} Z"
        )

    ticks = []
    for z in (-4, -2, 0, 2, 4):
        if z_min <= z <= z_max:
            ticks.append({
                "x": x_pixel(z),
                "z": z,
                "day": mean + z * sd,
                "label": f"{mean + z * sd:.1f}",
            })

    return {
        "available": True,
        "point_mass": False,
        "width": width,
        "height": height,
        "plot_left": plot_left,
        "plot_right": plot_right,
        "plot_top": plot_top,
        "plot_bottom": plot_bottom,
        "curve_path": curve_path,
        "area_path": area_path,
        "marker_x": marker_x,
        "marker_y": marker_y,
        "marker_in_range": marker_in_range,
        "z_min": z_min,
        "z_max": z_max,
        "ticks": ticks,
        "mean": mean,
        "sd": sd,
        "target": float(target),
        "target_z": float(z_target) if z_target is not None else None,
        "probability": float(probability),
        "target_day_label": f"{float(target):.2f}",
    }
