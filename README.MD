# Folgoso de Courel Burn Probability

This repository contains the code required to generate a burn probability distribution map of the 2022 Folgoso de Courel fire. Our implementation is exploratory, and we experiment with applying random alterations to three weather variables:

- Temperature
- Dew Point
- Wind speed

We chose to alter temperature and dew point (rather than temperature & humidity) in order to avoid getting unrealistic combinations of temperature and humidity. This way, we calculate the offsets and then before running our farsite simulation, we compute the humidity using the randomly perturbed temperature and dewpoint.

## Design

Our experiment is orchestrated via the Python file `run.py` which handles perturbing initial conditions and launching repeated runs of FARSITE in isolated Docker containers. For each perturbed run of FARSITE, a new container is created, the simulation is run, outputs are saved, and the container is deleted. 

Only FARSITE is containerized. It is a legacy x86 Linux binary that depends on libraries that modern operating systems no longer ship, so Docker allows us to package it with those libraries. The Python code runs on the host. We chose this design for its simplicity and because it runs on any machine with Python and Docker installed, notably our laptops and the OpenNebula VM. 

## Setup and Run instructions

You need Docker (running) and Python 3.10 or newer. Create a virtual environment and install the required packages:

```bash
cd FolgosoFireSim
python3 -m venv .venv
source .venv/bin/activate
python3 -m pip install -r requirements.txt
```

Run the simulations:

```bash
python3 run.py --iterations 100
```

This builds the FARSITE Docker image, runs one simulation per iteration and combines them into the probability maps. Everything goes into a new folder `runs/<date_time>/`:

- `run_0000/`, `run_0001/`, ...: inputs, FARSITE outputs and log of each simulation
- `burn_probability.tif`: final burn probability map
- `burn_probability_t024h.tif`, `..._t048h.tif`, ...: probability that a cell has burned after 24 h, 48 h, ...
- `manifest.json`: offsets used in each run and whether it worked

Other options:

- `--probability-step-hours 12`: time between the intermediate maps (default 24)
- `--output-dir PATH`: save the results somewhere else
- `--weather` and `--wind`: use other input files

If some simulations fail, no map is made. You can still build the maps from the runs that did finish:

```bash
python3 run.py --combine-only runs/<date_time>
```

The `.tif` files can be opened in QGIS. Cells with a probability below 0.05 are left empty.

### Notes

- On a Mac with Apple Silicon, FARSITE is an x86 binary, so run `export DOCKER_DEFAULT_PLATFORM=linux/amd64` first.
- If Docker needs `sudo` on your machine (for example on the OpenNebula VM), either run the script with `sudo` or add your user to the `docker` group.

### Tests

```bash
python3 -m pytest
```

The tests don't need Docker.