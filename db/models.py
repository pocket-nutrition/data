"""
Raw database tables — one per public source.

These tables are the authoritative local copy of upstream datasets.
pocket-nutrition-ingest and pocket-nutrition-api read from these tables; they never
download upstream data themselves.
"""

from sqlalchemy import BigInteger, Boolean, Column, Float, ForeignKey, Integer, String, Text, DateTime, UniqueConstraint, func, inspect, text
from sqlalchemy.orm import DeclarativeBase, relationship


class Base(DeclarativeBase):
    pass


class OffProduct(Base):
    """Open Food Facts product, keyed by barcode (code)."""

    __tablename__ = "off_products"

    code = Column(String(64), primary_key=True)
    product_name = Column(Text)
    product_name_fr = Column(Text)
    categories_tags = Column(Text)           # comma-separated OFF tags
    countries_tags = Column(Text)
    quantity = Column(String(255), nullable=True)   # total package quantity e.g. "500 g", "1 L"
    # Manufacturer-declared weight of one serving, in grams — OFF's own normalized companion to
    # its free-text `serving_size` (e.g. "1/4 pizza (100 g)"). Kept as the number rather than the
    # text: parsing "1/4 pizza (100 g)" with the same regex that parses `quantity` would fail,
    # since the value doesn't start with a digit.
    serving_quantity = Column(Float, nullable=True)
    # Per-100 g nutritional values (NULL when not reported by contributor)
    energy_kcal_100g = Column(Float)
    proteins_100g = Column(Float)
    fat_100g = Column(Float)
    carbohydrates_100g = Column(Float)
    fiber_100g = Column(Float)
    sugars_100g = Column(Float)
    salt_100g = Column(Float)
    sodium_100g = Column(Float)
    # OFF's `alcohol_100g`, stored as published: % vol, not grams. Ingest converts it.
    alcohol_vol_pct = Column(Float)
    image_front_url = Column(Text, nullable=True)
    # OFF's `brands` column, comma-separated when a product lists several. Kept raw; the search
    # indexer takes the first entry. This is what lets a client distinguish products whose
    # product_name is the bare food word — thousands of them are literally "Poulet" or "Salade".
    brand = Column(Text, nullable=True)
    refreshed_at = Column(DateTime, server_default=func.now(), onupdate=func.now())


class CiqualFood(Base):
    """
    ANSES Ciqual 2020 food composition table.
    Source: https://ciqual.anses.fr
    Values are per 100 g of edible portion, raw.
    """

    __tablename__ = "ciqual_foods"

    alim_code = Column(BigInteger, primary_key=True)   # Ciqual food code
    alim_nom_fr = Column(Text, nullable=False)          # French name
    alim_nom_index_fr = Column(Text)                   # Indexed/searchable name
    alim_grp_code = Column(BigInteger)
    alim_grp_nom_fr = Column(Text)                     # Food group
    alim_ssgrp_nom_fr = Column(Text)                   # Sub-group
    # Nutrients (NULL = not analysed / traces / value uncertain)
    energy_kcal = Column(Float)
    water_g = Column(Float)
    proteins_g = Column(Float)
    fat_g = Column(Float)
    carbohydrates_g = Column(Float)
    sugars_g = Column(Float)
    fiber_g = Column(Float)
    calcium_mg = Column(Float)
    iron_mg = Column(Float)
    magnesium_mg = Column(Float)
    sodium_mg = Column(Float)
    vitamin_c_mg = Column(Float)
    # Extended lipid profile
    saturated_fat_g = Column(Float)
    monounsaturated_fat_g = Column(Float)
    polyunsaturated_fat_g = Column(Float)
    cholesterol_mg = Column(Float)
    # Additional minerals
    potassium_mg = Column(Float)
    phosphorus_mg = Column(Float)
    zinc_mg = Column(Float)
    # Additional vitamins
    vitamin_a_ug = Column(Float)
    vitamin_d_ug = Column(Float)
    vitamin_b6_mg = Column(Float)
    vitamin_b12_ug = Column(Float)
    niacin_mg = Column(Float)
    alcohol_g = Column(Float)            # ethanol
    refreshed_at = Column(DateTime, server_default=func.now(), onupdate=func.now())


class Ingredient(Base):
    """Canonical ingredient catalogue entry, identified by an ASCII slug."""

    __tablename__ = "ingredients"

    id = Column(String(64), primary_key=True)   # slug: "chicken_breast"
    labels = relationship("IngredientLabel", back_populates="ingredient", cascade="all, delete-orphan")


class IngredientLabel(Base):
    """Multilingual display label for an ingredient."""

    __tablename__ = "ingredient_labels"

    ingredient_id = Column(String(64), ForeignKey("ingredients.id"), primary_key=True)
    lang = Column(String(5), primary_key=True)   # "fr" | "en"
    label = Column(Text, nullable=False)
    ingredient = relationship("Ingredient", back_populates="labels")


class McCanceFood(Base):
    """McCance & Widdowson UK food composition (Composition of Foods Integrated Dataset v11).
    Values are per 100 g edible portion.
    """

    __tablename__ = "mccance_foods"

    food_code = Column(String(32), primary_key=True)
    food_name = Column(Text, nullable=False)
    food_group = Column(Text)
    description = Column(Text)
    water_g = Column(Float)
    # McCance reports energy in both kJ and kcal
    energy_kj = Column(Float)
    energy_kcal = Column(Float)
    protein_g = Column(Float)
    fat_g = Column(Float)
    carbohydrate_g = Column(Float)
    fibre_g = Column(Float)
    # Minerals (McCance uses chemical symbols: Na, K, Ca, Mg, P, Fe, Zn)
    sodium_mg = Column(Float)
    potassium_mg = Column(Float)
    calcium_mg = Column(Float)
    magnesium_mg = Column(Float)
    phosphorus_mg = Column(Float)
    iron_mg = Column(Float)
    zinc_mg = Column(Float)
    # Lipids
    saturated_fat_g = Column(Float)
    cholesterol_mg = Column(Float)
    # Vitamins
    vitamin_c_mg = Column(Float)
    vitamin_d_ug = Column(Float)
    vitamin_a_ug = Column(Float)
    alcohol_g = Column(Float)            # ethanol
    refreshed_at = Column(DateTime, server_default=func.now(), onupdate=func.now())


class BlsFood(Base):
    """Bundeslebensmittelschlüssel 4.0 (Max Rubner-Institut, Germany), CC BY 4.0.
    Values are per 100 g edible portion.

    The code is a letter (main food group) plus six characters; the sixth character of most groups
    is the preparation (0 as sold/raw, 3 boiled, 7 grilled, …). It is kept verbatim: interpreting it
    belongs to the Knowledge scripts that pair raw and cooked entries.
    """

    __tablename__ = "bls_foods"

    bls_code = Column(String(16), primary_key=True)
    name_de = Column(Text, nullable=False)
    name_en = Column(Text)
    food_group = Column(String(1))
    energy_kj = Column(Float)
    energy_kcal = Column(Float)
    water_g = Column(Float)
    protein_g = Column(Float)
    fat_g = Column(Float)
    carbohydrate_g = Column(Float)   # available carbohydrate (CHO)
    sugars_g = Column(Float)
    fibre_g = Column(Float)
    saturated_fat_g = Column(Float)
    monounsaturated_fat_g = Column(Float)
    polyunsaturated_fat_g = Column(Float)
    cholesterol_mg = Column(Float)
    sodium_mg = Column(Float)
    potassium_mg = Column(Float)
    calcium_mg = Column(Float)
    magnesium_mg = Column(Float)
    phosphorus_mg = Column(Float)
    iron_mg = Column(Float)
    zinc_mg = Column(Float)
    vitamin_a_ug = Column(Float)     # retinol equivalents (RE)
    vitamin_d_ug = Column(Float)
    vitamin_c_mg = Column(Float)
    vitamin_b6_mg = Column(Float)    # BLS publishes µg; converted on load
    vitamin_b12_ug = Column(Float)
    niacin_mg = Column(Float)
    alcohol_g = Column(Float)            # ethanol
    refreshed_at = Column(DateTime, server_default=func.now(), onupdate=func.now())


class BlsFoodEx2(Base):
    """EFSA FoodEx2 code of each BLS 4.0 food, assigned by hand by the Max Rubner-Institut
    (Zenodo doi 10.5281/zenodo.25248857, v1.0, CC BY 4.0, FoodEx2 MTX catalogue 17.2).

    `foodex2_code` is the full code with its facets (`A003D#F28.A07GL`, white rice boiled);
    `base_term` is the part before `#` (`A003D`, white rice) and `process` the F28 facet value
    (`A07GL`, boiling), null for a food described without a process facet.
    """

    __tablename__ = "bls_foodex2"

    bls_code = Column(String(16), primary_key=True)
    foodex2_code = Column(Text, nullable=False)
    base_term = Column(String(16), nullable=False, index=True)
    process = Column(String(16))
    foodex2_label = Column(Text)
    refreshed_at = Column(DateTime, server_default=func.now(), onupdate=func.now())


class UsdaFood(Base):
    """USDA FoodData Central — FNDDS survey food.
    Values are per 100 g.
    Source: FoodData_Central_survey_food_json_2024-10-31
    """

    __tablename__ = "usda_foods"

    fdc_id = Column(Integer, primary_key=True)
    description = Column(Text, nullable=False)
    food_code = Column(String(32))
    wweia_category = Column(Text)
    # FNDDS reports energy in kcal only; sodium in mg (no "Salt" column)
    energy_kcal = Column(Float)
    protein_g = Column(Float)
    fat_g = Column(Float)
    carbohydrates_g = Column(Float)
    fiber_g = Column(Float)
    sodium_mg = Column(Float)
    alcohol_g = Column(Float)            # ethanol
    refreshed_at = Column(DateTime, server_default=func.now(), onupdate=func.now())


class UsdaFoundationFood(Base):
    """USDA FoodData Central — Foundation Foods (laboratory reference).
    Values are per 100 g. Richer nutrient profile than FNDDS.
    Source: FoodData_Central_foundation_food_json_2024-10-31
    """

    __tablename__ = "usda_foundation_foods"

    fdc_id = Column(Integer, primary_key=True)
    description = Column(Text, nullable=False)
    food_category = Column(Text)
    # Core macronutrients
    energy_kcal = Column(Float)
    protein_g = Column(Float)
    fat_g = Column(Float)
    carbohydrates_g = Column(Float)
    fiber_g = Column(Float)
    # Minerals
    sodium_mg = Column(Float)
    calcium_mg = Column(Float)
    iron_mg = Column(Float)
    magnesium_mg = Column(Float)
    phosphorus_mg = Column(Float)
    potassium_mg = Column(Float)
    zinc_mg = Column(Float)
    # Vitamins
    vitamin_c_mg = Column(Float)
    vitamin_d_ug = Column(Float)
    vitamin_a_ug = Column(Float)
    vitamin_b6_mg = Column(Float)
    vitamin_b12_ug = Column(Float)
    niacin_mg = Column(Float)
    # Lipid fractions
    saturated_fat_g = Column(Float)
    monounsaturated_fat_g = Column(Float)
    polyunsaturated_fat_g = Column(Float)
    cholesterol_mg = Column(Float)
    refreshed_at = Column(DateTime, server_default=func.now(), onupdate=func.now())


class UsdaSrFood(Base):
    """USDA FoodData Central — SR Legacy (Standard Reference, 2018 snapshot).
    Values are per 100 g. Covers ~8 000 basic foods and raw commodities.
    Source: FoodData_Central_sr_legacy_food_json_2018-04
    """

    __tablename__ = "usda_sr_foods"

    fdc_id = Column(Integer, primary_key=True)
    description = Column(Text, nullable=False)
    food_category = Column(Text)
    ndb_number = Column(Integer)        # historic SR NDB number
    # Core macronutrients
    energy_kcal = Column(Float)
    protein_g = Column(Float)
    fat_g = Column(Float)
    carbohydrates_g = Column(Float)
    fiber_g = Column(Float)
    # Minerals
    sodium_mg = Column(Float)
    calcium_mg = Column(Float)
    iron_mg = Column(Float)
    magnesium_mg = Column(Float)
    phosphorus_mg = Column(Float)
    potassium_mg = Column(Float)
    zinc_mg = Column(Float)
    # Vitamins
    vitamin_c_mg = Column(Float)
    vitamin_d_ug = Column(Float)
    vitamin_a_ug = Column(Float)
    vitamin_b6_mg = Column(Float)
    vitamin_b12_ug = Column(Float)
    niacin_mg = Column(Float)
    # Lipid fractions
    saturated_fat_g = Column(Float)
    monounsaturated_fat_g = Column(Float)
    polyunsaturated_fat_g = Column(Float)
    cholesterol_mg = Column(Float)
    alcohol_g = Column(Float)            # ethanol
    refreshed_at = Column(DateTime, server_default=func.now(), onupdate=func.now())


class UsdaSrFoodPortion(Base):
    """USDA SR Legacy food portion data (foodPortions array from the SR Legacy JSON).
    Each row is one portion entry for a given fdc_id.
    """

    __tablename__ = "usda_sr_food_portions"
    __table_args__ = (
        UniqueConstraint("fdc_id", "description", name="uq_usda_sr_portion"),
    )

    id = Column(Integer, primary_key=True, autoincrement=True)
    fdc_id = Column(Integer, nullable=False, index=True)
    description = Column(Text, nullable=False)   # e.g. "1 cup", "1 medium apple"
    gram_weight = Column(Float, nullable=False)
    amount = Column(Float, nullable=False, default=1.0)


class UsdaCookingYield(Base):
    """USDA Table of Cooking Yields for Meat and Poultry, Release 2 (2014).

    Direct weight-loss measurements from controlled cooking studies.
    Source file: USDA_CookingYields_MeatPoultry02.xlsx
    URL: https://www.ars.usda.gov/ARSUserFiles/80400535/Data/retn/USDA_CookingYields_MeatPoultry02.xlsx
    """

    __tablename__ = "usda_cooking_yields"
    __table_args__ = (
        UniqueConstraint("food_description", "cooking_description", name="uq_usda_cooking_yield"),
    )

    id = Column(Integer, primary_key=True, autoincrement=True)
    food_description = Column(Text, nullable=False)
    cooking_description = Column(Text, nullable=False)
    cooking_yield_pct = Column(Float, nullable=False)
    moisture_change_pct = Column(Float, nullable=True)
    fat_change_pct = Column(Float, nullable=True)
    source_file = Column(Text, nullable=False, default="USDA_CookingYields_MeatPoultry02.xlsx")
    source_release = Column(Text, nullable=False, default="Release 2 (2014)")
    refreshed_at = Column(DateTime, server_default=func.now(), onupdate=func.now())


class EfsaDrvValue(Base):
    """EFSA dietary reference values, one row per (source row, value kind).

    Source: the dataset behind EFSA's DRV Finder
    (https://multimedia.efsa.europa.eu/drvs/assets/data/languages/en/data.json), which lists, per
    nutrient and population group, the values EFSA set: AI, AR, PRI, RI, UL, SSI. The upstream rows
    are wide (one column per value kind) and sparse; this table stores them long so a value always
    sits next to its unit, its source link and its note.

    It is a snapshot: each load replaces the whole table in one transaction (the upstream file has
    no stable row identifier, and rows EFSA withdraws must disappear). ``source_row`` is the row's
    position in the file it was loaded from, only meaningful within that load.

    ``raw`` keeps the upstream text verbatim ("(+) 70", "45–60", "ND"). ``value_min``/``value_max``
    are the parsed bounds (equal for a point value, null when there is no number), and
    ``is_increment`` marks pregnancy and lactation values that are added to the non-pregnant one.
    """

    __tablename__ = "efsa_drv_values"
    __table_args__ = (
        UniqueConstraint("source_row", "value_kind", name="uq_efsa_drv_value"),
    )

    id = Column(Integer, primary_key=True, autoincrement=True)
    source_row = Column(Integer, nullable=False)
    classification = Column(Text, nullable=False)        # "Vitamins", "Minerals", "Energy"…
    nutrient = Column(Text, nullable=False, index=True)  # EFSA name, e.g. "Iron"
    population = Column(Text, nullable=False)            # "Adults", "Pregnant women"…
    population_description = Column(Text, nullable=False)  # e.g. "Pregnant women (1st trimester)"
    age_from = Column(Float, nullable=True)
    age_to = Column(Float, nullable=True)
    age_unit = Column(String(8), nullable=True)          # "y" or "mo"
    age_label = Column(Text, nullable=True)              # upstream "Age displayed", verbatim
    pal = Column(Float, nullable=True)                   # physical activity level, energy rows only
    sex = Column(Text, nullable=True)                    # upstream label, e.g. "Male/Female"
    is_male = Column(Boolean, nullable=False)
    is_female = Column(Boolean, nullable=False)
    value_kind = Column(String(16), nullable=False)      # ssi | ai | ar | ar_kcal | pri | ri | ul
    raw = Column(Text, nullable=False)
    value_min = Column(Float, nullable=True)
    value_max = Column(Float, nullable=True)
    is_increment = Column(Boolean, nullable=False)
    unit = Column(Text, nullable=True)
    source_link = Column(Text, nullable=True)
    note = Column(Text, nullable=True)
    refreshed_at = Column(DateTime, server_default=func.now(), onupdate=func.now())


class EfsaFcdbDataset(Base):
    """National datasets kept from EFSA's EU Food Composition Database 2026.

    The EFSA tables are a snapshot stored in this repository (`snapshots/efsa_fcdb_2026/`, built by
    `scripts/build_efsa_fcdb_snapshot.py`); each load replaces them in one transaction. `dataset`
    is the source slug used everywhere else: ciqual (FR), nevo (NL), matvaretabellen (NO),
    livsmedelsverket (SE), frida (DK), fineli (FI), isgem (IS), crea (IT). Each national dataset
    keeps the licence of its provider: see the snapshot README.
    """

    __tablename__ = "efsa_fcdb_datasets"

    dataset = Column(String(32), primary_key=True)
    country = Column(Text, nullable=False)
    name = Column(Text, nullable=False)
    publication_date = Column(Text)
    refreshed_at = Column(DateTime, server_default=func.now(), onupdate=func.now())


class EfsaFcdbFood(Base):
    """One food of a national dataset, with its FoodEx2 code and its main nutrients per 100 g.

    `foodex2_code` is the base term EFSA publishes (five characters, no facet: the cooking process
    is not coded, it only shows in the name). `recipe_id` is set for a food computed from a recipe
    (its rows are in efsa_fcdb_recipe_ingredients).

    The nutrient columns are a convenience pivot of efsa_fcdb_values, restricted to values given
    per 100 g of edible portion and converted to the unit in the column name; they use the same
    names as bls_foods. A nutrient the dataset does not publish for the food stays null: Frida
    gives no energy at all, Fineli, NEVO and ISGEM no monounsaturated fat, Frida no preformed
    niacin. Nothing is derived here (no energy from macronutrients, no sodium from salt).

    `density` is not usable as is: the export rounds the Danish densities to whole numbers.
    """

    __tablename__ = "efsa_fcdb_foods"

    dataset = Column(String(32), primary_key=True)
    food_code = Column(String(32), primary_key=True)
    recipe_id = Column(String(32))
    name_original = Column(Text)
    name_en = Column(Text)
    scientific_name = Column(Text)
    food_group_en = Column(Text)
    food_group_original = Column(Text)
    foodex2_code = Column(String(16), index=True)
    foodex2_label = Column(Text)
    food_type = Column(Text)             # Aggregated Food | Recipe | Branded Food | Supplement
    edible_portion_pct = Column(Float)
    density = Column(Float)              # Frida only, rounded to a whole number by the export
    physical_state = Column(Text)
    target_consumer = Column(Text)
    energy_kcal = Column(Float)
    water_g = Column(Float)
    protein_g = Column(Float)
    fat_g = Column(Float)
    carbohydrate_g = Column(Float)       # available carbohydrate (CHO)
    sugars_g = Column(Float)
    fibre_g = Column(Float)
    saturated_fat_g = Column(Float)
    monounsaturated_fat_g = Column(Float)
    polyunsaturated_fat_g = Column(Float)
    cholesterol_mg = Column(Float)
    sodium_mg = Column(Float)
    potassium_mg = Column(Float)
    calcium_mg = Column(Float)
    magnesium_mg = Column(Float)
    phosphorus_mg = Column(Float)
    iron_mg = Column(Float)
    zinc_mg = Column(Float)
    vitamin_a_ug = Column(Float)         # retinol equivalents (RE)
    vitamin_d_ug = Column(Float)
    vitamin_c_mg = Column(Float)
    vitamin_b6_mg = Column(Float)
    vitamin_b12_ug = Column(Float)
    niacin_mg = Column(Float)            # preformed niacin
    alcohol_g = Column(Float)
    refreshed_at = Column(DateTime, server_default=func.now(), onupdate=func.now())


class EfsaFcdbFoodName(Base):
    """Names of a food in other languages (Dutch, Norwegian, Swedish, Finnish…) and synonyms."""

    __tablename__ = "efsa_fcdb_food_names"

    id = Column(Integer, primary_key=True, autoincrement=True)
    dataset = Column(String(32), nullable=False, index=True)
    food_code = Column(String(32), nullable=False)
    language = Column(Text)
    role = Column(Text)                  # Preferred | Synonym | Brand
    name = Column(Text, nullable=False)


class EfsaFcdbComponent(Base):
    """Components (nutrients) of a dataset: its own code and EFSA's harmonised parameter code."""

    __tablename__ = "efsa_fcdb_components"

    dataset = Column(String(32), primary_key=True)
    component_code = Column(String(32), primary_key=True)
    name_en = Column(Text)
    name_original = Column(Text)
    efsa_param_code = Column(String(32), index=True)
    efsa_param_label = Column(Text)


class EfsaFcdbValue(Base):
    """Every published value: one row per (dataset, food, component), verbatim.

    `value` is null for a trace or a value below the detection limit (see `value_type`); `unit`
    and `matrix_unit` are kept as published ("Milligram/100 gram", "Edible portion").
    """

    __tablename__ = "efsa_fcdb_values"

    dataset = Column(String(32), primary_key=True)
    food_code = Column(String(32), primary_key=True)
    component_code = Column(String(32), primary_key=True)
    value = Column(Float)
    unit = Column(Text)
    matrix_unit = Column(Text)
    value_type = Column(Text)
    acquisition_type = Column(Text)
    method_type = Column(Text)
    quality = Column(String(4))
    min_value = Column(Float)
    max_value = Column(Float)


class EfsaFcdbRetentionFactor(Base):
    """Nutrient retention factor applied to one ingredient of a recipe (Fineli, Matvaretabellen).

    `food_code` is the ingredient, `recipe_id` the recipe (efsa_fcdb_foods.recipe_id) and
    `retention_factor` the share of the component left after `preparation_method`.
    """

    __tablename__ = "efsa_fcdb_retention_factors"

    dataset = Column(String(32), primary_key=True)
    factor_id = Column(String(64), primary_key=True)
    recipe_id = Column(String(32), index=True)
    food_code = Column(String(32), index=True)
    component_code = Column(String(32))
    preparation_method = Column(Text)
    retention_factor = Column(Float)


class EfsaFcdbRecipeIngredient(Base):
    """One ingredient of a recipe, with the recipe's yield factors where the dataset gives them.

    `amount` is the ingredient's share of the recipe (`amount_unit`, per 100 g or 100 ml).
    `weight_yield_factor` is cooked weight / raw weight of the recipe (Livsmedelsverket);
    `water_yield_factor` and `fat_yield_factor` are the shares of water and fat kept.
    """

    __tablename__ = "efsa_fcdb_recipe_ingredients"

    id = Column(Integer, primary_key=True, autoincrement=True)
    dataset = Column(String(32), nullable=False, index=True)
    ingredient_id = Column(String(64), nullable=False)
    recipe_id = Column(String(32), nullable=False, index=True)
    ingredient_food_code = Column(String(32))
    ingredient_name = Column(Text)
    ingredient_foodex2 = Column(String(16))
    amount = Column(Float)
    amount_unit = Column(Text)
    preparation_method = Column(Text)
    weight_yield_factor = Column(Float)
    water_yield_factor = Column(Float)
    fat_yield_factor = Column(Float)


def init_db(eng=None) -> None:
    import logging
    log = logging.getLogger(__name__)
    from db.connection import engine as default_engine
    target = eng or default_engine

    # Migrate existing tables: add columns introduced after initial deployment.
    insp = inspect(target)
    for table_cls in (OffProduct, CiqualFood, McCanceFood, BlsFood, UsdaFood, UsdaFoundationFood, UsdaSrFood, UsdaCookingYield, UsdaSrFoodPortion, EfsaDrvValue, EfsaFcdbFood):
        tname = table_cls.__tablename__
        if insp.has_table(tname):
            existing = {col["name"] for col in insp.get_columns(tname)}
            new_cols = [col for col in table_cls.__table__.columns if col.key not in existing]
            if new_cols:
                with target.connect() as conn:
                    for col in new_cols:
                        col_type = col.type.compile(dialect=target.dialect)
                        log.info("Adding missing column %s.%s (%s)", tname, col.key, col_type)
                        conn.execute(text(
                            f"ALTER TABLE {tname} ADD COLUMN IF NOT EXISTS {col.key} {col_type}"
                        ))
                    conn.commit()

    Base.metadata.create_all(target)
