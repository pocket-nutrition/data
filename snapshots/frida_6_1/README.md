# Danish Food Composition Database 6.1 — energy

Source: Poulsen, Anders; Langwagen, Marija; Jakobsen, Jette (2026). *The Danish Food Composition
Database, version 6.1*. Technical University of Denmark. Dataset.
<https://doi.org/10.11583/DTU.32312844> — licence CC BY 4.0.

`energy.csv.gz` holds one line per food: its id, its English name and its energy in kcal per
100 g (sheet `Data_Table`, parameter 356 "Energy (kcal)"), built by
`scripts/build_frida_energy_snapshot.py`.

Why only the energy: the Danish foods come from the EFSA snapshot (`../efsa_fcdb_2026`, Frida
5.4), which carries every nutrient except energy. The food ids are the same in both, so the EFSA
loader fills the missing energy from this file. Nothing else is taken from 6.1.
