from pathlib import Path
import sys

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
from PIL import Image

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from burnprob.generate_offsets import (  # noqa: E402
    generate_dew_point_offset,
    generate_temperature_offset,
    generate_wind_speed_factor,
)
from burnprob.read_files import read_weather, read_wind  # noqa: E402
from run import DEFAULT_WEATHER, DEFAULT_WIND, perturb_weather, perturb_wind  # noqa: E402

OUT = ROOT / "report" / "figures"
GIF = ROOT / "runs" / "prob-100" / "folgoso_pm_sim.gif"
N_RUNS = 100
FRAMES = [0, 3, 6, 9]

plt.rcParams.update({"font.size": 9, "axes.spines.top": False, "axes.spines.right": False})


def offsets():
    temp = [generate_temperature_offset(i) for i in range(N_RUNS)]
    dew = [generate_dew_point_offset(i) for i in range(N_RUNS)]
    wind = [generate_wind_speed_factor(i) for i in range(N_RUNS)]
    return np.array(temp), np.array(dew), np.array(wind)


def fig_offsets(temp, dew, wind):
    fig, axes = plt.subplots(1, 3, figsize=(7, 2.2))
    for ax, data, label in zip(
        axes,
        (temp, dew, wind),
        ("Temperature offset (°C)", "Dew point offset (°C)", "Wind speed factor"),
    ):
        ax.hist(data, bins=15, color="#4c72b0", edgecolor="white")
        ax.set_xlabel(label)
    axes[0].set_ylabel("Runs")
    fig.tight_layout()
    fig.savefig(OUT / "offsets.pdf")
    plt.close(fig)


def fig_inputs(temp, dew, wind_f):
    weather = read_weather(DEFAULT_WEATHER)
    wind = read_wind(DEFAULT_WIND)
    days = [w.day for w in weather]

    runs = [perturb_weather(weather, t, d) for t, d in zip(temp, dew)]
    tmax = np.array([[w.max_temp_c for w in run] for run in runs])
    rhmin = np.array([[w.min_humidity_pct for w in run] for run in runs])
    hours = np.arange(len(wind)) / 24 + wind[0].day
    speeds = np.array([[h.speed_kmh for h in perturb_wind(wind, f)] for f in wind_f])

    fig, axes = plt.subplots(1, 3, figsize=(7, 2.3))
    panels = [
        (axes[0], days, tmax, [w.max_temp_c for w in weather], "Max temperature (°C)"),
        (axes[1], days, rhmin, [w.min_humidity_pct for w in weather], "Min humidity (%)"),
        (axes[2], hours, speeds, [h.speed_kmh for h in wind], "Wind speed (km/h)"),
    ]
    for ax, x, ens, orig, label in panels:
        ax.fill_between(x, ens.min(axis=0), ens.max(axis=0), color="#4c72b0",
                        alpha=0.25, lw=0, label="100 runs (min–max)")
        ax.plot(x, orig, color="black", lw=1, label="Original")
        ax.axvspan(14 + 15 / 24, 23 + 15 / 24, color="orange", alpha=0.08)
        ax.set_title(label)
        ax.set_xlabel("Day of July 2022")
    axes[0].legend(frameon=False, fontsize=7, loc="lower left")
    fig.tight_layout()
    fig.savefig(OUT / "inputs.pdf")
    plt.close(fig)


def gif_frames():
    gif = Image.open(GIF)
    for i in FRAMES:
        gif.seek(i)
        gif.convert("RGB").save(OUT / f"ppm_frame{i}.jpg", quality=85)


def offsets_table(temp, dew, wind):
    for i in range(5):
        print(f"{i} & {temp[i]:+.2f} & {dew[i]:+.2f} & {wind[i]:.2f} \\\\")
    print("temp mean/sd", temp.mean().round(2), temp.std().round(2))
    print("dew mean/sd", dew.mean().round(2), dew.std().round(2))
    print("wind min/median/max", wind.min().round(2), np.median(wind).round(2), wind.max().round(2))


if __name__ == "__main__":
    OUT.mkdir(parents=True, exist_ok=True)
    temp, dew, wind = offsets()
    fig_offsets(temp, dew, wind)
    fig_inputs(temp, dew, wind)
    gif_frames()
    offsets_table(temp, dew, wind)
