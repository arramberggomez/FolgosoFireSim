# Folgoso de Courel Burn Probability

This repository contains the code required to generate a burn probability distribution map of the 2022 Folgoso de Courel fire. Our implementation is exploratory, and we experiment with applying random alterations to three weather variables:

- Temperature
- Dew Point
- Wind speed

We chose to alter temperature and dew point (rather than temperature & humidity) in order to avoid getting unrealistic combinations of temperature and humidity. This way, we calculate the offsets and then before running our farsite simulation, we compute the humidity using the randomly perturbed temperature and dewpoint.

## Run instructions

<!-- TODO: add run instructions -->