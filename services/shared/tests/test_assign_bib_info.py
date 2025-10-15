def test_extract_bib_info(mock_services, sample_ocr_text):
    from shared.workflows.tasks.assign_bib_info.task import extract_bib_info

    base64_images = ["obzMbaGtRmJlX9Ky92w6CQ==", "obzMbaGtRmJlX9Ky92w6CQ=="]
    bib_info = extract_bib_info(mock_services, base64_images, sample_ocr_text)

    assert bib_info is not None
    assert bib_info.title == "Test Book"
    assert bib_info.authors is not None
    assert "Test Author" in bib_info.authors
    assert bib_info.publishers == ["Test Publisher"]


def test_assign_name_roles(sample_bibliography_record):
    from shared.workflows.tasks.assign_bib_info.task import assign_name_roles
    from shared.models.pipelineModels import Role

    name_roles = assign_name_roles(sample_bibliography_record)

    assert name_roles is not None
    assert len(name_roles) == 1
    assert name_roles[0].name == "John Doe"
    assert Role.AUTHOR in name_roles[0].roles
