def test_preprocess_image():
    from shared.workflows.tasks.preprocess_images.task import preprocess_image
    import numpy as np
    from PIL import Image

    dummy_image = Image.fromarray(
        np.random.randint(0, 256, (100, 100, 3), dtype=np.uint8)
    )

    processed_image = preprocess_image(dummy_image)

    assert processed_image is not None
    assert isinstance(processed_image, Image.Image)
    assert processed_image.size[0] > 0
    assert processed_image.size[1] > 0
    assert processed_image.mode == "L"
