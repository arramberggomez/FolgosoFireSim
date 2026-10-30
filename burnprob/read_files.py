"""
Functions to read the files that we need to change
Read the file and return the contents in a custom dataclass
"""

from dataclasses import dataclass
from pathlib import Path


@dataclass
class WeatherDay:
    month: int
    day: int
    precipitation_mm: float
    hour_of_min_temp: int        
    hour_of_max_temp: int        
    min_temp_c: float
    max_temp_c: float
    max_humidity_pct: float      
    min_humidity_pct: float      
    elevation_m: float


@dataclass
class WindHour:
    month: int
    day: int
    hour: int                    
    speed_kmh: float
    direction_deg: float         
    cloud_cover_pct: float


def _data_lines(path: Path) -> list[list[str]]:
    """Split a FARSITE text file into whitespace-separated fields, skipping blank lines."""
    rows = []
    for line in Path(path).read_text().splitlines():   # handles the Windows \r\n endings
        fields = line.split()
        if fields:
            rows.append(fields)
    return rows


def read_weather(path) -> list[WeatherDay]:
    return [
        WeatherDay(
            month=int(f[0]), day=int(f[1]), precipitation_mm=float(f[2]),
            hour_of_min_temp=int(f[3]), hour_of_max_temp=int(f[4]),
            min_temp_c=float(f[5]), max_temp_c=float(f[6]),
            max_humidity_pct=float(f[7]), min_humidity_pct=float(f[8]),
            elevation_m=float(f[9]),
        )
        for f in _data_lines(path)
    ]

def read_wind(path) -> list[WindHour]:
    return [
        WindHour(
            month=int(f[0]), day=int(f[1]), hour=int(f[2]),
            speed_kmh=float(f[3]), direction_deg=float(f[4]),
            cloud_cover_pct=float(f[5]),
        )
        for f in _data_lines(path)
    ]


