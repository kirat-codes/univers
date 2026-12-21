#
# Copyright (c) 2019 JFrog LTD
# SPDX-License-Identifier: MIT
#
# Visit https://aboutcode.org and https://github.com/aboutcode-org/univers for support and download.

import json
from pathlib import Path

import pytest

from tests import SchemaDrivenVersTest
from univers.conan.errors import ConanException
from univers.conan.version_range import VersionRange
from univers.version_range import ConanVersionRange
from univers.version_range import InvalidVersionRange
from univers.versions import ConanVersion

TEST_DATA = Path(__file__).parent / "data" / "schema" / "conan_range_from_native_basic.json"

values = [
    [">1.0.0", [[[">", "1.0.0"]]], ["1.0.1"], ["0.1"]],
    ["<2.0", [[["<", "2.0"]]], ["1.0.1"], ["2.1"]],
    [">1 <2.0", [[[">", "1"], ["<", "2.0"]]], ["1.5.1"], ["0.1", "2.1"]],
    # tilde
    ["~2.5", [[[">=", "2.5"], ["<", "2.6-"]]], ["2.5.0", "2.5.3"], ["2.7", "2.6.1"]],
    ["~2.5.1", [[[">=", "2.5.1"], ["<", "2.6.0-"]]], ["2.5.1", "2.5.3"], ["2.5", "2.6.1"]],
    ["~1", [[[">=", "1"], ["<", "2-"]]], ["1.3", "1.8.1"], ["0.8", "2.2"]],
    # caret
    ["^1.2", [[[">=", "1.2"], ["<", "2.0-"]]], ["1.2.1", "1.51"], ["1", "2", "2.0.1"]],
    ["^1.2.3", [[[">=", "1.2.3"], ["<", "2.0.0-"]]], ["1.2.3", "1.2.4"], ["2", "2.1", "2.0.1"]],
    ["^0.1.2", [[[">=", "0.1.2"], ["<", "0.2.0-"]]], ["0.1.3", "0.1.44"], ["1", "0.3", "0.2.1"]],
    # Identity
    ["1.0.0", [[["=", "1.0.0"]]], ["1.0.0"], ["2", "1.0.1"]],
    ["=1.0.0", [[["=", "1.0.0"]]], ["1.0.0"], ["2", "1.0.1"]],
    # Any
    ["*", [[[">=", "0.0.0"]]], ["1.0", "a.b"], []],
    ["", [[[">=", "0.0.0"]]], ["1.0", "a.b"], []],
    # Unions
    ["1.0.0 || 2.1.3", [[["=", "1.0.0"]], [["=", "2.1.3"]]], ["1.0.0", "2.1.3"], ["2", "1.0.1"]],
    [
        ">1 <2.0 || ^3.2 ",
        [[[">", "1"], ["<", "2.0"]], [[">=", "3.2"], ["<", "4.0-"]]],
        ["1.5", "3.3"],
        ["2.1", "0.1", "5"],
    ],
    # pre-releases
    ["", [[[">=", "0.0.0"]]], ["1.0"], ["1.0-pre.1"]],
    ["*, include_prerelease=True", [[[">=", "0.0.0"]]], ["1.0", "1.0-pre.1"], []],
    ["*-", [[[">=", "0.0.0"]]], ["1.0", "1.0-pre.1"], []],
    [">1- <2.0", [[[">", "1"], ["<", "2.0"]]], ["1.5.1-pre1"], ["2.1-pre1"]],
    [
        ">1- <2.0 || ^3.2 ",
        [[[">", "1"], ["<", "2.0"]], [[">=", "3.2"], ["<", "4.0-"]]],
        ["1.5-a1", "3.3"],
        ["3.3-a1"],
    ],
    ["^1.1.2-", [[[">=", "1.1.2"], ["<", "2.0.0-"]]], ["1.2.3", "1.2.0-alpha1"], ["2.0.0-alpha1"]],
    ["~1.1.2-", [[[">=", "1.1.2"], ["<", "1.2.0-"]]], ["1.1.3", "1.1.3-alpha1"], ["1.2.0-alpha1"]],
]


@pytest.mark.parametrize("version_range, conditions, versions_in, versions_out", values)
def test_range(version_range, conditions, versions_in, versions_out):
    r = VersionRange(version_range)
    for condition_set, expected_condition_set in zip(r.condition_sets, conditions):
        for condition, expected_condition in zip(condition_set.conditions, expected_condition_set):
            assert condition.operator == expected_condition[0]
            assert condition.version == ConanVersion(expected_condition[1])

    for v in versions_in:
        assert ConanVersion(v) in r

    for v in versions_out:
        assert ConanVersion(v) not in r


def test_wrong_range_syntax():
    # https://github.com/conan-io/conan/issues/12692
    with pytest.raises(ConanException):
        VersionRange(">= 1.0")


@pytest.mark.parametrize(
    "native, expected",
    [
        (">=1.0.0 >=1.2.0", "vers:conan/>=1.2.0"),
        (">=1.0.0 <=1.0.0", "vers:conan/1.0.0"),
        (">=1.0.0 <2.0.0 >=1.5.0", "vers:conan/>=1.5.0|<2.0.0"),
        (">1 <3 || >=2 <4", "vers:conan/>1|<4"),
        ("<2 || >2", "vers:conan/!=2"),
        ("<=2 || >=2", "vers:conan/*"),
        (">1 <2.0 || ^3.2", "vers:conan/>1|<2.0|>=3.2|<4-"),
    ],
)
def test_ConanVersionRange_from_native_intersects_conditions(native, expected):
    assert str(ConanVersionRange.from_native(native)) == expected


def test_ConanVersionRange_from_native_raises_for_a_range_that_matches_nothing():
    with pytest.raises(InvalidVersionRange):
        ConanVersionRange.from_native(">=2.0.0 <1.0.0")


@pytest.mark.parametrize(
    "native",
    [">=1.0.0 >=1.2.0", ">=1.0.0 <=1.0.0", ">1 <3 || >=2 <4", "<1.5 <2.1 || 2.1 || ^3.2"],
)
def test_ConanVersionRange_containment_matches_conan(native):
    conan_range = VersionRange(native)
    version_range = ConanVersionRange.from_native(native)
    for version in ["0.5", "1", "1.0.1", "1.2", "1.5", "2", "2.1", "2.5", "3.2", "3.9", "4", "5"]:
        expected = ConanVersion(version) in conan_range
        assert (ConanVersion(version) in version_range) == expected, version
