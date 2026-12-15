import copy
import re
from unittest.mock import patch

import numpy as np
import pandas as pd
import pytest
from conftest import TEST_DATA_DIR, add_meta
from pandas.testing import assert_frame_equal
from pyam import IamDataFrame, assert_iamframe_equal
from pyam.utils import IAMC_IDX

from nomenclature.code import RegionCode
from nomenclature.core import process
from nomenclature.definition import DataStructureDefinition
from nomenclature.exceptions import UnknownRegionError
from nomenclature.processor.region import (
    CommonRegion,
    RegionProcessor,
    _aggregate_region,
    _log_missing_weights,
)


@pytest.mark.parametrize("model_name", ["model_a", "model_b"])
def test_region_processing_rename(model_name):
    # Test **only** the renaming aspect, i.e. 3 things:
    # 1. All native regions **with** a renaming property should be renamed correctly
    # 2. All native regions **without** a renaming property should be passed through
    # 3. All regions which are explicitly named should be dropped
    # Testing strategy:
    # 1. Rename region_a -> region_A
    # 2. Leave region_B untouched
    # 3. Drop region_C

    test_df = IamDataFrame(
        pd.DataFrame(
            [
                [model_name, "scen_a", "region_a", "Primary Energy", "EJ/yr", 1, 2],
                [model_name, "scen_a", "region_B", "Primary Energy", "EJ/yr", 3, 4],
                [model_name, "scen_a", "region_C", "Primary Energy", "EJ/yr", 5, 6],
            ],
            columns=IAMC_IDX + [2005, 2010],
        )
    )
    add_meta(test_df)

    exp = copy.deepcopy(test_df)
    exp.filter(region=["region_a", "region_B"], inplace=True)
    exp.rename(region={"region_a": "region_A"}, inplace=True)

    dsd = DataStructureDefinition(TEST_DATA_DIR / "region_processing/dsd")
    region_processor = RegionProcessor.from_directory(
        TEST_DATA_DIR / "region_processing/rename_only", dsd
    )
    obs = process(test_df, dsd, processor=region_processor)

    assert_iamframe_equal(obs, exp)


@pytest.mark.parametrize(
    "rp_dir", ["region_processing/rename_only", "region_processing/empty_aggregation"]
)
def test_region_processing_empty_raises(rp_dir):
    # Test that an empty result of the region-processing raises
    # See also https://github.com/IAMconsortium/pyam/issues/631
    test_df = IamDataFrame(
        pd.DataFrame(
            [
                ["model_a", "scen_a", "region_foo", "Primary Energy", "EJ/yr", 1, 2],
                ["model_b", "scen_a", "region_foo", "Primary Energy", "EJ/yr", 1, 2],
            ],
            columns=IAMC_IDX + [2005, 2010],
        )
    )
    with pytest.raises(ValueError, match=("Region.*'model_a'.*empty dataset")):
        process(
            test_df,
            dsd := DataStructureDefinition(TEST_DATA_DIR / "region_processing/dsd"),
            processor=RegionProcessor.from_directory(TEST_DATA_DIR / rp_dir, dsd),
        )


def test_region_processing_no_mapping(simple_df):
    # Test that a model without a mapping is passed untouched

    exp = copy.deepcopy(simple_df)

    obs = process(
        simple_df,
        dsd := DataStructureDefinition(TEST_DATA_DIR / "region_processing/dsd"),
        processor=RegionProcessor.from_directory(
            TEST_DATA_DIR / "region_processing/no_mapping", dsd
        ),
    )
    assert_iamframe_equal(obs, exp)


def test_region_processing_aggregate():
    # Test only the aggregation feature
    test_df = IamDataFrame(
        pd.DataFrame(
            [
                ["model_a", "scen_a", "region_A", "Primary Energy", "EJ/yr", 1, 2],
                ["model_a", "scen_a", "region_B", "Primary Energy", "EJ/yr", 3, 4],
                ["model_a", "scen_a", "region_C", "Primary Energy", "EJ/yr", 5, 6],
                ["model_a", "scen_b", "region_A", "Primary Energy", "EJ/yr", 1, 2],
                ["model_a", "scen_b", "region_B", "Primary Energy", "EJ/yr", 3, 4],
            ],
            columns=IAMC_IDX + [2005, 2010],
        )
    )
    add_meta(test_df)

    exp = IamDataFrame(
        pd.DataFrame(
            [
                ["model_a", "scen_a", "World", "Primary Energy", "EJ/yr", 4, 6],
                ["model_a", "scen_b", "World", "Primary Energy", "EJ/yr", 4, 6],
            ],
            columns=IAMC_IDX + [2005, 2010],
        )
    )
    add_meta(exp)

    obs = process(
        test_df,
        dsd := DataStructureDefinition(TEST_DATA_DIR / "region_processing/dsd"),
        processor=RegionProcessor.from_directory(
            TEST_DATA_DIR / "region_processing/aggregate_only", dsd
        ),
    )

    assert_iamframe_equal(obs, exp)


@pytest.mark.parametrize(
    "directory", ("complete_processing", "complete_processing_list")
)
def test_region_processing_complete(directory):
    # Test all three aspects of region processing together:
    # 1. Renaming
    # 2. Passing models without a mapping
    # 3. Aggregating correctly

    test_df = IamDataFrame(
        pd.DataFrame(
            [
                ["m_a", "s_a", "region_a", "Primary Energy", "EJ/yr", 1, 2],
                ["m_a", "s_a", "region_B", "Primary Energy", "EJ/yr", 3, 4],
                ["m_a", "s_a", "region_C", "Primary Energy", "EJ/yr", 5, 6],
                ["m_a", "s_a", "region_a", "Primary Energy|Coal", "EJ/yr", 0.5, 1],
                ["m_a", "s_a", "region_B", "Primary Energy|Coal", "EJ/yr", 1.5, 2],
                ["m_b", "s_b", "region_A", "Primary Energy", "EJ/yr", 1, 2],
            ],
            columns=IAMC_IDX + [2005, 2010],
        )
    )
    add_meta(test_df)

    exp = IamDataFrame(
        pd.DataFrame(
            [
                ["m_a", "s_a", "region_A", "Primary Energy", "EJ/yr", 1, 2],
                ["m_a", "s_a", "region_B", "Primary Energy", "EJ/yr", 3, 4],
                ["m_a", "s_a", "World", "Primary Energy", "EJ/yr", 4, 6],
                ["m_a", "s_a", "region_A", "Primary Energy|Coal", "EJ/yr", 0.5, 1],
                ["m_a", "s_a", "region_B", "Primary Energy|Coal", "EJ/yr", 1.5, 2],
                ["m_a", "s_a", "World", "Primary Energy|Coal", "EJ/yr", 2, 3],
                ["m_b", "s_b", "region_A", "Primary Energy", "EJ/yr", 1, 2],
            ],
            columns=IAMC_IDX + [2005, 2010],
        )
    )
    add_meta(exp)

    obs = process(
        test_df,
        dsd := DataStructureDefinition(TEST_DATA_DIR / "region_processing/dsd"),
        processor=RegionProcessor.from_directory(
            TEST_DATA_DIR / "region_processing" / directory, dsd
        ),
    )
    assert_iamframe_equal(obs, exp)


@pytest.mark.parametrize(
    "folder, exp_df, args",
    [
        (
            "weighted_aggregation",
            [
                ["model_a", "scen_a", "World", "Primary Energy", "EJ/yr", 4, 6],
                ["model_a", "scen_a", "World", "Emissions|CO2", "Mt CO2", 5, 8],
                ["model_a", "scen_a", "World", "Price|Carbon", "USD/t CO2", 2.8, 7.0],
            ],
            None,
        ),
        (
            "weighted_aggregation_rename",
            [
                ["model_a", "scen_a", "World", "Primary Energy", "EJ/yr", 4, 6],
                ["model_a", "scen_a", "World", "Emissions|CO2", "Mt CO2", 5, 8],
                ["model_a", "scen_a", "World", "Price|Carbon", "USD/t CO2", 2.8, 7.0],
                ["model_a", "scen_a", "World", "Price|Carbon (Max)", "USD/t CO2", 3, 8],
            ],
            None,
        ),
        # Check that region-aggregation with missing weights passes (inconsistent index)
        (
            "weighted_aggregation",
            [
                ["model_a", "scen_a", "World", "Primary Energy", "EJ/yr", 4, 6],
                ["model_a", "scen_a", "World", "Emissions|CO2", "Mt CO2", 5, np.nan],
                [
                    "model_a",
                    "scen_a",
                    "World",
                    "Price|Carbon",
                    "USD/t CO2",
                    2.8,
                    np.nan,
                ],
            ],
            {"variable": "Emissions|CO2", "year": 2010, "keep": False},
        ),
    ],
)
def test_region_processing_weighted_aggregation(folder, exp_df, args, caplog):
    # Test a weighed sum

    test_df = IamDataFrame(
        pd.DataFrame(
            [
                ["model_a", "scen_a", "region_A", "Primary Energy", "EJ/yr", 1, 2],
                ["model_a", "scen_a", "region_B", "Primary Energy", "EJ/yr", 3, 4],
                ["model_a", "scen_a", "region_A", "Emissions|CO2", "Mt CO2", 4, 6],
                ["model_a", "scen_a", "region_B", "Emissions|CO2", "Mt CO2", 1, 2],
                ["model_a", "scen_a", "region_A", "Price|Carbon", "USD/t CO2", 3, 8],
                ["model_a", "scen_a", "region_B", "Price|Carbon", "USD/t CO2", 2, 4],
            ],
            columns=IAMC_IDX + [2005, 2010],
        )
    )
    add_meta(test_df)

    if args is not None:
        test_df = test_df.filter(**args)

    exp = IamDataFrame(pd.DataFrame(exp_df, columns=IAMC_IDX + [2005, 2010]))
    add_meta(exp)

    obs = process(
        test_df,
        dsd := DataStructureDefinition(
            TEST_DATA_DIR / "region_processing" / folder / "dsd"
        ),
        processor=RegionProcessor.from_directory(
            TEST_DATA_DIR / "region_processing" / folder / "aggregate", dsd
        ),
    )
    assert_iamframe_equal(obs, exp)
    # Check the logs since the presence of args should cause an error in the logs
    if args:
        errors = [
            r.getMessage()
            for r in caplog.records
            if r.levelname == "ERROR"
            and "Missing weights for some datapoints" in r.getMessage()
        ]
        assert len(errors) == 1
        assert re.search(
            r"Missing weights for some datapoints[^\n]*\n"
            r"\s*weighted_variable\s+weight\s+scenario\s+region\s+year\n"
            r"\s*\d+\s+Price\|Carbon\s+Emissions\|CO2\s+scen_a\s+region_A\s+2010\n"
            r"\s*\d+\s+Price\|Carbon\s+Emissions\|CO2\s+scen_a\s+region_B\s+2010",
            errors[0],
        )


@pytest.mark.parametrize("method", ["apply", "check_region_aggregation"])
def test_missing_weights_group_variables_across_targets(method, caplog):
    """Test each missing variable and coordinate is logged once across targets."""
    test_df = IamDataFrame(
        pd.DataFrame(
            [
                # Both prices share a missing weight in region_B in 2005.
                ["model_a", "bad", "region_A", "Price|Carbon", "USD/t CO2", 2, 3],
                ["model_a", "bad", "region_B", "Price|Carbon", "USD/t CO2", 20, 30],
                ["model_a", "bad", "region_A", "Price|Other", "USD/t CO2", 3, 5],
                ["model_a", "bad", "region_B", "Price|Other", "USD/t CO2", 30, 50],
                ["model_a", "bad", "region_A", "Emissions|CO2", "Mt CO2", 1, 1],
                ["model_a", "bad", "region_B", "Emissions|CO2", "Mt CO2", np.nan, 1],
                # Weighted variable has all weights available.
                ["model_a", "good", "region_A", "Price|Carbon", "USD/t CO2", 4, 5],
                ["model_a", "good", "region_A", "Emissions|CO2", "Mt CO2", 1, 1],
                # model_b has missing weights for region_A in 2005.
                ["model_b", "bad", "region_A", "Price|Carbon", "USD/t CO2", 10, 30],
                ["model_b", "bad", "region_B", "Price|Carbon", "USD/t CO2", 20, 40],
                ["model_b", "bad", "region_A", "Emissions|CO2", "Mt CO2", np.nan, 1],
                ["model_b", "bad", "region_B", "Emissions|CO2", "Mt CO2", 1, 1],
            ],
            columns=IAMC_IDX + [2005, 2010],
        )
    )
    dsd = DataStructureDefinition(
        TEST_DATA_DIR / "region_processing" / "weighted_aggregation" / "dsd"
    )
    # Add second variable to check grouping in log
    dsd.variable.mapping["Price|Other"] = dsd.variable["Price|Carbon"].model_copy(
        update={"name": "Price|Other"}
    )
    processor = RegionProcessor.from_directory(
        TEST_DATA_DIR / "region_processing" / "weighted_aggregation" / "aggregate", dsd
    )
    processor.region_codelist.mapping["region_D"] = RegionCode(name="region_D")
    # Add common region to check skipping all missing weights
    processor.mappings["model_a"].common_regions.append(
        CommonRegion(name="region_D", constituent_regions=["region_A", "region_C"])
    )
    processor.mappings["model_b"] = processor.mappings["model_a"]

    if method == "apply":
        obs = processor.apply(test_df)
    else:
        obs, _ = processor.check_region_aggregation(test_df)

    exp = IamDataFrame(
        pd.DataFrame(
            [
                # Partial aggregation (only uses region_A for 2005, region_B weight is missing)
                ["model_a", "bad", "World", "Price|Carbon", "USD/t CO2", 2, 16.5],
                ["model_a", "bad", "World", "Price|Other", "USD/t CO2", 3, 27.5],
                # Full aggregation (all weights present)
                ["model_a", "good", "World", "Price|Carbon", "USD/t CO2", 4, 5],
                # Partial aggregation (only uses region_B for 2005, region_A weight is missing)
                ["model_b", "bad", "World", "Price|Carbon", "USD/t CO2", 20, 35],
                # Partial aggregation (only uses region_A, region_C has no data)
                ["model_a", "bad", "region_D", "Price|Carbon", "USD/t CO2", 2, 3],
                ["model_a", "bad", "region_D", "Price|Other", "USD/t CO2", 3, 5],
                ["model_a", "good", "region_D", "Price|Carbon", "USD/t CO2", 4, 5],
                # No aggregation for 2005 (region_A weight is missing, region_C has no data)
                ["model_b", "bad", "region_D", "Price|Carbon", "USD/t CO2", np.nan, 30],
            ],
            columns=IAMC_IDX + [2005, 2010],
        )
    )
    assert_iamframe_equal(obs.filter(variable=["Price|Carbon", "Price|Other"]), exp)
    errors = [
        r.getMessage()
        for r in caplog.records
        if r.levelname == "ERROR"
        and "Missing weights for some datapoints" in r.getMessage()
    ]
    assert len(errors) == 2
    expected_rows = [
        ("Price|Carbon", "Emissions|CO2", "bad", "region_B", "2005"),
        ("Price|Other", "Emissions|CO2", "bad", "region_B", "2005"),
        ("Price|Carbon", "Emissions|CO2", "bad", "region_A", "2005"),
    ]
    logged_rows = [
        tuple(line.split()[-5:])
        for msg in errors
        for line in msg.splitlines()
        if line.split()[-4:-3] == ["Emissions|CO2"]
    ]
    assert sorted(logged_rows) == sorted(expected_rows)


@pytest.mark.parametrize("method", ["apply", "check_region_aggregation"])
@pytest.mark.parametrize(
    "weight_present", ["neither", "absent", "other_model", "other_scenario"]
)
def test_missing_weight_log_severity(method, weight_present, caplog):
    """
    Test missing weights are logged as ERROR if the weight is partially missing,
    and WARNING if the weight is not reported.
    """
    rows = [["model_a", "scen_a", "region_A", "Primary Energy", "EJ/yr", 1]]
    if weight_present != "neither":
        rows.append(["model_a", "scen_a", "region_A", "Price|Carbon", "USD/t CO2", 2])
    if weight_present == "other_model":
        rows.append(["model_b", "scen_b", "region_A", "Emissions|CO2", "Mt CO2", 1])
    if weight_present == "other_scenario":
        rows.append(["model_a", "scen_b", "region_A", "Emissions|CO2", "Mt CO2", 1])
    if weight_present == "absent":
        rows.append(["model_a", "scen_b", "region_A", "Price|Carbon", "USD/t CO2", 2])
    df = IamDataFrame(pd.DataFrame(rows, columns=IAMC_IDX + [2005]))
    dsd = DataStructureDefinition(
        TEST_DATA_DIR / "region_processing" / "weighted_aggregation" / "dsd"
    )
    processor = RegionProcessor.from_directory(
        TEST_DATA_DIR / "region_processing" / "weighted_aggregation" / "aggregate", dsd
    )

    getattr(processor, method)(df)

    records = [
        r
        for r in caplog.records
        if "Skipping region-aggregation" in r.getMessage()
        or "Missing weights for some datapoints" in r.getMessage()
    ]
    # If weighted variable isn't in data, no error is logged.
    if weight_present == "neither":
        assert not records
    # If the weight is absent from this model, a warning summary is logged.
    elif weight_present in ("absent", "other_model"):
        assert len(records) == 1
        assert records[0].levelname == "WARNING"
        log_message = records[0].getMessage()
        expected_log = (
            r"Skipping region-aggregation for the following variables because "
            r"weight is not reported:\n"
            r"\s*weighted_variable\s+weight\s+scenario\n"
            r"\s*\d+\s+Price\|Carbon\s+Emissions\|CO2\s+scen_a"
        )
        assert re.search(expected_log, log_message)
    else:
        # A weight present for another scenario of the same model is partially missing.
        assert len(records) == 1
        assert records[0].levelname == "ERROR"
        log_message = records[0].getMessage()
        expected_log = (
            r"Missing weights for some datapoints.*\n"
            r"\s*weighted_variable\s+weight\s+scenario\s+region\s+year\n"
            r"\s*\d+\s+Price\|Carbon\s+Emissions\|CO2\s+scen_a\s+region_A\s+2005"
        )
        assert re.search(expected_log, log_message)


def test_missing_weight_summary_and_errors_are_separate(caplog):
    """Test missing weights are logged as a summary and as individual errors."""
    missing = pd.DataFrame(
        [
            ["m", "s", "A", 2005, "absent", "Price 1"],
            ["m", "s", "B", 2010, "absent", "Price 2"],
            ["m", "s", "B", 2005, "present", "Price 3"],
        ],
        columns=["model", "scenario", "region", "year", "weight", "weighted_variable"],
    )
    _log_missing_weights([missing], {"present"})
    records = [r for r in caplog.records if r.name == "nomenclature.processor.region"]
    assert [r.levelname for r in records] == ["WARNING", "ERROR"]
    assert re.search(
        r"Skipping region-aggregation[^\n]*\n"
        r"\s*weighted_variable\s+weight\s+scenario\n"
        r"\s*\d+\s+Price 1\s+absent\s+s\n"
        r"\s*\d+\s+Price 2\s+absent\s+s",
        records[0].getMessage(),
    )
    assert re.search(
        r"Missing weights for some datapoints[^\n]*\n"
        r"\s*weighted_variable\s+weight\s+scenario\s+region\s+year\n"
        r"\s*\d+\s+Price 3\s+present\s+s\s+B\s+2005",
        records[1].getMessage(),
    )


def test_missing_weights_skip_when_other_scenario_has_no_data():
    """Test missing weights are skipped when the other scenario has no applicable data."""
    df = IamDataFrame(
        pd.DataFrame(
            [
                # region_A has no weights for Price in 2005, so it is skipped
                ["m", "bad", "region_A", "Price", "USD", 2],
                # region_B isn't a constituent of World, so it is excluded from aggregation
                ["m", "good", "region_B", "Price", "USD", 3],
            ],
            columns=IAMC_IDX + [2005],
        )
    )
    missing_weights = []
    with patch.object(IamDataFrame, "aggregate_region") as aggregate:
        result = _aggregate_region(
            df, "Price", "World", ["region_A"], missing_weights, weight="Weight"
        )
    assert result is None
    aggregate.assert_not_called()
    assert len(missing_weights) == 1


def test_missing_weights_preserve_other_region_aggregation_methods():
    """Test missing weights are preserved when the aggregation method is not weighted average."""
    df = IamDataFrame(
        pd.DataFrame(
            [
                ["model_a", "scen_a", "region_A", "Price|Carbon", "USD/t CO2", 3],
                ["model_a", "scen_a", "region_B", "Price|Carbon", "USD/t CO2", 2],
            ],
            columns=IAMC_IDX + [2005],
        )
    )
    dsd = DataStructureDefinition(
        TEST_DATA_DIR / "region_processing" / "weighted_aggregation_rename" / "dsd"
    )
    processor = RegionProcessor.from_directory(
        TEST_DATA_DIR
        / "region_processing"
        / "weighted_aggregation_rename"
        / "aggregate",
        dsd,
    )
    result = processor.apply(df)
    assert result.variable == ["Price|Carbon (Max)"]
    assert result.data["value"].tolist() == [3]


def test_missing_weights_report_subannual_and_distinct_variables(caplog):
    """Test missing weights are reported for distinct variables and subannual values."""
    df = IamDataFrame(
        pd.DataFrame(
            [
                [
                    "model_a",
                    "scen_a",
                    "region_A",
                    "Price|Carbon",
                    "USD/t CO2",
                    "day",
                    2,
                ],
                [
                    "model_a",
                    "scen_a",
                    "region_A",
                    "Price|Other",
                    "USD/t CO2",
                    "night",
                    3,
                ],
                ["model_a", "scen_a", "World", "Price|Carbon", "USD/t CO2", "day", 7],
                ["model_a", "scen_a", "World", "Emissions|CO2", "Mt CO2", "day", 1],
            ],
            columns=IAMC_IDX + ["subannual", 2005],
        )
    )
    dsd = DataStructureDefinition(
        TEST_DATA_DIR / "region_processing" / "weighted_aggregation" / "dsd"
    )
    dsd.variable.mapping["Price|Other"] = dsd.variable["Price|Carbon"].model_copy(
        update={"name": "Price|Other"}
    )
    processor = RegionProcessor.from_directory(
        TEST_DATA_DIR / "region_processing" / "weighted_aggregation" / "aggregate", dsd
    )
    result = processor.apply(df)
    assert result.filter(variable="Price|Carbon").data["value"].tolist() == [7]
    for variable, subannual in [("Price|Carbon", "day"), ("Price|Other", "night")]:
        row = (
            rf"{re.escape(variable)}\s+Emissions\|CO2\s+scen_a\s+"
            rf"region_A\s+2005\s+{subannual}\b"
        )
        assert len(re.findall(row, caplog.text)) == 1


def test_invalid_weighted_method_still_raises():
    df = IamDataFrame(
        pd.DataFrame(
            [["model_a", "scen_a", "region_A", "Price|Carbon", "USD/t CO2", 2]],
            columns=IAMC_IDX + [2005],
        )
    )
    dsd = DataStructureDefinition(
        TEST_DATA_DIR / "region_processing" / "weighted_aggregation" / "dsd"
    )
    dsd.variable["Price|Carbon"].method = "max"
    processor = RegionProcessor.from_directory(
        TEST_DATA_DIR / "region_processing" / "weighted_aggregation" / "aggregate", dsd
    )
    with pytest.raises(ValueError, match="Only method .* allowed for weighted average"):
        processor.apply(df)


def test_region_processing_skip_aggregation():
    """Checks variables flagged for skipping aggregation are skipped and native regions are renamed"""
    test_df = IamDataFrame(
        pd.DataFrame(
            [
                ["model_a", "scen_a", "region_A", "Primary Energy", "EJ/yr", 1, 2],
                ["model_a", "scen_a", "region_b", "Primary Energy", "EJ/yr", 3, 4],
                [
                    "model_a",
                    "scen_a",
                    "region_A",
                    "Capital Cost|Electricity",
                    "USD/kWh",
                    1,
                    2,
                ],
            ],
            columns=IAMC_IDX + [2005, 2010],
        )
    )
    add_meta(test_df)

    exp = IamDataFrame(
        pd.DataFrame(
            [
                [
                    "model_a",
                    "scen_a",
                    "region_A",
                    "Capital Cost|Electricity",
                    "USD/kWh",
                    1,
                    2,
                ],
                ["model_a", "scen_a", "region_A", "Primary Energy", "EJ/yr", 1, 2],
                ["model_a", "scen_a", "region_B", "Primary Energy", "EJ/yr", 3, 4],
                ["model_a", "scen_a", "World", "Primary Energy", "EJ/yr", 4, 6],
            ],
            columns=IAMC_IDX + [2005, 2010],
        )
    )
    add_meta(exp)

    dsd = DataStructureDefinition(
        TEST_DATA_DIR / "region_processing/skip_aggregation/dsd"
    )
    processor = RegionProcessor.from_directory(
        TEST_DATA_DIR / "region_processing/skip_aggregation/mappings", dsd
    )

    obs = process(test_df, dsd, processor=processor)
    assert_iamframe_equal(obs, exp)


def test_region_processing_rename_single_common():
    """Checks single-constituent common regions aggregation: rename regions, exclude
    aggregation-skipped variables"""
    test_df = IamDataFrame(
        pd.DataFrame(
            [
                ["model_b", "scen_a", "region_a", "Primary Energy", "EJ/yr", 1, 2],
                [
                    "model_b",
                    "scen_a",
                    "region_b",
                    "Capital Cost|Electricity",
                    "USD/kWh",
                    3,
                    4,
                ],
            ],
            columns=IAMC_IDX + [2005, 2010],
        )
    )
    add_meta(test_df)

    exp = copy.deepcopy(test_df)
    # region_a is renamed, rows with Capital Cost|Electricity are excluded
    exp.filter(region=["region_a"], inplace=True)
    exp.rename(region={"region_a": "region_A"}, inplace=True)

    dsd = DataStructureDefinition(
        TEST_DATA_DIR / "region_processing/skip_aggregation/dsd"
    )
    processor = RegionProcessor.from_directory(
        TEST_DATA_DIR / "region_processing/skip_aggregation/mappings", dsd
    )
    obs = process(test_df, dsd, processor=processor)
    assert_iamframe_equal(obs, exp)


def test_region_processing_keep_and_rename_native():
    """Checks that duplicating a native region and renaming it works as expected."""
    test_df = IamDataFrame(
        pd.DataFrame(
            [
                ["model_c", "scen_a", "region_A", "Primary Energy", "EJ/yr", 1, 2],
            ],
            columns=IAMC_IDX + [2005, 2010],
        )
    )
    add_meta(test_df)

    exp = test_df.append(test_df.rename(region={"region_A": "region_B"}))

    dsd = DataStructureDefinition(
        TEST_DATA_DIR / "region_processing/skip_aggregation/dsd"
    )
    processor = RegionProcessor.from_directory(
        TEST_DATA_DIR / "region_processing/skip_aggregation/mappings", dsd
    )
    obs = process(test_df, dsd, processor=processor)
    assert_iamframe_equal(obs, exp)


def test_region_processing_self_referencing_common_raises():
    """Checks common regions with source region(s) with same name as target raise."""
    with pytest.RaisesGroup(
        ValueError, match="Found errors in RegionProcessor"
    ) as excinfo:
        RegionProcessor.from_directory(
            TEST_DATA_DIR / "region_processing/skip_aggregation/raises",
            DataStructureDefinition(
                TEST_DATA_DIR / "region_processing/skip_aggregation/dsd"
            ),
        )

    assert excinfo.group_contains(ValueError, match="Name collision in common region")


@pytest.mark.parametrize(
    "model_name, region_names",
    [("model_a", ("region_A", "region_B")), ("model_b", ("region_A", "region_b"))],
)
def test_region_processing_wildcard_skip_aggregation(model_name, region_names):
    # Testing two cases:
    # * model "model_a" keeps native regions as they are
    # * model "model_b" renames one native region

    variable = "Capital Cost|Electricity|Solar PV"
    unit = "USD_2010/kW"
    test_df = IamDataFrame(
        pd.DataFrame(
            [
                [model_name, "s_a", region_names[0], variable, unit, 1, 2],
                [model_name, "s_a", region_names[1], variable, unit, 3, 4],
            ],
            columns=IAMC_IDX + [2005, 2010],
        )
    )
    add_meta(test_df)

    exp = IamDataFrame(
        pd.DataFrame(
            [
                [model_name, "s_a", "region_A", variable, unit, 1, 2],
                [model_name, "s_a", "region_B", variable, unit, 3, 4],
            ],
            columns=IAMC_IDX + [2005, 2010],
        )
    )
    add_meta(exp)

    obs = process(
        test_df,
        dsd := DataStructureDefinition(
            TEST_DATA_DIR / "region_processing/wildcard_skip_aggregation/dsd"
        ),
        processor=RegionProcessor.from_directory(
            TEST_DATA_DIR / "region_processing/wildcard_skip_aggregation/mappings", dsd
        ),
    )
    assert_iamframe_equal(obs, exp)


@pytest.mark.parametrize(
    "input_data, exp_data, warning",
    [
        (  # Variable is available in provided and aggregated data and the same
            [
                ["m_a", "s_a", "region_A", "Primary Energy", "EJ/yr", 1, 2],
                ["m_a", "s_a", "region_B", "Primary Energy", "EJ/yr", 3, 4],
                ["m_a", "s_a", "World", "Primary Energy", "EJ/yr", 4, 6],
            ],
            [["m_a", "s_a", "World", "Primary Energy", "EJ/yr", 4, 6]],
            None,
        ),
        (  # Variable is only available in the provided data
            [
                ["m_a", "s_a", "region_A", "Primary Energy", "EJ/yr", 1, 2],
                ["m_a", "s_a", "region_B", "Primary Energy", "EJ/yr", 3, 4],
            ],
            [["m_a", "s_a", "World", "Primary Energy", "EJ/yr", 4, 6]],
            None,
        ),
        (  # Variable is only available in the aggregated data
            [["m_a", "s_a", "World", "Primary Energy", "EJ/yr", 4, 6]],
            [["m_a", "s_a", "World", "Primary Energy", "EJ/yr", 4, 6]],
            None,
        ),
        (  # Variable is not available in all scenarios in the provided data
            [
                ["m_a", "s_a", "region_A", "Primary Energy", "EJ/yr", 1, 2],
                ["m_a", "s_a", "region_B", "Primary Energy", "EJ/yr", 3, 4],
                ["m_a", "s_b", "region_A", "Primary Energy", "EJ/yr", 5, 6],
                ["m_a", "s_b", "region_B", "Primary Energy", "EJ/yr", 7, 8],
                ["m_a", "s_a", "World", "Primary Energy", "EJ/yr", 4, 6],
            ],
            [
                ["m_a", "s_a", "World", "Primary Energy", "EJ/yr", 4, 6],
                ["m_a", "s_b", "World", "Primary Energy", "EJ/yr", 12, 14],
            ],
            None,
        ),
        (  # Using skip-aggregation: true should only take provided results
            [
                ["m_a", "s_a", "region_A", "Skip-Aggregation", "EJ/yr", 1, 2],
                ["m_a", "s_a", "region_B", "Skip-Aggregation", "EJ/yr", 3, 4],
                ["m_a", "s_a", "World", "Skip-Aggregation", "EJ/yr", 10, 11],
            ],
            [["m_a", "s_a", "World", "Skip-Aggregation", "EJ/yr", 10, 11]],
            None,
        ),
        (  # Using the region-aggregation attribute to create an additional variable
            [
                ["m_a", "s_a", "region_A", "Variable A", "EJ/yr", 1, 10],
                ["m_a", "s_a", "region_B", "Variable A", "EJ/yr", 10, 1],
                ["m_a", "s_a", "World", "Variable A", "EJ/yr", 11, 11],
            ],
            [
                ["m_a", "s_a", "World", "Variable A", "EJ/yr", 11, 11],
                ["m_a", "s_a", "World", "Variable A (max)", "EJ/yr", 10, 10],
            ],
            None,
        ),
        (  # Variable is available in provided and aggregated data but different
            [
                ["m_a", "s_a", "region_A", "Primary Energy", "EJ/yr", 1, 2],
                ["m_a", "s_a", "region_B", "Primary Energy", "EJ/yr", 3, 4],
                ["m_a", "s_a", "World", "Primary Energy", "EJ/yr", 5, 6],
            ],
            [["m_a", "s_a", "World", "Primary Energy", "EJ/yr", 5, 6]],
            [
                "Difference between original and aggregated data:",
                "m_a   s_a      World  Primary Energy EJ/yr 2005         5",
            ],
        ),
        (  # Conflict between overlapping renamed variable and provided data
            [
                ["m_a", "s_a", "region_A", "Variable B", "EJ/yr", 1, 2],
                ["m_a", "s_a", "region_B", "Variable B", "EJ/yr", 3, 4],
                ["m_a", "s_a", "World", "Variable B", "EJ/yr", 4, 6],
            ],
            [["m_a", "s_a", "World", "Variable B", "EJ/yr", 4, 6]],
            [
                "Difference between original and aggregated data:",
                "m_a   s_a      World  Variable B EJ/yr 2010         6",
            ],
        ),
    ],
)
def test_partial_aggregation(input_data, exp_data, warning, caplog):
    # Dedicated test for partial aggregation
    # Test cases are:
    # * Variable is available in provided and aggregated data and the same
    # * Variable is only available in the provided data
    # * Variable is only available in the aggregated data
    # * Variable is not available in all scenarios in the provided data
    # * Using skip-aggregation: true should only take provided results
    # * Using the region-aggregation attribute to create an additional variable
    # * Variable is available in provided and aggregated data but different

    test_df = IamDataFrame(pd.DataFrame(input_data, columns=IAMC_IDX + [2005, 2010]))
    add_meta(test_df)

    obs = process(
        test_df,
        dsd := DataStructureDefinition(TEST_DATA_DIR / "region_processing/dsd"),
        processor=RegionProcessor.from_directory(
            TEST_DATA_DIR / "region_processing/partial_aggregation", dsd
        ),
    )

    exp = IamDataFrame(pd.DataFrame(exp_data, columns=IAMC_IDX + [2005, 2010]))
    add_meta(exp)

    # Assert that we get the expected values
    assert_iamframe_equal(obs, exp)

    # Assert that we get the correct warnings
    if warning is None:
        assert "Difference between original and aggregated data:" not in caplog.text
    else:
        assert all(c in caplog.text for c in warning)


@pytest.mark.parametrize(
    "input_data, expected_difference",
    [
        (  # Variable is available in provided and aggregated data but different
            [
                ["m_a", "s_a", "region_A", "Primary Energy", "EJ/yr", 1, 2],
                ["m_a", "s_a", "region_B", "Primary Energy", "EJ/yr", 3, 4],
                ["m_a", "s_a", "World", "Primary Energy", "EJ/yr", 5, 6],
            ],
            [
                ["m_a", "s_a", "World", "Primary Energy", "EJ/yr", 2005, 5, 4, 20.0],
            ],
        ),
        (  # Conflict between overlapping renamed variable and provided data
            [
                ["m_a", "s_a", "region_A", "Variable B", "EJ/yr", 1, 2],
                ["m_a", "s_a", "region_B", "Variable B", "EJ/yr", 3, 4],
                ["m_a", "s_a", "World", "Variable B", "EJ/yr", 4, 6],
            ],
            [
                ["m_a", "s_a", "World", "Variable B", "EJ/yr", 2010, 6, 4, 100.0 / 3.0],
                ["m_a", "s_a", "World", "Variable B", "EJ/yr", 2005, 4, 3, 25],
            ],
        ),
    ],
)
def test_aggregation_differences_export(input_data, expected_difference):
    test_df = IamDataFrame(pd.DataFrame(input_data, columns=IAMC_IDX + [2005, 2010]))
    dsd = DataStructureDefinition(TEST_DATA_DIR / "region_processing/dsd")
    processor = RegionProcessor.from_directory(
        TEST_DATA_DIR / "region_processing/partial_aggregation", dsd
    )
    _, obs = processor.check_region_aggregation(test_df)
    index = ["model", "scenario", "region", "variable", "unit", "year"]
    columns = ["original", "aggregated", "difference (%)"]
    exp = pd.DataFrame(expected_difference, columns=index + columns).set_index(index)

    assert_frame_equal(exp, obs)


def test_region_aggregation_unknown_region(simple_df, simple_definition, caplog):
    # Add an unknown region
    df_with_unknown_region = simple_df.append(
        pd.DataFrame(
            [
                [
                    "model_a",
                    "scen_a",
                    "unknown region",
                    "Primary Energy",
                    "EJ/yr",
                    1,
                    6.0,
                ],
            ],
            columns=IAMC_IDX + [2005, 2010],
        )
    )
    with pytest.raises(
        UnknownRegionError,
        match=r"region\(s\) are not defined in the region codelist:\n - 'unknown region'",
    ):
        RegionProcessor.from_directory(
            TEST_DATA_DIR / "region_processing" / "no_mapping", simple_definition
        ).apply(df_with_unknown_region)


CONFIG_PROCESSOR_DIR = TEST_DATA_DIR / "processor"


def test_config_region_processor_auto_loaded():
    """
    Test `region-processor: true` in nomenclature.yaml creates `RegionProcessor`
    from the default mappings directory.
    """
    test_df = IamDataFrame(
        pd.DataFrame(
            [
                ["model_a", "scen_a", "region_A", "Primary Energy", "EJ/yr", 1, 2],
                ["model_a", "scen_a", "region_B", "Primary Energy", "EJ/yr", 3, 4],
                ["model_a", "scen_a", "region_C", "Primary Energy", "EJ/yr", 5, 6],
            ],
            columns=IAMC_IDX + [2005, 2010],
        )
    )

    exp = IamDataFrame(
        pd.DataFrame(
            [
                ["model_a", "scen_a", "World", "Primary Energy", "EJ/yr", 4, 6],
            ],
            columns=IAMC_IDX + [2005, 2010],
        )
    )

    dsd = DataStructureDefinition(CONFIG_PROCESSOR_DIR / "region_processor/definitions")
    obs = process(test_df, dsd)

    assert_iamframe_equal(obs, exp)


def test_config_and_explicit_region_processor_raise():
    """
    Test that providing an explicit `RegionProcessor` when config also declares one
    raises a `ValueError`.
    """
    test_df = IamDataFrame(
        pd.DataFrame(
            [
                ["model_a", "scen_a", "region_A", "Primary Energy", "EJ/yr", 1, 2],
                ["model_a", "scen_a", "region_B", "Primary Energy", "EJ/yr", 3, 4],
                ["model_a", "scen_a", "region_C", "Primary Energy", "EJ/yr", 5, 6],
            ],
            columns=IAMC_IDX + [2005, 2010],
        )
    )

    dsd = DataStructureDefinition(CONFIG_PROCESSOR_DIR / "region_processor/definitions")
    explicit_rp = RegionProcessor.from_directory(
        CONFIG_PROCESSOR_DIR / "region_processor/mappings", dsd
    )

    with patch.object(
        RegionProcessor, "from_directory", wraps=RegionProcessor.from_directory
    ) as from_dir:
        with pytest.raises(
            ValueError, match="Config declares 'region-processor: true' but an explicit"
        ):
            process(test_df, dsd, processor=explicit_rp)
        from_dir.assert_not_called()
