import warnings
from types import SimpleNamespace

from pydantic.warnings import PydanticDeprecatedSince20


def test_care_tracker_schemas_use_pydantic_v2_config():
    with warnings.catch_warnings():
        warnings.simplefilter("error", PydanticDeprecatedSince20)
        from backend.app.schemas.care_tracker import (
            AlertTicketDTO,
            CarePlanDTO,
            CarePlanItemDTO,
            ReminderDTO,
        )

    for schema in (CarePlanItemDTO, CarePlanDTO, ReminderDTO, AlertTicketDTO):
        assert schema.model_config["from_attributes"] is True

    item = CarePlanItemDTO.model_validate(
        SimpleNamespace(item_type="PEF_MEASURE", title="Đo PEF")
    )
    assert item.title == "Đo PEF"
