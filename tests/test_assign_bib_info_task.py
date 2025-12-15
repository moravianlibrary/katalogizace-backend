class TestAssignBibInfoTask:
    def test_assign_country_code_found(self):
        import polars as pl
        from app.workflows.tasks.assign_bib_info.helpers.field_008 import (
            assign_country_code,
        )

        cities_data = {
            "city_name": ["Prague", "Brno", "Ostrava"],
            "marc_code": ["cze", "cze", "cze"],
            "population": [1300000, 400000, 300000],
        }
        cities_MARC_lookup = pl.DataFrame(cities_data)

        result = assign_country_code(cities_MARC_lookup, "Brno")
        assert result == "cze"

    def test_assign_country_code_not_found(self):
        import polars as pl
        from app.workflows.tasks.assign_bib_info.helpers.field_008 import (
            assign_country_code,
        )

        cities_data = {
            "city_name": ["Prague", "Brno", "Ostrava"],
            "marc_code": ["cze", "cze", "cze"],
            "population": [1300000, 400000, 300000],
        }
        cities_MARC_lookup = pl.DataFrame(cities_data)

        result = assign_country_code(cities_MARC_lookup, "NonExistentCity")
        assert result == "   "

    def test_download_images_exception(self):
        from app.workflows.tasks.assign_bib_info.helpers.image_helpers import (
            download_images,
        )
        from app.minio_storage.MinIOClient import MinIOClient
        from unittest.mock import MagicMock
        import pytest

        mock_storage_client = MagicMock(spec=MinIOClient)
        mock_storage_client.download_image.side_effect = Exception("Storage Error")

        image_names = ["img1.jpg", "img2.jpg"]

        with pytest.raises(Exception) as exc_info:
            download_images(mock_storage_client, image_names, bucket="images")

        assert str(exc_info.value) == "Storage Error"
        assert mock_storage_client.download_image.call_count == 1

    def test_get_images_for_extraction(self):
        from app.workflows.tasks.assign_bib_info.helpers.image_helpers import (
            get_images_for_extraction,
        )
        from PIL import Image

        img1 = Image.new("RGB", (10, 10), color="red")
        img2 = Image.new("RGB", (20, 20), color="blue")
        images = [img1, img2, None]

        base64_images = get_images_for_extraction(images)

        assert len(base64_images) == 2
        assert all(isinstance(b64, str) for b64 in base64_images)

    def test_get_images_for_extraction_with_none(self):
        from app.workflows.tasks.assign_bib_info.helpers.image_helpers import (
            get_images_for_extraction,
        )
        from PIL import Image

        img1 = Image.new("RGB", (10, 10), color="red")
        images = [img1, None]

        base64_images = get_images_for_extraction(images)

        assert len(base64_images) == 1
        assert all(isinstance(b64, str) for b64 in base64_images)

    def test_normalize_publisher_name_llm(self):
        from app.workflows.tasks.assign_bib_info.helpers.llm_helpers import (
            normalize_publisher_name_llm,
        )
        from unittest.mock import MagicMock

        mock_llm_client = MagicMock()
        mock_llm_client.chat_completion.return_value = "O'Reilly Media"

        raw_publisher_name = "OReilly Media, Inc."
        normalized_name = normalize_publisher_name_llm(
            raw_publisher_name, mock_llm_client, model="gpt-4o"
        )

        assert normalized_name == "O'Reilly Media"
        mock_llm_client.chat_completion.assert_called_once()

    def test_normalize_publisher_name_llm_exception(self):
        # the function should return the raw name if exception occurs
        from app.workflows.tasks.assign_bib_info.helpers.llm_helpers import (
            normalize_publisher_name_llm,
        )
        from unittest.mock import MagicMock

        mock_llm_client = MagicMock()
        mock_llm_client.chat_completion.side_effect = Exception("LLM Error")

        raw_publisher_name = "OReilly Media, Inc."

        normalized_name = normalize_publisher_name_llm(
            raw_publisher_name, mock_llm_client, model="gpt-4o"
        )
        assert normalized_name == raw_publisher_name

    def test_normalize_series_name_llm(self):
        from app.workflows.tasks.assign_bib_info.helpers.llm_helpers import (
            normalize_series_name_llm,
        )
        from unittest.mock import MagicMock

        mock_llm_client = MagicMock()
        mock_llm_client.chat_completion.return_value = "Knihovna klasických autorů"

        raw_series_name = "Knihovna klasickych autoru"
        normalized_name = normalize_series_name_llm(
            raw_series_name, mock_llm_client, model="gpt-4o"
        )

        assert normalized_name == "Knihovna klasických autorů"
        mock_llm_client.chat_completion.assert_called_once()

    def test_normalize_series_name_llm_exception(self):
        # the function should return the raw name if exception occurs
        from app.workflows.tasks.assign_bib_info.helpers.llm_helpers import (
            normalize_series_name_llm,
        )
        from unittest.mock import MagicMock

        mock_llm_client = MagicMock()
        mock_llm_client.chat_completion.side_effect = Exception("LLM Error")

        raw_series_name = "Knihovna klasickych autoru"

        normalized_name = normalize_series_name_llm(
            raw_series_name, mock_llm_client, model="gpt-4o"
        )
        assert normalized_name == raw_series_name

    def test_prepare_extraction_content(self):
        from app.workflows.tasks.assign_bib_info.helpers.llm_helpers import (
            prepare_extraction_content,
        )

        prompt = "Extract bibliographic info"
        base64_images = ["base64image1", "base64image2"]

        content = prepare_extraction_content(prompt, base64_images)

        assert len(content) == 3
        assert content[0]["type"] == "text"
        assert content[0]["text"] == prompt
        assert content[1]["type"] == "image_url"
        assert content[1]["image_url"]["url"] == "data:image/jpeg;base64,base64image1"
        assert content[2]["type"] == "image_url"
        assert content[2]["image_url"]["url"] == "data:image/jpeg;base64,base64image2"

    def test_extract_bib_info_exception(self):
        from app.workflows.tasks.assign_bib_info.helpers.llm_helpers import (
            extract_bib_info,
        )
        import pytest
        from unittest.mock import MagicMock

        mock_llm_client = MagicMock()
        mock_llm_client.chat_completion.side_effect = Exception("LLM Error")

        llm_client = mock_llm_client
        vision_model = MagicMock()
        prompt = "Extract bibliographic info"
        base64_images = ["base64image1", "base64image2"]

        with pytest.raises(Exception) as exc_info:
            extract_bib_info(llm_client, vision_model, prompt, base64_images)

        assert str(exc_info.value) == "LLM Error"

    def test_clean_record_exception(self):
        from app.workflows.tasks.assign_bib_info.helpers.llm_helpers import (
            clean_record,
        )
        import pytest
        from unittest.mock import MagicMock

        mock_llm_client = MagicMock()
        mock_llm_client.chat_completion.side_effect = Exception("LLM Error")

        llm_client = mock_llm_client
        model = "gemini-2.5-flash"
        prompt = "Clean the bibliography record"

        with pytest.raises(Exception) as exc_info:
            clean_record(llm_client, model, prompt)

        assert str(exc_info.value) == "LLM Error"

    def test_extract_bib_info_success(self):
        from app.workflows.tasks.assign_bib_info.helpers.llm_helpers import (
            extract_bib_info,
        )
        from app.models.domain.bibliography_extraction import BibliographyRecord
        from unittest.mock import MagicMock
        import json

        mock_llm_client = MagicMock()

        mock_response = json.dumps(
            {
                "title": "Sample Book",
                "authors": ["Author One", "Author Two"],
                "publishers": ["Sample Publisher"],
                "year_of_publishing": 2023,
                "isbn": "123-4567890123",
            }
        )
        mock_llm_client.chat_completion.return_value = mock_response

        vision_model = MagicMock()
        prompt = "Extract bibliographic info"
        base64_images = ["base64image1", "base64image2"]

        bibliography_record = extract_bib_info(
            mock_llm_client, vision_model, prompt, base64_images
        )

        assert isinstance(bibliography_record, BibliographyRecord)
        assert bibliography_record.title == "Sample Book"
        assert bibliography_record.authors == ["Author One", "Author Two"]
        assert bibliography_record.publishers == ["Sample Publisher"]
        assert bibliography_record.year_of_publishing == 2023
        assert bibliography_record.isbn == "123-4567890123"

    def test_assign_f040_cataloging_source(self):
        from app.workflows.tasks.assign_bib_info.helpers.MARC_helpers import (
            assign_f040_cataloging_source,
        )
        from app.models.MARC.fields import (
            MARCField,
        )

        result_field = assign_f040_cataloging_source("cze", "dku")
        assert isinstance(result_field, MARCField)
        assert result_field.MARC_code == "040"
        assert result_field.repeatable is False
        assert result_field.candidates is not None
        assert len(result_field.candidates) == 1
        assert result_field.candidates[0].MARC_representation.subfields[0] is not None
        assert result_field.candidates[0].MARC_representation.subfields[0].code == "a"
        assert (
            result_field.candidates[0].MARC_representation.subfields[0].value == "cze"
        )
        assert result_field.candidates[0].MARC_representation.subfields[1] is not None
        assert result_field.candidates[0].MARC_representation.subfields[1].code == "b"
        assert (
            result_field.candidates[0].MARC_representation.subfields[1].value == "dku"
        )
        assert result_field.candidates[0].MARC_representation.subfields[2] is not None
        assert result_field.candidates[0].MARC_representation.subfields[2].code == "e"
        assert (
            result_field.candidates[0].MARC_representation.subfields[2].value == "rda"
        )

    def test_assign_f041_language(self):
        from app.workflows.tasks.assign_bib_info.helpers.MARC_helpers import (
            assign_f041_language,
        )
        from app.models.MARC.fields import (
            MARCField,
        )

        result_field = assign_f041_language(language="eng", translated_from="cze")
        assert isinstance(result_field, MARCField)
        assert result_field.MARC_code == "041"
        assert result_field.repeatable is True
        assert result_field.candidates is not None
        assert len(result_field.candidates) == 1
        assert result_field.candidates[0].MARC_representation.subfields[0] is not None
        assert result_field.candidates[0].MARC_representation.subfields[0].code == "a"
        assert (
            result_field.candidates[0].MARC_representation.subfields[0].value == "eng"
        )
        assert result_field.candidates[0].MARC_representation.subfields[1] is not None
        assert result_field.candidates[0].MARC_representation.subfields[1].code == "h"
        assert (
            result_field.candidates[0].MARC_representation.subfields[1].value == "cze"
        )

    # def assign_f044_country_code(self):
    #     from app.workflows.tasks.assign_bib_info.helpers.MARC_helpers import (
    #         assign_f044_country_code,
    #     )
    #     from app.models.MARC.fields import (
    #         MARCField,
    #     )
    #     import polars as pl

    #     cities_MARC_lookup = pl.DataFrame(
    #         {
    #             "city_name": ["Prague", "Brno", "Ostrava"],
    #             "marc_code": ["cze", "cze", "cze"],
    #             "population": [1300000, 400000, 300000],
    #         }
    #     )
