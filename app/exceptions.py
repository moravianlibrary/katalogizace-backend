class BookNotFoundError(Exception):
    """Raised when a book is not found."""

    def __init__(self, book_id: int):
        self.book_id = book_id
        super().__init__(f"Book with id {book_id} not found")


class BookCreationError(Exception):
    """Raised when book creation fails."""

    def __init__(self, reason: str):
        self.reason = reason
        super().__init__(f"Failed to create book: {reason}")


class BatchNotFoundError(Exception):
    """Raised when a batch is not found."""

    def __init__(self, batch_id: int):
        self.batch_id = batch_id
        super().__init__(f"Batch with id {batch_id} not found")


class BookNoImagesError(Exception):
    """Raised when a book has no images uploaded."""

    def __init__(self, book_id: int, images_bucket: str):
        self.book_id = book_id
        self.images_bucket = images_bucket
        super().__init__(
            f"No images found for book {book_id} in bucket {images_bucket}"
        )


class WorkflowError(Exception):
    """Base class for workflow-related errors."""

    pass


class WorkflowStartError(WorkflowError):
    """Raised when a workflow fails to start."""

    def __init__(self, book_id: int, reason: str):
        self.book_id = book_id
        self.reason = reason
        super().__init__(f"Failed to start workflow for book {book_id}: {reason}")


class ImageUploadError(Exception):
    """Raised when image upload fails."""

    def __init__(self, filename: str, reason: str):
        self.filename = filename
        self.reason = reason
        super().__init__(f"Failed to upload image {filename}: {reason}")


class ImageTooLargeError(ImageUploadError):
    """Raised when an uploaded image exceeds max allowed size."""

    def __init__(self, filename: str, size: int, max_size: int):
        self.size = size
        self.max_size = max_size
        super().__init__(
            filename,
            f"image size {size} bytes exceeds max allowed {max_size} bytes",
        )


class UnsupportedImageMediaTypeError(ImageUploadError):
    """Raised when uploaded file media type is unsupported."""

    def __init__(self, filename: str, content_type: str):
        self.content_type = content_type
        super().__init__(filename, f"unsupported media type '{content_type}'")


class InvalidImageContentError(ImageUploadError):
    """Raised when uploaded file is not a valid image payload."""

    def __init__(self, filename: str, reason: str = "invalid image content"):
        super().__init__(filename, reason)


class ImageDeleteError(Exception):
    """Raised when image deletion fails."""

    def __init__(self, book_id: int, image_id: int, reason: str):
        self.book_id = book_id
        self.image_id = image_id
        self.reason = reason
        super().__init__(
            f"Failed to delete image {image_id} for book {book_id}: {reason}"
        )


class ImageDownloadError(Exception):
    """Raised when image download/streaming fails."""

    def __init__(self, book_id: int, image_key: str, reason: str):
        self.book_id = book_id
        self.image_key = image_key
        self.reason = reason
        super().__init__(
            f"Failed to download image {image_key} for book {book_id}: {reason}"
        )


class BookProcessingIncompleteError(Exception):
    """Raised when attempting to access results before processing is complete."""

    def __init__(self, book_id: int, current_state: str):
        self.book_id = book_id
        self.current_state = current_state
        super().__init__(
            f"Book {book_id} is in state '{current_state}', processing not yet complete"
        )


class CandidateNotFoundError(Exception):
    """Raised when a candidate field is not found in a book's provenance."""

    def __init__(self, book_id: int, candidate_id: str):
        self.book_id = book_id
        self.candidate_id = candidate_id
        super().__init__(
            f"Candidate with id {candidate_id} not found in book {book_id}"
        )

class ImageIDNotFoundInBook(Exception):
    def __init__(self, book_id: int, image_id: int):
        super().__init__(f"Image with ID {image_id} does not belong to book with ID {book_id}")


class ImageNotFoundError(Exception):
    """Raised when an image is not found in storage."""

    def __init__(self, book_id: int, image_key: str):
        self.book_id = book_id
        self.image_key = image_key
        super().__init__(f"Image {image_key} not found for book {book_id}")


class BookDeletionError(Exception):
    """Raised when a book deletion fails."""

    def __init__(self, book_id: int):
        self.book_id = book_id
        super().__init__(f"Failed to delete book with id {book_id}")


class UserLoginError(Exception):
    """Raised when a user is not found (incorrect username or password)."""

    def __init__(self, username: str):
        self.username = username
        super().__init__(
            f"User with username {username} not found or incorrect password"
        )


class UserNotFoundError(Exception):
    def __init__(self, user_id: int):
        self.user_id = user_id
        super().__init__(f"User with id: {user_id} was not found.")


class UserWithEmailNotFoundError(Exception):
    def __init__(self, email: str):
        self.email = email
        super().__init__(f"User with email: {email} was not found")


class UserAlreadyExistsError(Exception):
    """Raised when attempting to register a user that already exists."""

    def __init__(self, email: str):
        self.email = email
        super().__init__(f"User with email {email} already exists")


class CredentialsInvalidError(Exception):
    """Raised when provided credentials are invalid."""

    def __init__(self, reason: str):
        self.reason = reason
        super().__init__(f"Invalid credentials: {reason}")


class UserCreationError(Exception):
    """Raised when user creation fails."""

    def __init__(self, email: str):
        self.email = email
        super().__init__(f"Failed to create user with email {email}")


class PasswordResetError(Exception):
    """Raised when the password reset fails."""

    def __init__(self, user_id: int):
        self.user_id = user_id
        super().__init__(f"Resetting password for user with ID: {user_id} FAILED")

class BatchCreationError(Exception):
    """Raised when batch creation fails."""

    def __init__(self, reason: str):
        self.reason = reason
        super().__init__(f"Failed to create batch: {reason}")
