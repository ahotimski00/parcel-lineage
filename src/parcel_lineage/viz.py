"""Optional plotting helpers. Requires matplotlib: ``pip install parcel-lineage[viz]``.

Kept out of the core dependencies so the library and its tests stay lightweight.
"""

from __future__ import annotations

from contextlib import contextmanager

import pandas as pd


def plot_top_owners(
    df: pd.DataFrame,
    *,
    canonical: str = "canonical",
    owner: str = "owner",
    acres: str = "acres",
    n: int = 12,
    exclude: tuple[str, ...] = (),
    title: str = "Largest landowners (reconciled)",
):
    """Horizontal bar chart of the largest holders after owner reconciliation.

    Bars whose owner had more than one raw spelling merged are highlighted and
    labeled, so the payoff of reconciliation is visible at a glance. Returns the
    matplotlib Figure.
    """
    import matplotlib.pyplot as plt

    totals = df.groupby(canonical)[acres].sum()
    for name in exclude:
        totals = totals.drop(name, errors="ignore")
    totals = totals.sort_values(ascending=False).head(n)[::-1]
    names = list(totals.index)

    variants = {
        name: df.loc[df[canonical] == name, owner].nunique() for name in names
    }
    merged = "#2f6f4e"
    single = "#a9c9a9"
    colors = [merged if variants[name] > 1 else single for name in names]

    fig, ax = plt.subplots(figsize=(10, 6))
    ax.barh(range(len(names)), totals.to_numpy(), color=colors)
    ax.set_yticks(range(len(names)), names)
    for i, name in enumerate(names):
        value = totals.iloc[i]
        note = f"   [{variants[name]} names merged]" if variants[name] > 1 else ""
        ax.text(value, i, f"  {value:,.0f} ac{note}", va="center", fontsize=9)

    ax.set_xlabel("Acres owned (names reconciled)")
    ax.set_title(title)
    handles = [
        plt.Rectangle((0, 0), 1, 1, color=merged),
        plt.Rectangle((0, 0), 1, 1, color=single),
    ]
    ax.legend(handles, ["names merged", "single name"], loc="lower right")
    fig.tight_layout()

    # Expand the x-axis so no value label overflows the axes. Solve, per bar,
    # for the axis range at which the bar plus its fixed-width label still fits.
    fig.canvas.draw()
    renderer = fig.canvas.get_renderer()  # type: ignore[attr-defined]
    axis_w = ax.get_window_extent(renderer).width
    needed = float(totals.max())
    for i, txt in enumerate(ax.texts):
        label_w = txt.get_window_extent(renderer).width
        if label_w < axis_w:
            needed = max(needed, float(totals.iloc[i]) / (1 - label_w / axis_w))
    ax.set_xlim(0, needed * 1.03)
    return fig




# Ownership map styling. The six owner colors were checked for colorblind safety
# (OKLab distance under simulated protanopia and deuteranopia, Machado 2009): every
# pair stays distinguishable, not only neighbors, because on a map any two holdings
# can end up side by side and the legend has to be matched by color alone.
OWNER_COLORS = ("#5c4ca7", "#b9683b", "#d3a82d", "#8f82e2", "#2fa89b", "#8a3348")
_SURFACE = "#f2efed"  # warm paper background
_INK = "#1c1c1c"
_INK2 = "#55524e"
_MUTED = "#8a8680"
_BASE = "#e6e2dd"  # county fill under the parcels: shows lakes and small lots
_CONTEXT = "#dcd7d1"  # every parcel that is not highlighted
_CONTEXT_EDGE = "#ebe7e3"
_OUTLINE = "#b9b3ac"
_RULE = "#cfc9c2"
_FONTS = ("Roboto", "Helvetica Neue", "Helvetica", "Arial", "DejaVu Sans")
_METERS_PER_MILE = 1609.344


def _font() -> str:
    from matplotlib import font_manager

    available = {f.name for f in font_manager.fontManager.ttflist}
    return next((name for name in _FONTS if name in available), "DejaVu Sans")


@contextmanager
def _element(fig, gid: str):
    """Tag every figure-level artist created inside the block with ``gid``.

    Each map element (title, map, legend, ...) carries its own gid, so a layout
    tool can draw the elements one at a time and move them independently.
    """
    before = {id(a) for a in (*fig.axes, *fig.texts, *fig.artists)}
    yield
    for artist in (*fig.axes, *fig.texts, *fig.artists):
        if id(artist) not in before:
            artist.set_gid(gid)


def _wrap(fig, text: str, width_in: float, size: float, weight: str = "normal") -> str:
    """Greedy word wrap of ``text`` to ``width_in`` inches, measured in the real font."""
    from matplotlib.font_manager import FontProperties

    renderer = fig.canvas.get_renderer()
    prop = FontProperties(family=_font(), size=size, weight=weight)
    lines: list[str] = []
    line = ""
    for word in text.split():
        trial = f"{line} {word}".strip()
        width_px, _, _ = renderer.get_text_width_height_descent(trial, prop, ismath=False)
        if line and width_px / fig.dpi > width_in:
            lines.append(line)
            line = word
        else:
            line = trial
    lines.append(line)
    return "\n".join(lines)


def _scale_bar(fig, x: float, y: float, meters_per_unit: float, k: float = 1.0) -> None:
    """Draw a 0-5-10 mile bar with its left end at figure fraction (x, y).

    ``k`` sizes the ticks and labels; the bar's length always follows the map.
    """
    from matplotlib.lines import Line2D

    w_in, h_in = fig.get_size_inches()
    miles = 10
    length = miles * _METERS_PER_MILE / meters_per_unit
    tick = 0.035 * k / h_in
    style = {"color": _INK2, "lw": 0.6 * k, "transform": fig.transFigure,
             "solid_capstyle": "butt"}
    fig.add_artist(Line2D([x, x + length], [y, y], **style))
    for frac in (0, 0.5, 1):
        xi = x + frac * length
        fig.add_artist(Line2D([xi, xi], [y, y + tick], **style))
        fig.text(xi, y + tick + 0.03 * k / h_in, f"{miles * frac:g}", fontsize=6.4 * k,
                 color=_INK2, ha="center", va="bottom")
    fig.text(x + length + 0.06 * k / w_in, y, "miles", fontsize=6.4 * k, color=_INK2,
             ha="left", va="center")


def _north_arrow(fig, x: float, y: float, rotation: float = 0.0, k: float = 1.0) -> None:
    """A north arrow (filled triangle over an N) with the N's base centered at (x, y).

    The whole glyph turns ``rotation`` degrees counterclockwise about (x, y), so it
    keeps pointing north on a turned map, and is sized by ``k``.
    """
    import math

    from matplotlib.patches import Polygon

    w_in, h_in = fig.get_size_inches()
    c, s = math.cos(math.radians(rotation)), math.sin(math.radians(rotation))

    def place(dx: float, dy: float) -> tuple[float, float]:
        """An offset in inches from (x, y), turned and scaled, as figure fractions."""
        dx, dy = dx * k, dy * k
        return x + (dx * c - dy * s) / w_in, y + (dx * s + dy * c) / h_in

    fig.add_artist(Polygon(
        [place(-0.045, 0.13), place(0.045, 0.13), place(0.0, 0.24)], closed=True,
        facecolor=_INK2, edgecolor="none", transform=fig.transFigure,
    ))
    text = fig.text(x, y, "N", fontsize=6.4 * k, fontweight="bold", color=_INK2,
                    ha="center", va="bottom")
    if rotation:
        text.set_rotation(rotation)
        text.set_rotation_mode("anchor")


def plot_owner_map(
    gdf,
    highlight: list[str],
    *,
    canonical: str = "canonical",
    acres: str = "acres",
    title: str = "Parcel ownership",
    subtitle: str | None = None,
    description: str | None = None,
    context_label: str = "Other parcels",
    colors: tuple[str, ...] | list[str] = OWNER_COLORS,
    locator=None,
    locator_focus=None,
    locator_label: str | None = None,
    author: str | None = None,
    sources: str | list[str] | None = None,
    created: str | None = None,
    crs=None,
    rotation: float = 0.0,
    scales: dict[str, float] | None = None,
    figsize: tuple[float, float] = (5.0, 5.0 * 1344 / 1260),
    title_xy: tuple[float, float] = (0.048, 0.95875),
    title_width: float | None = None,
    map_box: tuple[float, float, float, float] = (0.048, 0.056, 0.62, 0.772),
    legend_xy: tuple[float, float] = (0.51, 0.845),
    legend_width: float = 0.446,
    scale_bar: tuple[float, float] | None = (0.51, 0.375),
    north_arrow: tuple[float, float] | None = (0.735, 0.364),
    locator_box: tuple[float, float, float, float] = (0.682, 0.115, 0.274, 0.2),
    footer_xy: tuple[float, float] = (0.048, 0.0225),
    description_box: tuple[float, float, float] | None = None,
):
    """Map the parcels, coloring the largest owners over the rest of the county.

    ``gdf`` is a GeoDataFrame from :func:`parcel_lineage.loaders.fetch_parcels_gdf`
    with a reconciled ``canonical`` column; ``highlight`` is the ordered list of
    owners to color (largest first, up to six). Every other parcel is drawn as
    quiet gray context, and the legend lists each highlighted owner's total
    ``acres``. Optional furniture: a locator inset (``locator`` = context
    polygons such as the state's counties, ``locator_focus`` = the mapped area,
    which is also drawn under the parcels so lakes and small lots read as gaps),
    a scale bar and north arrow, a short ``description`` paragraph, and a credit
    line (``author``, ``sources`` as one string or a list of parts, and, if given,
    ``created``).

    The map is projected to ``crs`` (default: the local UTM zone). The figure is
    sized to be shown about 480 px wide; save it at ``dpi=252`` for a
    1260 x 1344 px PNG that stays sharp on 2x screens. Element positions are
    figure fractions so they can be tuned per area: ``title_xy`` is the top left
    of the title (``title_width``, if given, wraps the title and subtitle to that
    width), ``map_box`` the ``(left, bottom, width, height)`` the map fits inside
    (top-left aligned), ``legend_xy`` the top left of the legend and
    ``legend_width`` its width, ``scale_bar`` and ``north_arrow`` their bottom-left
    and bottom-center points (``None`` hides them), ``locator_box`` the inset
    rect, ``footer_xy`` the left end of the credit line's baseline, and
    ``description_box`` the ``(left, top, width)`` of the description (it is only
    drawn when this is given). Each element's artists carry a gid (``title``,
    ``map``, ``legend``, ``scale_bar``, ``north_arrow``, ``locator``, ``footer``,
    ``description``) for layout tools.

    ``rotation`` turns the map counterclockwise by that many degrees about its
    center, at the same scale; the north arrow turns with it so it keeps pointing
    north. ``scales`` sizes elements by a factor, keyed by gid: the map grows
    about its center (the scale bar's length follows it), the locator about its
    bottom center, and the other elements about their anchor point.
    """
    import matplotlib.pyplot as plt
    from matplotlib.lines import Line2D
    from matplotlib.patches import Rectangle

    owners = [name for name in highlight if (gdf[canonical] == name).any()]
    if len(owners) > len(colors):
        raise ValueError(
            f"highlight at most {len(colors)} owners: more map colors than that are "
            "not reliably distinguishable"
        )
    crs = crs or gdf.estimate_utm_crs()
    parcels = gdf.to_crs(crs)
    focus = locator_focus.to_crs(crs) if locator_focus is not None else None
    totals = parcels.groupby(canonical)[acres].sum()

    def size(gid: str) -> float:
        return float((scales or {}).get(gid, 1.0))

    w_in, h_in = figsize
    with plt.rc_context({"font.family": _font(), "text.color": _INK}):
        fig = plt.figure(figsize=figsize, dpi=252, facecolor=_SURFACE)

        with _element(fig, "title"):
            tx, ty = title_xy
            k = size("title")
            head = title
            if title_width:
                head = _wrap(fig, title, title_width * k * w_in, 13.5 * k, "bold")
            text = fig.text(tx, ty, head, fontsize=13.5 * k, fontweight="bold",
                            color=_INK, ha="left", va="top")
            # Line spacing only for wrapped text: it nudges single lines too.
            if "\n" in head:
                text.set_linespacing(1.15)
            if subtitle:
                sub = subtitle
                if title_width:
                    sub = _wrap(fig, subtitle, title_width * k * w_in, 8.8 * k)
                drop = (0.28 + head.count("\n") * 0.216) * k
                text = fig.text(tx, ty - drop / h_in, sub, fontsize=8.8 * k, color=_INK2,
                                ha="left", va="top")
                if "\n" in sub:
                    text.set_linespacing(1.35)

        with _element(fig, "map"):
            ax = fig.add_axes(map_box)
            ax.set_axis_off()
            ax.set_anchor("NW")
            frame = focus if focus is not None else parcels
            x0, y0, x1, y1 = frame.total_bounds
            pad = 0.01 * max(x1 - x0, y1 - y0)
            cx, cy = (x0 + x1) / 2, (y0 + y1) / 2
            holdings = parcels[parcels[canonical].isin(owners)].dissolve(by=canonical)
            shown, base, held = parcels, focus, holdings
            if rotation:
                def turn(layer):
                    return layer.set_geometry(layer.geometry.rotate(rotation, origin=(cx, cy)))

                shown, held = turn(parcels), turn(holdings)
                base = turn(focus) if focus is not None else None
            if base is not None:
                base.plot(ax=ax, color=_BASE, edgecolor="none")
            shown.plot(ax=ax, color=_CONTEXT, edgecolor=_CONTEXT_EDGE, linewidth=0.18)
            for name, color in zip(owners, colors):
                # A thin background-colored rim keeps touching holdings apart.
                held.loc[[name]].plot(ax=ax, color=color, edgecolor=_SURFACE,
                                      linewidth=0.5)
            if base is not None:
                base.boundary.plot(ax=ax, color=_OUTLINE, linewidth=0.5)
            ax.set_xlim(x0 - pad, x1 + pad)
            ax.set_ylim(y0 - pad, y1 + pad)
            ax.set_aspect("equal")
            ax.apply_aspect()
            k = size("map")
            if rotation or k != 1:
                # Turn and resize about the frame's center: the axes grows or shrinks
                # around that point to fit the turned outline at the new scale.
                pos = ax.get_position()
                per_x = k * pos.width / (x1 - x0 + 2 * pad)
                per_y = k * pos.height / (y1 - y0 + 2 * pad)
                rx0, ry0, rx1, ry1 = (base if base is not None else shown).total_bounds
                half_w = max(cx - rx0, rx1 - cx) + pad
                half_h = max(cy - ry0, ry1 - cy) + pad
                mid_x, mid_y = (pos.x0 + pos.x1) / 2, (pos.y0 + pos.y1) / 2
                ax.set_anchor("C")
                ax.set_position((mid_x - half_w * per_x, mid_y - half_h * per_y,
                                 2 * half_w * per_x, 2 * half_h * per_y))
                ax.set_xlim(cx - half_w, cx + half_w)
                ax.set_ylim(cy - half_h, cy + half_h)
                ax.apply_aspect()

        # Legend: swatch, owner, and acres right-aligned in a column.
        with _element(fig, "legend"):
            lx, ly = legend_xy
            k = size("legend")
            right = lx + legend_width * k
            row, swatch = 0.18 * k / h_in, 0.12 * k
            rows = [(name, color, _INK) for name, color in zip(owners, colors)]
            rows.append((context_label, _CONTEXT, _INK2))
            fig.text(lx, ly, "Owner", fontsize=7.4 * k, color=_MUTED, ha="left",
                     va="baseline")
            fig.text(right, ly, "Acres", fontsize=7.4 * k, color=_MUTED, ha="right",
                     va="baseline")
            fig.add_artist(Line2D([lx, right], [ly - 0.07 * k / h_in] * 2, color=_RULE,
                                  lw=0.5 * k, transform=fig.transFigure))
            for i, (name, color, ink) in enumerate(rows):
                y = ly - 0.22 * k / h_in - i * row
                fig.add_artist(Rectangle(
                    (lx, y - 0.025 * k / h_in), swatch / w_in, swatch / h_in,
                    facecolor=color, edgecolor="none", transform=fig.transFigure,
                ))
                fig.text(lx + 0.2 * k / w_in, y, name, fontsize=8.3 * k, color=ink,
                         ha="left", va="baseline")
                if ink == _INK:
                    fig.text(right, y, f"{totals[name]:,.0f}", fontsize=8.3 * k,
                             color=ink, ha="right", va="baseline")

        if scale_bar is not None:
            with _element(fig, "scale_bar"):
                pos = ax.get_position()
                meters_per_unit = (ax.get_xlim()[1] - ax.get_xlim()[0]) / pos.width
                _scale_bar(fig, *scale_bar, meters_per_unit, size("scale_bar"))
        if north_arrow is not None:
            with _element(fig, "north_arrow"):
                _north_arrow(fig, *north_arrow, rotation, size("north_arrow"))

        if locator is not None:
            with _element(fig, "locator"):
                k = size("locator")
                box = locator_box
                if k != 1:  # grow or shrink about the bottom center
                    left, bottom, width, height = locator_box
                    box = (left + width * (1 - k) / 2, bottom, width * k, height * k)
                inset = fig.add_axes(box)
                inset.set_axis_off()
                inset.set_anchor("S")
                locator.to_crs(crs).dissolve().plot(ax=inset, color=_CONTEXT,
                                                    edgecolor="none")
                if focus is not None:
                    focus.plot(ax=inset, color=_INK2, edgecolor="none")
                inset.set_aspect("equal")
                if locator_label:
                    inset.text(0.5, -0.06, locator_label.upper(),
                               transform=inset.transAxes, ha="center", va="top",
                               fontsize=6.2 * k, color=_MUTED)

        if description and description_box is not None:
            with _element(fig, "description"):
                dx, dy, dw = description_box
                k = size("description")
                fig.text(dx, dy, _wrap(fig, description, dw * k * w_in, 7.4 * k),
                         fontsize=7.4 * k, color=_INK2, ha="left", va="top",
                         linespacing=1.5)

        parts = [f"Map: {author}"] if author else []
        for part in [sources] if isinstance(sources, str) else sources or []:
            parts.append(" ".join(part.split()))
        if created:
            parts.append(f"Created {created}")
        if parts:
            with _element(fig, "footer"):
                fx, fy = footer_xy
                line = fig.text(fx, fy, "  \u00b7  ".join(parts), fontsize=6.3 * size("footer"),
                                color=_MUTED, ha="left", va="baseline")
                # Wrap onto two lines at a separator if one line overruns the figure.
                renderer = fig.canvas.get_renderer()  # type: ignore[attr-defined]
                width = line.get_window_extent(renderer).width / fig.dpi / w_in
                if width > 1 - 0.22 / w_in - fx and len(parts) > 1:
                    line.set_text(f"{parts[0]}\n" + "  \u00b7  ".join(parts[1:]))
                    line.set_linespacing(1.5)
    return fig
