"""Estimate two independent lateral scales from a reference triangle."""

from dataclasses import dataclass
from math import atan2, cos, degrees, hypot, isfinite, radians, sqrt, sumprod


@dataclass(frozen=True)
class TriangleFit:
    x_scale: float
    y_scale: float
    first_error: float
    second_error: float
    angle_error: float


def fit_triangle(first: tuple[float, float], second: tuple[float, float],
                 first_nm: float, second_nm: float, angle_deg: float) -> TriangleFit:
    """Fit squared scales to the normalized lengths and dot product of two sides."""
    if not (isfinite(first_nm) and first_nm > 0 and isfinite(second_nm) and second_nm > 0):
        raise ValueError("Enter two positive lengths in nm.")
    if not 0 < angle_deg < 180:
        raise ValueError("Enter an angle between 0° and 180°.")
    length_a, length_b = hypot(*first), hypot(*second)
    if not all(isfinite(length) and length > 0 for length in (length_a, length_b)):
        raise ValueError("Select three distinct points with finite coordinates.")
    ax, ay = (component / length_a for component in first)
    bx, by = (component / length_b for component in second)
    if abs(ax * by - ay * bx) < 1e-3:
        raise ValueError("The points are nearly collinear. Pick two well-separated directions.")

    # Normalize by the reference lengths so neither side dominates due to its size.
    ax, ay = (component / first_nm for component in first)
    bx, by = (component / second_nm for component in second)
    col_x, col_y = (ax * ax, bx * bx, ax * bx), (ay * ay, by * by, ay * by)
    norm_x, norm_y = hypot(*col_x), hypot(*col_y)
    if not all(isfinite(norm) and norm > 0 for norm in (norm_x, norm_y)):
        raise ValueError("The reference lengths give a scale outside the numerical range.")

    # QR for the two-column least-squares system avoids squaring its condition number.
    u = tuple(value / norm_x for value in col_x)
    v = tuple(value / norm_y for value in col_y)
    projection = sumprod(u, v)
    remainder = tuple(y - projection * x for x, y in zip(u, v))
    remainder_norm = hypot(*remainder)
    if remainder_norm < 1e-6:
        raise ValueError("The selected triangle cannot reliably distinguish X and Y scale.")
    target = (1.0, 1.0, cos(radians(angle_deg)))
    beta = sumprod((value / remainder_norm for value in remainder), target) / remainder_norm
    qx = (sumprod(u, target) - projection * beta) / norm_x
    qy = beta / norm_y
    if not all(isfinite(value) and value > 0 for value in (qx, qy)):
        raise ValueError("These measurements do not give two positive scale factors.")

    sx, sy = sqrt(qx), sqrt(qy)
    ax, ay = first[0] * sx, first[1] * sy
    bx, by = second[0] * sx, second[1] * sy
    fitted_a, fitted_b = hypot(ax, ay), hypot(bx, by)
    if not all(isfinite(length) and length > 0 for length in (fitted_a, fitted_b)):
        raise ValueError("The fitted lengths are outside the numerical range.")
    ax, ay, bx, by = ax / fitted_a, ay / fitted_a, bx / fitted_b, by / fitted_b
    fitted_angle = degrees(atan2(abs(ax * by - ay * bx), ax * bx + ay * by))
    return TriangleFit(sx, sy, fitted_a - first_nm, fitted_b - second_nm, fitted_angle - angle_deg)
