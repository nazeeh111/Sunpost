"""Apparent solar timetables and ambiguity tests for a fixed annual program."""

import csv
import io
from datetime import date, datetime, time, timedelta, timezone
from hashlib import sha256
from math import asin, atan2, ceil, cos, degrees, radians, sin, sqrt, tan
from zoneinfo import ZoneInfo

from .solar import instant, solar
from .tour import equatorial, wrap


def collision(latitude_a, latitude_b, minutes=0):
    """Exact overlap witness for recurring, same-hour, direction-only requests."""
    if not (-90 <= latitude_a <= 90 and -90 <= latitude_b <= 90 and -350 <= minutes <= 350):
        raise ValueError("Check latitudes and minutes from noon")
    h = radians(minutes / 4)
    phi = radians((latitude_a + latitude_b) / 2)
    if abs(latitude_a - latitude_b) >= 180:
        return None
    d = atan2(tan(radians((latitude_a - latitude_b) / 2)) * cos(h), 1.0)
    if abs(degrees(d)) > 23.5 or abs(phi) >= radians(90):
        return None
    u = cos(d) * sin(h)
    r = sqrt(max(0, 1 - u * u))
    return dict(
        minutes=minutes,
        declinations_deg=[degrees(d), -degrees(d)],
        common_enu=[-u, -r * sin(phi), r * cos(phi)],
        elevation_deg=degrees(asin(r * cos(phi))),
    )


def latitude_limit(hours, altitude_deg=20, declination_deg=23.5):
    """Necessary common-hour spacing, independent of design or refractive index."""
    if not (0 <= altitude_deg < 90 and 0 < declination_deg < 45 and abs(hours) < 6):
        raise ValueError("Use an altitude from 0 to 90, a seasonal limit and a daytime angle")
    h = radians(15 * hours)
    d = radians(declination_deg)
    s = cos(d) * cos(h)
    b = degrees(atan2(sin(d), s))
    r = sqrt(s * s + sin(d) ** 2)
    maximum = 90 - degrees(asin(min(1.0, sin(radians(altitude_deg)) / r))) - b
    return dict(
        max_abs_lat_deg=maximum,
        minimum_spacing_strict_deg=2 * b,
        site_limit=0 if maximum < 0 else max(1, ceil(maximum / b)),
    )


def minute(when, lon):
    return 4 * degrees(wrap(equatorial(when)[0] + radians(lon)))


def _at(around, lon, target):
    """Solve in UTC. A civil minute is slightly different from a solar minute."""
    trial = around
    for _ in range(6):
        delta = (minute(trial, lon) - target + 720) % 1440 - 720
        if abs(delta) < 2e-7:
            return trial
        trial -= timedelta(seconds=delta * 60)
    if abs(minute(trial, lon) - target) > 2e-6:
        raise ValueError("Could not bracket apparent solar time")
    return trial


class NoTransit(ValueError):
    """There is no unique, supported civil transit on this date."""


def transit(site, day):
    """Find the unique upper transit carrying this local civil date.

    Adjacent UTC dates matter for both offsets beyond 12 hours and places
    where civil time and longitude disagree. Reject skipped or doubled dates.
    """
    if isinstance(day, str):
        day = date.fromisoformat(day)
    if type(day) is not date or not 1902 <= day.year <= 2098:
        raise NoTransit(f"{day} lies outside the 1902 to 2098 calendar")
    zero = datetime.combine(day, time(12), timezone.utc)
    rough = zero - timedelta(minutes=4 * site.lon)
    zone = ZoneInfo(site.zone)
    candidates = []
    for i in (-1, 0, 1):
        guess = rough + timedelta(days=i)
        if (
            abs(
                (
                    guess.astimezone(zone).replace(tzinfo=None) - zero.replace(tzinfo=None)
                ).total_seconds()
            )
            > 15 * 3600
        ):
            continue
        noon = _at(guess, site.lon, 0)
        if noon.astimezone(zone).date() == day:
            candidates.append(noon)
    if len(candidates) != 1:
        raise NoTransit(f"{day} has no unique solar noon. Check the date, time zone and longitude")
    return candidates[0]


def track_at(cfg, lat):
    if not cfg.latitude_mdeg[0] <= abs(lat) * 1000 <= cfg.latitude_mdeg[1]:
        return None
    return "north" if lat > 0 else "south"


def exposure(site, noon, minute_offset):
    return _at(noon + timedelta(minutes=minute_offset), site.lon, minute_offset)


def windows(cfg, site, day):
    """One day's appointments with inward second rounding at each end."""
    track = track_at(cfg, site.lat)
    if track is None:
        raise ValueError("This site falls outside both printed bands. No guaranteed showing")
    noon = transit(site, day)
    zone = ZoneInfo(site.zone)
    entries = []
    for i, t in enumerate(cfg.minutes):
        center = exposure(site, noon, t)
        start = exposure(site, noon, t - cfg.hold_minutes)
        stop = exposure(site, noon, t + cfg.hold_minutes)
        if cfg.hold_minutes:
            if start.microsecond:
                start += timedelta(seconds=1)
            start = start.replace(microsecond=0)
            stop = stop.replace(microsecond=0)
            # A numerical root can straddle an integral second.
            if minute(start, site.lon) < t - cfg.hold_minutes:
                start += timedelta(seconds=1)
            if minute(stop, site.lon) > t + cfg.hold_minutes:
                stop -= timedelta(seconds=1)
            if not (
                t - cfg.hold_minutes
                <= minute(start, site.lon)
                < t
                < minute(stop, site.lon)
                <= t + cfg.hold_minutes
            ):
                raise ValueError("Solar window failed inward rounding")
        sun = solar(site, center)
        entries.append(
            dict(
                track=track,
                frame=i + 1,
                solar_minute=t + 720,
                start_utc=start.isoformat(),
                center_utc=center.isoformat(),
                end_utc=stop.isoformat(),
                start_local=start.astimezone(zone).isoformat(),
                center_local=center.astimezone(zone).isoformat(),
                end_local=stop.astimezone(zone).isoformat(),
                zone=site.zone,
                azimuth_deg=round(sun.az, 6),
                elevation_deg=round(sun.el, 6),
            )
        )
    return entries


def timetable(cfg, site, first, days=1):
    if type(days) is not int or not 1 <= days <= 366:
        raise ValueError("Choose one to 366 consecutive transit dates")
    if isinstance(first, str):
        first = date.fromisoformat(first)
    return [r for i in range(days) for r in windows(cfg, site, first + timedelta(days=i))]


def csv_text(entries):
    stream = io.StringIO(newline="")
    writer = csv.DictWriter(stream, fieldnames=list(entries[0]))
    writer.writeheader()
    writer.writerows(entries)
    return stream.getvalue()


def _stamp(iso):
    return instant(iso).strftime("%Y%m%dT%H%M%SZ")


def calendar_text(entries, created):
    """A static import file. No attendees, alerts, tracking or subscriptions."""
    if not entries or any(instant(r["end_utc"]) <= instant(r["start_utc"]) for r in entries):
        raise ValueError(
            "Calendar entries need positive hold times. Use the exact CSV for instants"
        )
    result = [
        "BEGIN:VCALENDAR",
        "VERSION:2.0",
        "PRODID:-//Sunpost//Meridian//EN",
        "CALSCALE:GREGORIAN",
    ]
    for r in entries:
        t = r["solar_minute"]
        title = f"Sunpost {r['track']} | Solar {t // 60:02}:{t % 60:02} | Frame {r['frame']}"
        uid = sha256((title + r["center_utc"]).encode()).hexdigest()[:28]
        result.extend(
            [
                "BEGIN:VEVENT",
                f"UID:{uid}@sunpost.invalid",
                "DTSTAMP:" + _stamp(created),
                "DTSTART:" + _stamp(r["start_utc"]),
            ]
        )
        if r["end_utc"] != r["start_utc"]:
            result.append("DTEND:" + _stamp(r["end_utc"]))
        result.extend(["SUMMARY:" + title, "TRANSP:TRANSPARENT", "END:VEVENT"])
    return "\r\n".join(result + ["END:VCALENDAR", ""])
