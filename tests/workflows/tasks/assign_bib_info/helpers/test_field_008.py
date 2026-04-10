from unittest.mock import AsyncMock

import pytest

from app.workflows.books.tasks.assign_bib_info.helpers.field_008 import (
    assign_country_code,
)


@pytest.mark.asyncio
async def test_assign_country_code_returns_blank_for_none_city() -> None:
    repo = AsyncMock()

    result = await assign_country_code(repo, None)

    assert result == "   "
    repo.get_country_code_by_city.assert_not_awaited()


@pytest.mark.asyncio
async def test_assign_country_code_pads_result_to_three_chars() -> None:
    repo = AsyncMock()
    repo.get_country_code_by_city.return_value = "xr"

    result = await assign_country_code(repo, "Praha")

    assert result == "xr "
    repo.get_country_code_by_city.assert_awaited_once_with("Praha")


@pytest.mark.asyncio
async def test_assign_country_code_returns_blank_when_lookup_fails() -> None:
    repo = AsyncMock()
    repo.get_country_code_by_city.return_value = None

    result = await assign_country_code(repo, "Unknown")

    assert result == "   "
