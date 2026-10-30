"""
This file orchestrates parallel runs of farsite with perturbations to 
the weather conditions. 
"""
from dataclasses import replace
import logging
import os

from burnprob.generate_offsets import (generate_dew_point_offset, 
                              generate_temperature_offset, 
                              generate_wind_speed_factor,
                              calculate_dew_point,
                              calculate_relative_humidity)

from burnprob.read_files import (read_weather, 
                        read_wind)

logging.basicConfig(level=logging.DEBUG, format="%(levelname)s | %(name)s | %(message)s")
logger = logging.getLogger(__name__)

def save_temp_run_files():
    """
    Farsite requires actual files to run. So we write the randomly altered
    weather conditions to a file and save them
    probably we will want to have a temp directory that we write
    these files to and then erase them after each run while saving
    some of their data (for example the offsets) to a json file or something
    """
    ...

def run_farsite():
    """
    Run a single farsite simulation with randomly perturbed weather variables.
    """


def main(wind_path: str,
         weather_path: str,
         num_iterations: int = 3):
    """
    Full orchestration of multiple runs with all random conditions 
    """
    weather = read_weather(weather_path)
    wind = read_wind(wind_path)

    # data structure to record the offsets that we generate (save offsets instead of the generated files. Can re-create our data this way)
    offsets = []

    # right now printing just to see what is happening and visually confirm
    logger.debug(f"Original Weather: \n {weather[0:2]}")
    logger.debug(f"Original Wind: {wind[0:2]} \n\n\n")

    for i in range(num_iterations):
        # generate the offsets
        temp_offset = generate_temperature_offset(run_num = i)
        dew_point_offset = generate_dew_point_offset(run_num = i)
        wind_speed_factor = generate_wind_speed_factor(run_num = i)

        offset_weather = []
        for day in weather:
            morning_dew_point = calculate_dew_point(day.min_temp_c, day.max_humidity_pct)
            afternoon_dew_point = calculate_dew_point(day.max_temp_c, day.min_humidity_pct)

            # apply the temp offsets
            new_min_temp = day.min_temp_c + temp_offset
            new_max_temp = day.max_temp_c + temp_offset

            # apply the dew point offsets
            new_max_humidity = calculate_relative_humidity(new_min_temp, morning_dew_point + dew_point_offset)
            new_min_humidity = calculate_relative_humidity(new_max_temp, afternoon_dew_point + dew_point_offset)

            # create a new WeatherDay object with the updated values
            offset_weather.append(replace(
                day,
                min_temp_c = new_min_temp,
                max_temp_c = new_max_temp,
                max_humidity_pct = new_max_humidity,
                min_humidity_pct = new_min_humidity,
                ))

        # apply the wind factor to every hour
        offset_wind = [replace(hour, speed_kmh = round(hour.speed_kmh * wind_speed_factor)) for hour in wind]
        # save the offsets that we generate. These can be written to somewhere ie results
        offsets.append({"temp_offset": temp_offset, 
                        "dew_point_offset": dew_point_offset,
                        "wind_speed_factor": wind_speed_factor})

    # again printing to visually confirm the offsets are working
    # in practice we will write these to temp dir and temp file and give to farsite
    logger.debug(f"Offset Weather for iteration {i}: \n {offset_weather[0:2]}")
    logger.debug(f"Offset Wind for iteration {i}: \n {offset_wind[0:2]}\n\n")
        
        
if __name__=='__main__':
    path = os.getcwd()
    weather_path = path + "/02-Folgoso_de_Courel/Input/GIS_themes/FolgosoDeCourel_weather.wtr"
    wind_path = path + "/02-Folgoso_de_Courel/Input/GIS_themes/FolgosoDeCourel_wind.wnd"
    main(weather_path = weather_path ,wind_path=wind_path)