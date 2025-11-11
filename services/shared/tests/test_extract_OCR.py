def test_extract_image_text_empty(mock_services):
    from shared.workflows.tasks.extract_OCR.task import extract_image_text

    empty_base64 = ""

    text = extract_image_text(empty_base64, mock_services)
    assert text is not None
