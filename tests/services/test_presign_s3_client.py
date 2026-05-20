from unittest.mock import MagicMock, patch

from app.object_storage.PresignS3Client import PresignS3Client


def test_post_signed_url_adds_content_length_range_condition() -> None:
    boto_client = MagicMock()
    boto_client.generate_presigned_post.return_value = {
        "url": "https://storage.example/images",
        "fields": {},
    }

    with patch("app.object_storage.PresignS3Client.boto3.client", return_value=boto_client):
        client = PresignS3Client(
            endpoint_url="https://storage.example",
            access_key="access",
            secret_key="secret",
            bucket_name="images",
        )

    response = client.post_signed_url(
        "501/raw/42.jpg",
        ttl_seconds=60,
        max_content_length=12345,
    )

    assert response == {"url": "https://storage.example/images", "fields": {}}
    boto_client.generate_presigned_post.assert_called_once_with(
        Bucket="images",
        Key="501/raw/42.jpg",
        ExpiresIn=60,
        Conditions=[["content-length-range", 1, 12345]],
    )
